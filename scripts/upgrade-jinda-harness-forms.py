#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
线束新建料号表单升级（幂等可重跑，2026-11-30，用户反馈「线束新建料号还是有点乱」）：
1. 编码字段按 2026 版线束编码原则做成下拉/预填默认值（建料号不用翻文档）：
   - 封闭目录（cat1/eco/core2/eco2/cat4）→ select 带中文选项
   - 开放目录（ext2/spec4/spec3/wireNo/gauge/color）→ input 预填 defaultValue + 目录提示
2. 修复 JDW_C 特殊特性码默认值：000（3位）→ 0000（4位），与编码原则实例 C-DR00-00001-0000 对齐。
3. 同步 5 条规则的 SERIAL 流水与库里已有料号的最大号（防重号/防跳号）：
   JDW_C→579、JDW_H→56、JDW_T→40、JDW_G→48、JDW_F→11。
"""
import json
import sys
import os
import requests

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_smoke"))
from demo_auth import demo_login  # noqa: E402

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
    s, b = api("POST", "/auth/login", demo_login())
    assert s == 200 and b.get("data"), f"登录失败 {b}"
    TOKEN = b["data"]["token"]


def field(fid, label, name, required=False, placeholder="", ui="input", default=None, options=None):
    f = {"id": fid, "label": label, "fieldName": name, "placeholder": placeholder,
         "uiComponent": ui}
    if required:
        f["required"] = True
    if default is not None:
        f["defaultValue"] = default
    if options:
        f["options"] = options
    return f


def opt(label, value):
    return {"label": label, "value": value}


def layout(fields, readonly_number=False):
    children = []
    children.append(field("fld-number", "编号", "number",
                          placeholder=("系统根据编码规则自动生成" if not readonly_number else "编码不可修改"),
                          ui=("number-preview" if not readonly_number else "input")))
    children.append(field("fld-name", "名称", "name", required=True,
                          placeholder="请输入料号名称/规格描述"))
    children.extend(fields)
    children.append(field("fld-cls", "分类", "clsOid", placeholder="自动取类型绑定分类",
                          ui="classification-bound-select"))
    children.append(field("fld-unit", "单位", "unit", placeholder="请选择单位", ui="unit-select"))
    children.append(field("fld-source", "来源", "source", placeholder="请选择来源", ui="source-select"))
    children.append(field("fld-desc", "描述", "description", placeholder="请输入描述（可选）",
                          ui="textarea"))
    return json.dumps({
        "form": {"fields": [{"type": "layout-row", "label": "布局行", "columns": 1,
                             "children": children, "fieldName": "row_1"}]}
    }, ensure_ascii=False)


def seg(label, name, required=False, placeholder="", ui="input", default=None, options=None):
    return field("fld-" + name, label, name, required=required, placeholder=placeholder,
                 ui=ui, default=default, options=options)


# 编码原则 5.x 的封闭目录（下拉）
CAT_EXT_DEFAULT = "00"
EXT_PH = "扩展码，无定义用 00"


TYPES = {
    "HARNESS_PRODUCT": ("线束成品", [
        seg("类别码", "cat1", required=True, ui="select",
            options=[opt("D 电子线", "D"), opt("M 成型线", "M"),
                     opt("A 汽车线", "A"), opt("X 新能源线", "X")],
            placeholder="按编码原则选择类别码"),
        seg("环保码", "eco", required=True, ui="select",
            options=[opt("R ROHS/REACH", "R"), opt("H HF", "H"),
                     opt("G GP", "G"), opt("C CCC", "C")],
            placeholder="按编码原则选择环保码"),
        seg("类型扩充码", "ext2", default="00",
            placeholder="00 其他线束 / 01 车灯线束 / 02 传感器线束，无定义用 00"),
        seg("特殊特性码", "spec4", default="0000",
            placeholder="4位，如 0001=BYD转向灯线束1.5M长；无定义用 0000"),
    ]),
    "HARNESS_SEMI": ("线束半成品", [
        seg("特殊特性码", "spec4", default="0000",
            placeholder="4位（0000-9999），无定义用 0000"),
    ]),
    "WIRE": ("线材", [
        seg("环保/执行标准码", "eco2", ui="select",
            options=[opt("00 ROHS+REACH", "00"), opt("01 HF", "01"), opt("02 CCC", "02")],
            default="00", placeholder="按编码原则选择"),
        seg("芯线数", "core2", required=True, ui="select",
            options=[opt(f"{i:02d} {['','单芯','双芯','三芯','四芯','五芯','六芯','七芯','八芯','九芯','十芯','十一芯'][i]}线", f"{i:02d}") for i in range(1, 12)],
            placeholder="01=单芯电子线…11=11芯线"),
        seg("线材型号", "wireNo", required=True, placeholder="如 1007（UL1007）、2725（UL2725）"),
        seg("规格", "gauge", required=True, placeholder="AWG，如 28（28AWG）"),
        seg("颜色码", "color", required=True,
            placeholder="单色：WH白/BK黑/RE红/BL蓝/YL黄/GR绿/QG浅绿/PK粉红；双色如 GyW"),
        seg("特殊特性区分码", "spec3", default="000",
            placeholder="无定义用 000，需区分时追加 001/002…"),
    ]),
    "TERMINAL_PURCH": ("端子（外购）", [
        seg("类别码", "cat4", ui="select", default="0001",
            options=[opt("0001 连续端子", "0001"), opt("0002 单粒端子", "0002")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "HOUSING_PURCH": ("胶壳（外购）", [
        seg("类别码", "cat4", ui="select", default="0001",
            options=[opt("0001 胶壳", "0001"),
                     opt("0002 杂项（防水栓/防尘盖/盲堵/卡扣/盖板/垫片/尾盖/密封件）", "0002"),
                     opt("0003 软/硬护套", "0003")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "HEADER_PURCH": ("针座（外购）", [
        seg("类别码", "cat4", ui="select", default="0001",
            options=[opt("0001 90°针", "0001"), opt("0002 180°针", "0002")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "CONNECTOR_PURCH": ("连接器（外购）", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他连接器", "0000"), opt("0001 USB", "0001"), opt("0002 DB", "0002"),
                     opt("0003 DC", "0003"), opt("0004 AC", "0004"), opt("0005 电源连接器", "0005"),
                     opt("0006 高压连接器", "0006"), opt("0007 低压连接器", "0007")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "SLEEVE": ("套管", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他套管", "0000"), opt("0001 热缩套管", "0001"), opt("0002 PVC管", "0002"),
                     opt("0003 玻纤管", "0003"), opt("0004 黄蜡管", "0004"), opt("0005 波纹管", "0005"),
                     opt("0006 编织网管", "0006")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "ELEC_COMPONENT": ("电子元器件", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他电子元器件", "0000"), opt("0001 电阻", "0001"), opt("0002 电容", "0002"),
                     opt("0003 磁环", "0003"), opt("0004 开关", "0004"), opt("0005 保险丝", "0005"),
                     opt("0006 保险丝座/盒", "0006"), opt("0007 继电器", "0007"), opt("0008 NTC", "0008")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "TOOLING": ("刀模治具", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他", "0000"), opt("0001 上内刀", "0001"), opt("0002 下内刀", "0002"),
                     opt("0003 上外刀", "0003"), opt("0004 下外刀", "0004"), opt("0005 切刀", "0005"),
                     opt("0006 上切刀", "0006"), opt("0007 下切刀", "0007"), opt("0008 切刀座", "0008"),
                     opt("0009 内模", "0009"), opt("0010 外模", "0010"), opt("0011 SR模", "0011"),
                     opt("0012 磁环模", "0012"), opt("0013 螺丝模", "0013")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "RESIN": ("胶料", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他胶料", "0000"), opt("0001 PVC胶料", "0001"),
                     opt("0002 PE胶料", "0002"), opt("0003 PP胶料", "0003")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
    "AUX_MATERIAL": ("辅料", [
        seg("类别码", "cat4", ui="select", default="0000",
            options=[opt("0000 其他辅料", "0000"), opt("0001 纸箱", "0001"), opt("0002 PE袋", "0002"),
                     opt("0003 气泡膜", "0003"), opt("0004 海绵条", "0004"), opt("0005 标签", "0005"),
                     opt("0006 卡板", "0006"), opt("0007 锡丝/锡条", "0007"), opt("0008 铜箔", "0008"),
                     opt("0009 胶带", "0009")],
            placeholder="按编码原则选择类别码"),
        seg("扩展码", "ext2", default=CAT_EXT_DEFAULT, placeholder=EXT_PH),
    ]),
}


def fix_jdw_c_spec4():
    """JDW_C 特殊特性码 default 000→0000（与编码原则实例 C-DR00-00001-0000 对齐）。"""
    s, b = api("GET", "/number-rules/JDW_C")
    if s != 200 or not b.get("data"):
        print("  读取 JDW_C 失败")
        return False
    rule = b["data"]
    changed = False
    for seg in rule.get("segments") or []:
        if seg.get("segmentType") == "FORM_FIELD" and seg.get("config"):
            cfg = json.loads(seg["config"])
            if cfg.get("field") == "spec4":
                if cfg.get("default") != "0000" or "3位" in str(cfg.get("label")):
                    cfg["default"] = "0000"
                    cfg["label"] = "特殊特性码(4位，默认0000)"
                    seg["config"] = json.dumps(cfg, ensure_ascii=False)
                    changed = True
    if changed:
        s, b = api("PUT", "/number-rules/JDW_C", rule)
        ok = s == 200 and b.get("code") == 200
        print(f"  JDW_C spec4 默认值 000→0000: {'OK' if ok else b}")
        return ok
    print("  JDW_C spec4 已是 0000，无需改")
    return True


def sync_serials():
    """SERIAL 流水与库里已有料号最大号对齐（防重号/跳号）。"""
    plan = {"JDW_C": 579, "JDW_H": 56, "JDW_T": 40, "JDW_G": 48, "JDW_F": 11}
    ok = fail = 0
    for rule, value in plan.items():
        s, b = api("GET", f"/number-rules/{rule}")
        segs = (b.get("data") or {}).get("segments") or []
        serial = next((x for x in segs if x.get("segmentType") == "SERIAL"), None)
        if not serial:
            fail += 1
            print(f"  {rule}: 无 SERIAL 段")
            continue
        if (serial.get("currentValue") or 0) >= value:
            print(f"  {rule}: current={serial.get('currentValue')} ≥ 目标 {value}，跳过")
            continue
        s, r = api("POST", f"/number-rules/{rule}/reset-sequence",
                   {"segmentOid": serial.get("oid"), "value": value})
        if s == 200 and r.get("code") == 200:
            ok += 1
            print(f"  {rule}: 流水对齐到 {value}")
        else:
            fail += 1
            print(f"  {rule}: 对齐失败 {r}")
    return fail == 0


def main():
    login()
    print("== 1. JDW_C 特殊特性码默认值修复 ==")
    fix_jdw_c_spec4()
    print("== 2. SERIAL 流水对齐 ==")
    sync_serials()
    print("== 3. 12 类型表单布局升级 ==")
    s, b = api("GET", "/type-definitions")
    type_idx = {}
    for td in (b.get("data") or []):
        type_idx[td.get("code")] = {"oid": td.get("oid"), "name": td.get("name")}
    ok = fail = 0
    for code, (name, fields) in TYPES.items():
        td = type_idx.get(code)
        if not td:
            fail += 1
            print(f"  失败: 类型 {code} 不存在")
            continue
        for op, ro in (("create", False), ("update", True)):
            payload = {
                "entityOid": td["oid"],
                "entityCode": code,
                "operationCode": op,
                "operationName": ("新建" if op == "create" else "编辑") + name,
                "layoutJson": layout(fields, readonly_number=ro),
            }
            s, r = api("POST", "/page-layouts", payload)
            if s == 200 and r.get("code") == 200:
                ok += 1
            else:
                fail += 1
                print(f"  失败: {code}/{op}: {r.get('message') or r}")
    print(f"布局就绪：成功 {ok}，失败 {fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
