#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
津达线束 12 类型的新建/编辑表单布局（幂等可重跑，2026-11-28）：
- 每个类型配自己的编码字段（与 JDW_* 编号规则的 FORM_FIELD 段一一对应）
- 不再继承 PART 的 B05 六字段布局（此前线束类型建单会要求填间距/系列/型态）
- 字段口径：段配置有 default 的字段（cat4/ext2/spec3/spec4/eco2）表单可留空自动兜底；
  cat1/eco（成品）、core2/wireNo/gauge/color（线材）必填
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


def field(fid, label, name, required=False, placeholder="", readonly=False, ui="input", rows=None):
    f = {"id": fid, "label": label, "fieldName": name, "placeholder": placeholder,
         "uiComponent": ui}
    if required:
        f["required"] = True
    if readonly:
        f["readonly"] = True
    if rows:
        f["rows"] = rows
    return f


def layout(fields, readonly_number=False):
    children = []
    children.append(field("fld-number", "编号", "number", readonly=True,
                          placeholder="系统根据编码规则自动生成" if not readonly_number else "编码不可修改",
                          ui="number-preview" if not readonly_number else "input"))
    children.append(field("fld-name", "名称", "name", required=True,
                          placeholder="请输入料号名称/规格描述"))
    children.extend(fields)
    children.append(field("fld-cls", "分类", "clsOid", placeholder="自动取类型绑定分类",
                          ui="classification-bound-select"))
    children.append(field("fld-unit", "单位", "unit", placeholder="请选择单位", ui="unit-select"))
    children.append(field("fld-source", "来源", "source", placeholder="请选择来源", ui="source-select"))
    children.append(field("fld-desc", "描述", "description", placeholder="请输入描述（可选）", ui="textarea", rows=3))
    return json.dumps({
        "form": {"fields": [{"type": "layout-row", "label": "布局行", "columns": 1,
                             "children": children, "fieldName": "row_1"}]}
    }, ensure_ascii=False)


def seg(label, name, required=False, placeholder=""):
    return field("fld-" + name, label, name, required=required, placeholder=placeholder)


# code -> (名称, [编码字段...])
# 字段只列「编号规则里出现的 FORM_FIELD」；default 兜底的字段可留空
TYPES = {
    "HARNESS_PRODUCT": ("线束成品", [
        seg("类别码", "cat1", required=True, placeholder="D电子线/M成型线/A汽车线/X新能源线"),
        seg("环保码", "eco", required=True, placeholder="R/H/G/C"),
        seg("类型扩充码", "ext2", placeholder="默认 00"),
        seg("特殊特性码", "spec4", placeholder="默认 0000"),
    ]),
    "HARNESS_SEMI": ("线束半成品", [
        seg("特殊特性码", "spec4", placeholder="默认 0000"),
    ]),
    "WIRE": ("线材", [
        seg("环保/执行标准码", "eco2", placeholder="默认 00"),
        seg("芯线数", "core2", required=True, placeholder="01-11"),
        seg("线材型号", "wireNo", required=True, placeholder="如 1007"),
        seg("规格", "gauge", required=True, placeholder="如 28"),
        seg("颜色码", "color", required=True, placeholder="如 RE"),
        seg("特殊特性区分码", "spec3", placeholder="默认 000"),
    ]),
    "TERMINAL_PURCH": ("端子（外购）", [
        seg("类别码", "cat4", placeholder="默认 0001（连续）/0002（单粒）"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "HOUSING_PURCH": ("胶壳（外购）", [
        seg("类别码", "cat4", placeholder="默认 0001（胶壳）/0002（杂项）/0003（护套）"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "HEADER_PURCH": ("针座（外购）", [
        seg("类别码", "cat4", placeholder="默认 0001（90°针）/0002（180°针）"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "CONNECTOR_PURCH": ("连接器（外购）", [
        seg("类别码", "cat4", placeholder="0001USB/0002DB/0003DC/0004AC/0005电源/0006高压/0007低压"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "SLEEVE": ("套管", [
        seg("类别码", "cat4", placeholder="0001热缩/0002PVC/0003玻纤/0004黄蜡/0005波纹/0006编织"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "ELEC_COMPONENT": ("电子元器件", [
        seg("类别码", "cat4", placeholder="0001电阻/0002电容/0003磁环/0004开关/0005保险丝…"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "TOOLING": ("刀模治具", [
        seg("类别码", "cat4", placeholder="0001上内刀/0002下内刀…"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "RESIN": ("胶料", [
        seg("类别码", "cat4", placeholder="0001PVC/0002PE/0003PP"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
    "AUX_MATERIAL": ("辅料", [
        seg("类别码", "cat4", placeholder="0001纸箱/0002PE袋/0003气泡膜…"),
        seg("扩展码", "ext2", placeholder="默认 00"),
    ]),
}


def main():
    login()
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
    print(f"表单布局就绪：成功 {ok}，失败 {fail}")


if __name__ == "__main__":
    main()
