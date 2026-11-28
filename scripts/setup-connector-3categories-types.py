#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
连接器按「3 大类 + 12 型态」建编码规则/类型/表单（幂等可重跑，2026-11-28 用户拍板）。

结构：
津达产品/连接器
├── 成品：针座(W) / 胶壳(Y) / 端子(T)          → 类型 CONN_W/Y/T，规则 PART_B05_W/Y/T
├── 半成品：胶芯(B) / 端子PIN(P) / 铁壳(S) / 卡钩(K) / 锁扣(M) / 盖子(C) / 嵌件(N)
├── 配件：拉扣(D) / 套子(U)
└── 原材料（不动）

每个型态：
- 一条编码规则（段位按 B05 编码原则 2.x 节：通用 ①-④ + 该型态自己的 ⑤-⑫）
- 一个软类型（挂 PART 下），绑定该规则 + 对应分类节点
- 新建/编辑表单（字段=该型态编码段，不再有 12 型态混在一张表里的隐藏字段）
"""
import json
import sys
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
        b = {"raw": r.text[:300]}
    return r.status_code, b


def login():
    global TOKEN
    s, b = api("POST", "/auth/login", {"username": "demo", "password": ""})
    assert s == 200 and b.get("data"), f"登录失败 {b}"
    TOKEN = b["data"]["token"]


# ---------- 段 ----------
def ff(field, label, sort, prefix=None, suffix=None, default=None, optional=False):
    cfg = {"field": field, "label": label}
    if prefix:
        cfg["prefix"] = prefix
    if suffix:
        cfg["suffix"] = suffix
    if default is not None:
        cfg["default"] = default
    if optional:
        cfg["optional"] = True
    return {"segmentType": "FORM_FIELD", "sortOrder": sort,
            "config": json.dumps(cfg, ensure_ascii=False), "description": label}


def sep(sort, conditional=False):
    seg = {"segmentType": "SEPARATOR", "fixedValue": "-", "sortOrder": sort}
    if conditional:
        seg["config"] = json.dumps({"conditional": True}, ensure_ascii=False)
        seg["description"] = "条件分隔符（后段有内容才输出）"
    return seg


def const(value, sort):
    return {"segmentType": "CONST", "fixedValue": value, "sortOrder": sort,
            "description": "④型态 " + value}


# ---------- 表单控件 ----------
def fld(fid, label, name, ui="input", required=False, readonly=False, placeholder="",
        options=None, rows=None):
    f = {"id": fid, "label": label, "fieldName": name, "uiComponent": ui, "placeholder": placeholder}
    if required:
        f["required"] = True
    if readonly:
        f["readonly"] = True
    if options:
        f["options"] = options
    if rows:
        f["rows"] = rows
    return f


def opt(pairs):
    return [{"label": l, "value": v} for l, v in pairs]


# ---------- 编码原则取值 ----------
BIG_CLASS = opt([("T 压接式类（条型连接器）", "T"), ("F FPC 类（扁平线连接器）", "F"),
                 ("Y Type-C 类", "Y"), ("A 汽车类", "A"), ("E 储能类", "E"),
                 ("H 高频高速类", "H"), ("C 通讯类", "C"), ("N 网络接口类", "N"),
                 ("B 板对板类", "B")])
TYPE_CODE_PLASTIC = opt([
    ("O 通用型", "O"), ("H 立式过板", "H"), ("G 公端（空中对插）", "G"), ("L 立贴", "L"),
    ("J 卧式过板", "J"), ("M 母端（空中对插）", "M"), ("R 卧贴", "R"), ("N 加装铁壳", "N"),
    ("C 夹板式公端", "C"), ("S 上接", "S"), ("X 下接", "X")])
TYPE_CODE_TERMINAL = opt([
    ("O 通用型", "O"), ("D 低脚", "D"), ("G 公端（空中对插）", "G"), ("L 立式", "L"),
    ("I 高脚", "I"), ("M 母端（空中对插）", "M"), ("R 卧式", "R"), ("X 斜脚", "X")])
TYPE_CODE_PINLOCK = opt([
    ("O 通用型", "O"), ("H 立式过板", "H"), ("L 立贴", "L"), ("J 卧式过板", "J"),
    ("R 卧贴", "R"), ("S 上接", "S"), ("X 下接", "X"), ("Z 直针", "Z"), ("W 弯针", "W")])
TYPE_CODE_SHELL = opt([("空 上下通用", ""), ("A 上铁壳", "A"), ("B 下铁壳", "B")])
TYPE_CODE_HOOK = opt([("空 左右通用", ""), ("A 左卡钩", "A"), ("B 右卡钩", "B")])
MATERIAL_PLASTIC = opt([
    ("1 PA66[有卤]", "1"), ("2 PA66[无卤]", "2"), ("3 PA46", "3"), ("4 PA9T", "4"),
    ("5 PA6T[有卤]", "5"), ("6 PA6T[无卤]", "6"), ("7 PBT", "7"), ("8 LCP", "8"),
    ("9 PA66 灼热丝", "9"), ("0 其他（PA10T）", "0")])
MATERIAL_METAL = opt([
    ("1 黄铜（青铜）", "1"), ("2 磷铜（磷青铜）", "2"), ("3 不锈钢", "3"),
    ("4 铍铜", "4"), ("5 高导铜", "5")])
ROWS = opt([("空（单排或奇数双排）", ""), ("1 单排[1x]", "1"), ("2x 双排[2x]", "2x")])
COLOR = opt([("空 本色", ""), ("A 白色", "A"), ("B 黑色", "B"), ("C 红色", "C"),
             ("D 黄色", "D"), ("E 蓝色", "E"), ("F 灰色", "F"), ("G 米色", "G"),
             ("H 青色", "H"), ("I 紫色", "I"), ("J 花白色", "J")])
PACKING = opt([("空 PE袋", ""), ("A 卷装（载带）", "A"), ("B 管装", "B"), ("C 盒装", "C")])
PICKUP = opt([("空 不加盖/不贴麦拉", ""), ("1 加盖子", "1"), ("2 贴麦拉", "2")])
PLATING = opt([("A 先冲后镀", "A"), ("B 先镀后冲", "B")])
PLATE_MAT = opt([("0 素材", "0"), ("1 镀锡", "1"), ("2 镀雾锡", "2"),
                 ("3 镀全金（3A=2μ″ 3B=3μ″…）", "3"), ("4 镀半金（4A=2μ″…）", "4")])
LR = opt([("空 左右通用", ""), ("A 左", "A"), ("B 右", "B")])

# 常用字段工厂
def f_pitch():
    return fld("fld-pitch", "① P距", "pitch", required=True,
               placeholder="0.5 / 1.0 / 1.25 / 1.5 / 2.0 / 2.5 / 2.54 / 3.96…；同轴类、单Pin类=000")


def f_bigclass():
    return fld("fld-bigclass", "② 大类", "bigClass", ui="select", placeholder="默认 T（压接式类）",
               options=BIG_CLASS)


def f_series():
    return fld("fld-series", "③ 流水码", "series", required=True,
               placeholder="压接式填数字：1,2,3…；FPC 填字母：A,B,C…；其他类先数字后用字母")


def f_typecode(label, options, required=True, placeholder="按编码原则选择型态码（可空=通用）"):
    return fld("fld-typecode", label, "typeCodeNo", ui="select", required=required,
               placeholder=placeholder, options=options)


def f_material(label, options):
    return fld("fld-material", label, "material", ui="select", required=True,
               placeholder="按编码原则选择材料", options=options)


# ---------- 12 型态定义 ----------
def build_common(letter):
    return [ff("pitch", "①P距", 1), ff("bigClass", "②大类", 2, default="T"), sep(3),
            ff("series", "③流水码", 4), sep(5), const(letter, 6)]


def plastic_segments(letter, extra_w=False):
    """胶壳/胶芯/拉扣/套子/嵌件：⑦排数⑧P数⑨颜色⑩特殊码；针座再加包装/吸取盖/⑫特殊码"""
    segs = build_common(letter) + [
        ff("typeCodeNo", "⑤型态码", 7), ff("material", "⑥材料", 8), sep(9, conditional=True),
        ff("seg7", "⑦排数", 10, optional=True), ff("pins", "⑧P数", 11, suffix="P"),
        ff("seg9", "⑨颜色", 12, prefix="-", optional=True),
    ]
    if extra_w:
        segs += [ff("seg10", "⑩包装", 13, optional=True), ff("seg11", "⑪吸取盖", 14, optional=True),
                 ff("seg12", "⑫特殊码", 15, prefix="-", optional=True)]
    else:
        segs += [ff("seg10", "⑩特殊码", 13, optional=True)]
    return segs


def plastic_fields(extra_w=False):
    fields = [f_typecode("⑤ 型态码", TYPE_CODE_PLASTIC), f_material("⑥ 材料", MATERIAL_PLASTIC),
              fld("fld-rows", "⑦ 排数", "seg7", ui="select", placeholder="空=单排或奇数双排", options=ROWS),
              fld("fld-pins", "⑧ P数", "pins", required=True, placeholder="阿拉伯数字，如 3 → 3P、10 → 10P")]
    if extra_w:
        fields += [fld("fld-packing", "⑩ 包装", "seg10", ui="select", placeholder="空=PE袋", options=PACKING),
                   fld("fld-pickup", "⑪ 吸取盖", "seg11", ui="select", placeholder="空=不加盖/不贴麦拉", options=PICKUP),
                   fld("fld-special12", "⑫ 特殊码", "seg12", placeholder="如 R（带勾）/ ZJ；可空")]
    else:
        fields += [fld("fld-special10", "⑩ 特殊码", "seg10", placeholder="数字或字母，如 R / 2 / B；可空")]
    fields += [fld("fld-color", "⑨ 颜色", "seg9", ui="select", placeholder="空=本色", options=COLOR)]
    return fields


def metal_plating_segments(letter, extra_pm=False):
    """端子(T)：⑦电镀方式⑧电镀材料⑨特殊规格；端子PIN/锁扣(P/M)：再加⑨左右⑩特殊规格"""
    segs = build_common(letter) + [
        ff("typeCodeNo", "⑤型态码", 7), ff("material", "⑥材料", 8), sep(9, conditional=True),
        ff("seg7", "⑦电镀方式", 10), ff("seg8", "⑧电镀材料", 11),
    ]
    if extra_pm:
        segs += [ff("seg9", "⑨左右区分", 12, prefix="-", optional=True),
                 ff("seg10", "⑩特殊规格", 13, optional=True)]
    else:
        segs += [ff("seg9", "⑨特殊规格", 12, prefix="-", optional=True)]
    return segs


def metal_plating_fields(extra_pm=False):
    fields = [f_typecode("⑤ 型态码", TYPE_CODE_PINLOCK if extra_pm else TYPE_CODE_TERMINAL),
              f_material("⑥ 材料", MATERIAL_METAL),
              fld("fld-plating", "⑦ 电镀方式", "seg7", ui="select", required=True,
                  placeholder="选择电镀方式", options=PLATING),
              fld("fld-plate-mat", "⑧ 电镀材料", "seg8", ui="select", required=True,
                  placeholder="选择电镀材料", options=PLATE_MAT)]
    if extra_pm:
        fields += [fld("fld-lr", "⑨ 左右区分", "seg9", ui="select", placeholder="空=左右通用", options=LR),
                   fld("fld-special10m", "⑩ 特殊规格", "seg10", placeholder="数字或字母均可，如 A / 1")]
    else:
        fields += [fld("fld-special9", "⑨ 特殊规格", "seg9", placeholder="数字或字母均可，如 A / 1 / 3A")]
    return fields


CONN_TYPES = []


def add_type(code, name, letter, category, cls_ident, rule_code, segments, fields, sample):
    CONN_TYPES.append(dict(code=code, name=name, letter=letter, category=category,
                           cls=cls_ident, rule=rule_code, segments=segments,
                           fields=fields, sample=sample))


# 成品
add_type("CONN_W", "针座", "W", "成品", "jinda-conn-wafer", "PART_B05_W",
         plastic_segments("W", extra_w=True), plastic_fields(extra_w=True),
         {"pitch": "1.25", "series": "1", "typeCodeNo": "L", "material": "4", "pins": "3"})
add_type("CONN_Y", "胶壳", "Y", "成品", "jinda-conn-housing", "PART_B05_Y",
         plastic_segments("Y"), plastic_fields(), {"pitch": "2.0", "series": "2", "typeCodeNo": "O",
                                                   "material": "2", "seg7": "2x", "pins": "5", "seg9": "B"})
add_type("CONN_T", "端子", "T", "成品", "jinda-conn-terminal", "PART_B05_T",
         metal_plating_segments("T"), metal_plating_fields(),
         {"pitch": "9.95", "series": "9", "typeCodeNo": "L", "material": "2",
          "seg7": "A", "seg8": "1", "seg9": "A"})
# 半成品
add_type("CONN_B", "胶芯", "B", "半成品", "jinda-bobbin", "PART_B05_B",
         plastic_segments("B"), plastic_fields(),
         {"pitch": "1.25", "series": "3", "typeCodeNo": "O", "material": "2", "pins": "3", "seg9": "B"})
add_type("CONN_P", "端子PIN", "P", "半成品", "jinda-pin", "PART_B05_P",
         metal_plating_segments("P", extra_pm=True), metal_plating_fields(extra_pm=True),
         {"pitch": "9.95", "series": "9", "typeCodeNo": "L", "material": "2",
          "seg7": "A", "seg8": "1", "seg9": "A"})
add_type("CONN_S", "铁壳", "S", "半成品", "jinda-conn-shell", "PART_B05_S",
         build_common("S") + [ff("typeCodeNo", "⑤型态码", 7, optional=True),
                              ff("material", "⑥材料", 8), sep(9, conditional=True),
                              ff("pins", "⑦P数", 10, suffix="P"),
                              ff("seg8", "⑧特殊规格", 11, optional=True)],
         [f_typecode("⑤ 型态码", TYPE_CODE_SHELL, required=False, placeholder="空=上下通用"),
          f_material("⑥ 材料", MATERIAL_METAL),
          fld("fld-pins", "⑦ P数", "pins", required=True, placeholder="阿拉伯数字，如 30 → 30P"),
          fld("fld-special8", "⑧ 特殊规格", "seg8", placeholder="数字或字母均可，如 A / 1")],
         {"pitch": "1.0", "series": "1", "typeCodeNo": "A", "material": "3", "pins": "30"})
add_type("CONN_K", "卡钩", "K", "半成品", "jinda-conn-hook", "PART_B05_K",
         build_common("K") + [ff("typeCodeNo", "⑤左右区分", 7, optional=True),
                              ff("material", "⑥材料", 8), sep(9, conditional=True),
                              ff("seg7", "⑦特殊规格", 10, optional=True)],
         [f_typecode("⑤ 左右区分", TYPE_CODE_HOOK, required=False, placeholder="空=左右通用"),
          f_material("⑥ 材料", MATERIAL_METAL),
          fld("fld-special7", "⑦ 特殊规格", "seg7", placeholder="数字或字母均可，如 A / 1 / 3A")],
         {"pitch": "1.0", "series": "1", "material": "4", "seg7": "A"})
add_type("CONN_M", "锁扣", "M", "半成品", "jinda-lock", "PART_B05_M",
         metal_plating_segments("M", extra_pm=True), metal_plating_fields(extra_pm=True),
         {"pitch": "9.95", "series": "9", "typeCodeNo": "L", "material": "2",
          "seg7": "A", "seg8": "1", "seg9": "A"})
add_type("CONN_C", "盖子", "C", "半成品", "jinda-cover", "PART_B05_C",
         build_common("C") + [ff("typeCodeNo", "⑤型态码", 7), ff("material", "⑥材料", 8),
                              sep(9, conditional=True),
                              ff("seg9", "⑦颜色", 10, optional=True),
                              ff("seg10", "⑧特殊码", 11, optional=True)],
         [f_typecode("⑤ 型态码", TYPE_CODE_PLASTIC), f_material("⑥ 材料", MATERIAL_PLASTIC),
          fld("fld-color", "⑦ 颜色", "seg9", ui="select", placeholder="空=本色", options=COLOR),
          fld("fld-special10c", "⑧ 特殊码", "seg10", placeholder="数字或字母，如 B；可空")],
         {"pitch": "1.0", "series": "5", "typeCodeNo": "O", "material": "4", "seg9": "B", "seg10": "3"})
add_type("CONN_N", "嵌件", "N", "半成品", "jinda-conn-insert", "PART_B05_N",
         plastic_segments("N"), plastic_fields(),
         {"pitch": "0.5", "series": "1", "typeCodeNo": "C", "material": "8", "seg7": "2x", "pins": "12", "seg9": "B"})
# 配件
add_type("CONN_D", "拉扣", "D", "配件", "jinda-conn-latch", "PART_B05_D",
         plastic_segments("D"), plastic_fields(),
         {"pitch": "1.0", "series": "1", "typeCodeNo": "L", "material": "4", "seg7": "2x", "pins": "5", "seg9": "B"})
add_type("CONN_U", "套子", "U", "配件", "jinda-conn-sleeve", "PART_B05_U",
         plastic_segments("U"), plastic_fields(),
         {"pitch": "2.0", "series": "5", "typeCodeNo": "H", "material": "6", "seg7": "2x", "pins": "3", "seg9": "D"})


# ---------- 布局 ----------
def layout(fields, readonly_number=False):
    children = [
        fld("fld-number", "编号", "number", ui="input" if readonly_number else "number-preview",
            readonly=True, placeholder="编码不可修改" if readonly_number else "系统根据编码规则自动生成"),
        fld("fld-name", "名称", "name", required=True, placeholder="请输入料号名称/规格描述"),
        f_pitch(), f_bigclass(), f_series(),
    ]
    children.extend(fields)
    children.extend([
        fld("fld-cls", "分类", "clsOid", placeholder="自动取类型绑定分类", ui="classification-bound-select"),
        fld("fld-unit", "单位", "unit", placeholder="请选择单位", ui="unit-select"),
        fld("fld-source", "来源", "source", placeholder="请选择来源", ui="source-select"),
        fld("fld-desc", "描述", "description", placeholder="请输入描述（可选）", ui="textarea", rows=3),
    ])
    return json.dumps({"form": {"fields": [{"type": "layout-row", "label": "布局行", "columns": 1,
                                            "children": children, "fieldName": "row_1"}]}},
                      ensure_ascii=False)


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

    # 索引
    s, b = api("GET", "/type-definitions")
    type_idx = {td.get("code"): td for td in (b.get("data") or [])}
    s, b = api("GET", "/classifications/tree")
    cls_idx = {}

    def walk(nodes):
        for n in nodes:
            cls_idx[n.get("identifier")] = n
            walk(n.get("children") or [])
    walk(b.get("data") or [])

    for i, t in enumerate(CONN_TYPES):
        print(f"\n[{t['code']}] {t['name']}（{t['category']}，④{t['letter']}）")
        # 1) 规则
        rule = {"code": t["rule"], "name": f"津达连接器编号-{t['name']}（B05-{t['letter']}）",
                "enabled": True, "segments": t["segments"]}
        s, b = api("GET", f"/number-rules/{t['rule']}")
        exists = s == 200 and b.get("data")
        if exists:
            s, b = api("PUT", f"/number-rules/{t['rule']}", rule)
        else:
            s, b = api("POST", "/number-rules", rule)
        check("编码规则", s == 200 and b.get("code") == 200, b.get("message") or "")

        # 2) 类型
        td = type_idx.get(t["code"])
        body = {"code": t["code"], "name": t["name"], "parentOid": type_idx["PART"]["oid"],
                "rootTypeCode": "PART", "typeKind": "SOFT_TYPE",
                "description": f"津达连接器 · {t['category']} · {t['name']}（B05 ④{t['letter']}）",
                "sortOrder": 200 + i + 1, "enabled": True}
        if td:
            s, b = api("PUT", f"/type-definitions/{td['oid']}", body)
            type_oid = td["oid"]
        else:
            s, b = api("POST", "/type-definitions", body)
            type_oid = (b.get("data") or {}).get("oid")
        check("类型定义", s == 200 and b.get("code") == 200, b.get("message") or "")
        if not type_oid:
            continue

        # 3) 绑规则
        s, b = api("POST", "/type-number-rule-links", {"typeOid": type_oid, "numberRuleCode": t["rule"]})
        check("绑定编码规则", s == 200 and b.get("code") == 200, b.get("message") or "")

        # 4) 绑分类
        cls = cls_idx.get(t["cls"])
        if cls:
            s, b = api("POST", f"/type-definitions/{type_oid}/classification", {"classificationOid": cls["oid"]})
            check("绑定分类", s == 200 and b.get("code") == 200, b.get("message") or "")
        else:
            check("绑定分类", False, f"找不到分类节点 {t['cls']}")

        # 5) 表单布局
        for op, ro in (("create", False), ("update", True)):
            payload = {"entityOid": type_oid, "entityCode": t["code"], "operationCode": op,
                       "operationName": ("新建" if op == "create" else "编辑") + t["name"],
                       "layoutJson": layout(t["fields"], readonly_number=ro)}
            s, b = api("POST", "/page-layouts", payload)
            check(f"表单布局 {op}", s == 200 and b.get("code") == 200, b.get("message") or "")

        # 6) 预览（样例值应拼出该型态的标准号）
        s, b = api("POST", f"/number-rules/{t['rule']}/preview", t["sample"])
        print(f"    预览: {b.get('data')}  (code={b.get('code')})")

    print(f"\n完成：成功 {ok}，失败 {fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
