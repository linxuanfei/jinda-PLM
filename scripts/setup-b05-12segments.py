#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
津达 B05 12 段编码规则 + 新建/编辑表单（幂等可重跑，2026-11-28 用户拍板「格式对，按这个配」）：

编号格式（按《B05 编码原则》12 页原文）：
  ①P距 ②大类 -③流水码 -④型态⑤型态码⑥材料 -⑦(排数/电镀方式/P数/特殊) ⑧(P数/电镀材料/特殊) -⑨(颜色/特殊规格/左右区分) ⑩(包装/特殊码) ⑪吸取盖 ⑫特殊码
  例：1.25T-1-WL4-3P-A1（⑦空、⑧3P、⑨A白、⑩空PE袋、⑪1加盖、⑫空）

要点：
- ⑦⑧⑨⑩⑪⑫ 全部可选，空段整段不产出内容（FormFieldValueProvider optional）
- ⑨⑩⑪ 三格连写（A+空+1 = "A1"）；⑫ 自带 - 前缀（A1-R）
- 末段 suffix 仅用于旧料号「另存为」兼容（旧件 IBA 有 suffix，会重新生成原号并被查重拦下）
- 表单按④型态动态显隐（visibleWhen），选针座出包装/吸取盖、选端子出电镀方式/电镀材料
"""
import json
import requests

BASE = "http://localhost:8082/api"
TOKEN = None


def api(method, path, payload=None):
    h = {}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    r = requests.request(method, BASE + path, json=payload, headers=h, timeout=30)
    try:
        b = r.json()
    except Exception:
        b = {"raw": r.text[:200]}
    return r.status_code, b


def login():
    global TOKEN
    s, b = api("POST", "/auth/login", {"username": "demo", "password": ""})
    assert s == 200 and b.get("data"), f"登录失败 {b}"
    TOKEN = b["data"]["token"]


def ff(field, label, sort, prefix=None, suffix=None, default=None, optional=False, compat=False):
    cfg = {"field": field, "label": label}
    if prefix:
        cfg["prefix"] = prefix
    if suffix:
        cfg["suffix"] = suffix
    if default is not None:
        cfg["default"] = default
    if optional:
        cfg["optional"] = True
    if compat:
        # 兼容段（旧料号另存为用）：不在新建表单的编号预览里显示，避免用户以为是必填编号位
        cfg["compat"] = True
    return {"segmentType": "FORM_FIELD", "sortOrder": sort,
            "config": json.dumps(cfg, ensure_ascii=False), "description": label}


def sep(sort, conditional=False):
    seg = {"segmentType": "SEPARATOR", "fixedValue": "-", "sortOrder": sort}
    if conditional:
        seg["config"] = json.dumps({"conditional": True})
        seg["description"] = "条件分隔符（后段有内容才输出）"
    return seg


# 17 段规则（12 个编码位 + 条件分隔符 + 旧后缀兼容段）
RULE = {
    "code": "PART_B05",
    "name": "津达连接器编号（旧版 12 型态合并·仅历史料号）",
    "enabled": True,
    "segments": [
        ff("pitch", "①P距", 1),
        ff("bigClass", "②大类", 2, default="T"),
        sep(3),
        ff("series", "③流水码", 4),
        sep(5),
        ff("partType", "④型态", 6),
        ff("typeCodeNo", "⑤型态码", 7, optional=True),
        ff("material", "⑥材料", 8, optional=True),
        sep(9, conditional=True),
        ff("seg7", "⑦段", 10, optional=True),
        ff("pins", "⑧P数", 11, suffix="P", optional=True),
        ff("seg8", "⑧段", 12, optional=True),
        ff("seg9", "⑨段", 13, prefix="-", optional=True),
        ff("seg10", "⑩段", 14, optional=True),
        ff("seg11", "⑪段", 15, optional=True),
        ff("seg12", "⑫段", 16, prefix="-", optional=True),
        ff("suffix", "旧后缀（另存为兼容）", 17, prefix="-", optional=True, compat=True),
    ],
}

# ---------- 表单布局 ----------
def fld(fid, label, name, ui="input", required=False, readonly=False, placeholder="",
        options=None, rows=None, visible_when=None):
    f = {"id": fid, "label": label, "fieldName": name, "uiComponent": ui, "placeholder": placeholder}
    if required:
        f["required"] = True
    if readonly:
        f["readonly"] = True
    if options:
        f["options"] = options
    if rows:
        f["rows"] = rows
    if visible_when:
        f["visibleWhen"] = visible_when
    return f


def opt(pairs):
    return [{"label": l, "value": v} for l, v in pairs]


PLASTIC = ["Y", "W", "B", "D", "U", "N"]      # 胶壳/针座/胶芯/拉扣/套子/嵌件：排数+P数+颜色
METAL_714 = ["T", "P", "M"]                    # 端子/端子PIN/锁扣：电镀方式+电镀材料
IN_PLASTIC = {"field": "partType", "in": PLASTIC}
IN_METAL = {"field": "partType", "in": METAL_714}
IN_W = {"field": "partType", "in": ["W"]}
IN_C = {"field": "partType", "in": ["C"]}
IN_S = {"field": "partType", "in": ["S"]}
IN_K = {"field": "partType", "in": ["K"]}
IN_PM = {"field": "partType", "in": ["P", "M"]}
IN_PLASTIC_NO_W_C = {"field": "partType", "in": ["Y", "B", "D", "U", "N"]}
IN_TYPE_CODE_PLASTIC = {"field": "partType", "in": ["Y", "W", "B", "C", "D", "U", "N"]}
IN_TYPE_CODE_TERMINAL = {"field": "partType", "in": ["T"]}
IN_TYPE_CODE_PINLOCK = {"field": "partType", "in": ["P", "M"]}
IN_MATERIAL_PLASTIC = {"field": "partType", "in": ["Y", "W", "B", "C", "D", "U", "N"]}
IN_MATERIAL_METAL = {"field": "partType", "in": ["T", "P", "M", "S", "K"]}

# ⑤型态码：按④型态给出编码原则里的全部选项
TYPE_CODE_PLASTIC = opt([
    ("O 通用型", "O"), ("H 立式过板", "H"), ("G 公端（空中对插）", "G"), ("L 立贴", "L"),
    ("J 卧式过板", "J"), ("M 母端（空中对插）", "M"), ("R 卧贴", "R"), ("N 加装铁壳", "N"),
    ("C 夹板式公端", "C"), ("S 上接", "S"), ("X 下接", "X"),
])
TYPE_CODE_TERMINAL = opt([
    ("O 通用型", "O"), ("D 低脚", "D"), ("G 公端（空中对插）", "G"), ("L 立式", "L"),
    ("I 高脚", "I"), ("M 母端（空中对插）", "M"), ("R 卧式", "R"), ("X 斜脚", "X"),
])
TYPE_CODE_PINLOCK = opt([
    ("O 通用型", "O"), ("H 立式过板", "H"), ("L 立贴", "L"), ("J 卧式过板", "J"),
    ("R 卧贴", "R"), ("S 上接", "S"), ("X 下接", "X"), ("Z 直针", "Z"), ("W 弯针", "W"),
])
TYPE_CODE_SHELL = opt([("空 上下通用", ""), ("A 上铁壳", "A"), ("B 下铁壳", "B")])
TYPE_CODE_HOOK = opt([("空 左右通用", ""), ("A 左卡钩", "A"), ("B 右卡钩", "B")])

# ⑥材料：按型态分塑胶/五金两张表
MATERIAL_PLASTIC = opt([
    ("1 PA66[有卤]", "1"), ("2 PA66[无卤]", "2"), ("3 PA46", "3"), ("4 PA9T", "4"),
    ("5 PA6T[有卤]", "5"), ("6 PA6T[无卤]", "6"), ("7 PBT", "7"), ("8 LCP", "8"),
    ("9 PA66 灼热丝", "9"), ("0 其他（PA10T）", "0"),
])
MATERIAL_METAL = opt([
    ("1 黄铜（青铜）", "1"), ("2 磷铜（磷青铜）", "2"), ("3 不锈钢", "3"),
    ("4 铍铜", "4"), ("5 高导铜", "5"),
])


def build_fields(readonly_number=False):
    return [
        fld("fld-number", "编号", "number", ui="input" if readonly_number else "number-preview",
            readonly=True, placeholder="编码不可修改" if readonly_number else "系统根据编码规则自动生成"),
        fld("fld-name", "名称", "name", required=True, placeholder="请输入料号名称/规格描述"),
        fld("fld-pitch", "① P距", "pitch", required=True,
            placeholder="0.5 / 1.0 / 1.25 / 1.5 / 2.0 / 2.5 / 2.54 / 3.96…；同轴类、单Pin类=000"),
        fld("fld-bigclass", "② 大类", "bigClass", ui="select", placeholder="默认 T（压接式类）",
            options=opt([("T 压接式类（条型连接器）", "T"), ("F FPC 类（扁平线连接器）", "F"),
                         ("Y Type-C 类", "Y"), ("A 汽车类", "A"), ("E 储能类", "E"),
                         ("H 高频高速类", "H"), ("C 通讯类", "C"), ("N 网络接口类", "N"),
                         ("B 板对板类", "B")])),
        fld("fld-series", "③ 流水码", "series", required=True,
            placeholder="压接式填数字：1,2,3…；FPC 填字母：A,B,C…；其他类先数字后用字母"),
        fld("fld-parttype", "④ 型态", "partType", ui="select", required=True, placeholder="选择产品型态",
            options=opt([("Y 胶壳（适配压线端子之胶体）", "Y"), ("K 卡钩（适配胶壳之铁勾）", "K"),
                         ("W 针座（装配件之成品）", "W"), ("P 端子PIN（适配胶芯之成型端子）", "P"),
                         ("B 胶芯（适配PIN针与端子PIN之基座）", "B"), ("M 锁扣（适配胶芯之接地片）", "M"),
                         ("C 盖子（吸取盖）", "C"), ("D 拉扣（固定扁平线之锁扣）", "D"),
                         ("T 端子（压线端子）", "T"), ("U 套子（适配胶壳之配件）", "U"),
                         ("S 铁壳（补强胶壳之铁盖）", "S"), ("N 嵌件成型件", "N")])),
        # ⑤型态码：按型态分组的联动下拉
        fld("fld-typecode-plastic", "⑤ 型态码", "typeCodeNo", ui="select", required=True,
            options=TYPE_CODE_PLASTIC, visible_when=IN_TYPE_CODE_PLASTIC,
            placeholder="选择型态码（胶壳/针座/胶芯/盖子/拉扣/套子/嵌件）"),
        fld("fld-typecode-terminal", "⑤ 型态码", "typeCodeNo", ui="select", required=True,
            options=TYPE_CODE_TERMINAL, visible_when=IN_TYPE_CODE_TERMINAL,
            placeholder="选择型态码（端子）"),
        fld("fld-typecode-pinlock", "⑤ 型态码", "typeCodeNo", ui="select", required=True,
            options=TYPE_CODE_PINLOCK, visible_when=IN_TYPE_CODE_PINLOCK,
            placeholder="选择型态码（端子PIN/锁扣）"),
        fld("fld-typecode-shell", "⑤ 型态码", "typeCodeNo", ui="select", required=True,
            options=TYPE_CODE_SHELL, visible_when=IN_S,
            placeholder="空=上下通用；A=上铁壳；B=下铁壳"),
        fld("fld-typecode-hook", "⑤ 型态码", "typeCodeNo", ui="select", required=True,
            options=TYPE_CODE_HOOK, visible_when=IN_K,
            placeholder="空=左右通用；A=左卡钩；B=右卡钩"),
        # ⑥材料：按型态分塑胶/五金
        fld("fld-material-plastic", "⑥ 材料", "material", ui="select", required=True,
            options=MATERIAL_PLASTIC, visible_when=IN_MATERIAL_PLASTIC,
            placeholder="选择塑胶材料"),
        fld("fld-material-metal", "⑥ 材料", "material", ui="select", required=True,
            options=MATERIAL_METAL, visible_when=IN_MATERIAL_METAL,
            placeholder="选择五金材料"),
        # ⑦
        fld("fld-rows", "⑦ 排数", "seg7", ui="select", visible_when=IN_PLASTIC,
            placeholder="空=单排或奇数双排",
            options=opt([("空（单排或奇数双排）", ""), ("1 单排[1x]", "1"), ("2x 双排[2x]", "2x")])),
        fld("fld-plating", "⑦ 电镀方式", "seg7", ui="select", required=True, visible_when=IN_METAL,
            placeholder="选择电镀方式",
            options=opt([("A 先冲后镀", "A"), ("B 先镀后冲", "B")])),
        fld("fld-s-pins", "⑦ P数", "seg7", required=True, visible_when=IN_S, placeholder="如 30P"),
        fld("fld-k-special", "⑦ 特殊规格", "seg7", visible_when=IN_K,
            placeholder="数字或字母均可，如 A / 1 / 3A"),
        # ⑧
        fld("fld-pins", "⑧ P数", "pins", required=True, visible_when=IN_PLASTIC,
            placeholder="阿拉伯数字，如 3 → 3P、10 → 10P"),
        fld("fld-plate-mat", "⑧ 电镀材料", "seg8", ui="select", required=True, visible_when=IN_METAL,
            placeholder="选择电镀材料",
            options=opt([("0 素材", "0"), ("1 镀锡", "1"), ("2 镀雾锡", "2"),
                         ("3 镀全金（3A=2μ″ 3B=3μ″…）", "3"), ("4 镀半金（4A=2μ″…）", "4")])),
        fld("fld-s-special", "⑧ 特殊规格", "seg8", visible_when=IN_S,
            placeholder="数字或字母均可，如 A / 1"),
        # ⑨
        fld("fld-color", "⑨ 颜色", "seg9", ui="select", visible_when=IN_PLASTIC,
            placeholder="空=本色（材料本身颜色）",
            options=opt([("空 本色", ""), ("A 白色", "A"), ("B 黑色", "B"), ("C 红色", "C"), ("D 黄色", "D"),
                         ("E 蓝色", "E"), ("F 灰色", "F"), ("G 米色", "G"), ("H 青色", "H"),
                         ("I 紫色", "I"), ("J 花白色", "J")])),
        fld("fld-c-color", "⑦ 颜色", "seg9", ui="select", visible_when=IN_C,
            placeholder="空=本色",
            options=opt([("空 本色", ""), ("A 白色", "A"), ("B 黑色", "B"), ("C 红色", "C"), ("D 黄色", "D"),
                         ("E 蓝色", "E"), ("F 灰色", "F"), ("G 米色", "G"), ("H 青色", "H"),
                         ("I 紫色", "I"), ("J 花白色", "J")])),
        fld("fld-t-special", "⑨ 特殊规格", "seg9", visible_when=IN_METAL,
            placeholder="数字或字母均可，如 A / 1 / 3A"),
        fld("fld-lr", "⑨ 左右区分", "seg9", ui="select", visible_when=IN_PM,
            placeholder="空=左右通用",
            options=opt([("空 左右通用", ""), ("A 左锁扣", "A"), ("B 右锁扣", "B")])),
        # ⑩
        fld("fld-packing", "⑩ 包装", "seg10", ui="select", visible_when=IN_W,
            placeholder="空=PE袋",
            options=opt([("空 PE袋", ""), ("A 卷装（载带）", "A"), ("B 管装", "B"), ("C 盒装", "C")])),
        fld("fld-special10", "⑩ 特殊码", "seg10", visible_when=IN_PLASTIC_NO_W_C,
            placeholder="数字或字母，如 R / 2 / B；可空"),
        fld("fld-special10m", "⑩ 特殊规格", "seg10", visible_when=IN_PM,
            placeholder="数字或字母均可，如 A / 1"),
        fld("fld-c-special", "⑧ 特殊码", "seg10", visible_when=IN_C,
            placeholder="数字或字母，如 B；可空"),
        # ⑪
        fld("fld-pickup", "⑪ 吸取盖", "seg11", ui="select", visible_when=IN_W,
            placeholder="空=不加盖/不贴麦拉",
            options=opt([("空 不加盖/不贴麦拉", ""), ("1 加盖子", "1"), ("2 贴麦拉", "2")])),
        # ⑫
        fld("fld-special12", "⑫ 特殊码", "seg12", visible_when=IN_W,
            placeholder="数字或字母，如 R（带勾）/ ZJ；可空"),
        fld("fld-cls", "分类", "clsOid", ui="classification-bound-select", placeholder="自动取类型绑定分类"),
        fld("fld-unit", "单位", "unit", ui="unit-select", placeholder="请选择单位"),
        fld("fld-source", "来源", "source", ui="source-select", placeholder="请选择来源"),
        fld("fld-desc", "描述", "description", ui="textarea", rows=3, placeholder="请输入描述（可选）"),
    ]


def layout_json(readonly_number=False):
    return json.dumps({
        "form": {"fields": [{"type": "layout-row", "label": "布局行", "columns": 1,
                             "children": build_fields(readonly_number), "fieldName": "row_1"}]}
    }, ensure_ascii=False)


def main():
    login()
    ok = fail = 0

    def check(name, flag, extra=""):
        nonlocal ok, fail
        if flag:
            ok += 1
            print(f"  ✓ {name}")
        else:
            fail += 1
            print(f"  ✗ {name} {extra}")

    # 1) 12 段规则
    s, b = api("PUT", "/number-rules/PART_B05", RULE)
    check("PART_B05 → 12 段规则", s == 200 and b.get("code") == 200, b.get("message") or "")

    # 2) 表单布局（create/update）
    s, b = api("GET", "/type-definitions")
    part = next((t for t in (b.get("data") or []) if t.get("code") == "PART"), None)
    check("找到 PART 类型", bool(part))
    if part:
        for op, ro in (("create", False), ("update", True)):
            payload = {"entityOid": part["oid"], "entityCode": "PART", "operationCode": op,
                       "operationName": "新建零组件" if op == "create" else "编辑零组件",
                       "layoutJson": layout_json(ro)}
            s, r = api("POST", "/page-layouts", payload)
            check(f"PART {op} 表单布局", s == 200 and r.get("code") == 200, r.get("message") or "")

    print(f"\n完成：成功 {ok}，失败 {fail}")

    # 3) 预览验证（针座/端子/胶壳 三个代表场景 + 旧件另存为兼容）
    cases = [
        ("针座 全段", {"pitch": "1.25", "bigClass": "T", "series": "1", "partType": "W",
                    "typeCodeNo": "L", "material": "4", "seg7": "2", "pins": "3",
                    "seg9": "A", "seg10": "A", "seg11": "1", "seg12": "R"}, "1.25T-1-WL4-23P-AA1-R"),
        ("针座 = 现有真实号", {"pitch": "1.25", "series": "1", "partType": "W",
                          "typeCodeNo": "L", "material": "4", "pins": "3", "seg9": "A", "seg11": "1"},
         "1.25T-1-WL4-3P-A1"),
        ("端子", {"pitch": "1.0", "series": "1", "partType": "T", "typeCodeNo": "L",
               "material": "2", "seg7": "A", "seg8": "1", "seg9": "A"}, "1.0T-1-TL2-A1-A"),
        ("铁壳", {"pitch": "1.0", "series": "1", "partType": "S", "typeCodeNo": "A",
               "material": "3", "seg7": "30P"}, "1.0T-1-SA3-30P"),
        ("旧件另存为兼容（typeCodeNo=L4 + suffix=A1）", {"pitch": "1.25", "series": "1", "partType": "W",
                                         "typeCodeNo": "L4", "pins": "3", "suffix": "A1"},
         "1.25T-1-WL4-3P-A1"),
    ]
    print("\n===== 预览验证 =====")
    for name, ctx, expect in cases:
        s, b = api("POST", "/number-rules/PART_B05/preview", ctx)
        got = b.get("data")
        mark = "✓" if got == expect else "✗"
        print(f"  {mark} {name}: {got}  (期望 {expect})")


if __name__ == "__main__":
    main()
