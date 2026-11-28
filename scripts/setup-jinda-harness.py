#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
津达线束科基础配置（幂等可重跑）：
1. 分类树：根级「津达线束」+ 12 个大类子节点
2. 软类型：12 个线束类型，挂在 PART 根类型下（能力宿主 = PART）
3. 编号规则：12 条（JDW_C/S/W/T/H/Z/L/G/E/K/P/F），绑定到对应类型
4. 类型-分类绑定：新建时表单默认归属对应大类

编码原则来源：JD线束科原材料 半成品 成品编码原则2026版.doc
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
        b = {"raw": r.text[:200]}
    return r.status_code, b


def login():
    global TOKEN
    s, b = api("POST", "/auth/login", {"username": "demo", "password": ""})
    assert s == 200 and b.get("data"), f"登录失败: {s} {b}"
    TOKEN = b["data"]["token"]
    print("登录 ok")


# ---------------- 分类 ----------------

CLS = [
    # identifier, 名称, 父(根级 None)
    ("jinda-wire-harness", "津达线束", None),
    ("jdh-product", "成品类", "jinda-wire-harness"),
    ("jdh-semi", "半成品类", "jinda-wire-harness"),
    ("jdh-wire", "线材类", "jinda-wire-harness"),
    ("jdh-terminal", "端子类", "jinda-wire-harness"),
    ("jdh-housing", "胶壳类", "jinda-wire-harness"),
    ("jdh-header", "针座类", "jinda-wire-harness"),
    ("jdh-connector", "连接器类", "jinda-wire-harness"),
    ("jdh-sleeve", "套管类", "jinda-wire-harness"),
    ("jdh-elec", "电子元器件类", "jinda-wire-harness"),
    ("jdh-tooling", "刀模类", "jinda-wire-harness"),
    ("jdh-resin", "胶料类", "jinda-wire-harness"),
    ("jdh-aux", "辅料类", "jinda-wire-harness"),
]


def setup_classifications():
    s, b = api("GET", "/classifications/tree")
    idx = {}

    def walk(nodes):
        for n in nodes:
            idx[n.get("identifier")] = n["oid"]
            walk(n.get("children") or [])

    walk(b.get("data") or [])
    created = 0
    for identifier, name, parent in CLS:
        if identifier in idx:
            continue
        payload = {"code": identifier, "name": name, "identifier": identifier,
                   "displayName": name}
        if parent:
            payload["parentOid"] = idx.get(parent)
        s, r = api("POST", "/classifications", payload)
        if s == 200 and r.get("code") == 200:
            idx[identifier] = r["data"]["oid"]
            created += 1
        else:
            print(f"  分类失败 {identifier}: {r.get('message') or r}")
    print(f"分类就绪（新建 {created}，共 {len(CLS)}）")
    return idx


# ---------------- 类型 ----------------

TYPES = [
    # code, 名称, 分类 identifier, 规则 code
    ("HARNESS_PRODUCT", "线束成品", "jdh-product", "JDW_C"),
    ("HARNESS_SEMI", "线束半成品", "jdh-semi", "JDW_S"),
    ("WIRE", "线材", "jdh-wire", "JDW_W"),
    ("TERMINAL_PURCH", "端子（外购）", "jdh-terminal", "JDW_T"),
    ("HOUSING_PURCH", "胶壳（外购）", "jdh-housing", "JDW_H"),
    ("HEADER_PURCH", "针座（外购）", "jdh-header", "JDW_Z"),
    ("CONNECTOR_PURCH", "连接器（外购）", "jdh-connector", "JDW_L"),
    ("SLEEVE", "套管", "jdh-sleeve", "JDW_G"),
    ("ELEC_COMPONENT", "电子元器件", "jdh-elec", "JDW_E"),
    ("TOOLING", "刀模治具", "jdh-tooling", "JDW_K"),
    ("RESIN", "胶料", "jdh-resin", "JDW_P"),
    ("AUX_MATERIAL", "辅料", "jdh-aux", "JDW_F"),
]


def setup_types(cls_idx):
    s, b = api("GET", "/type-definitions")
    existing = {}
    for td in (b.get("data") or []):
        existing[td.get("code")] = td.get("oid")
    part_oid = existing.get("PART")
    assert part_oid, "找不到 PART 类型"
    created = 0
    for i, (code, name, cls_id, _rule) in enumerate(TYPES):
        if code in existing:
            continue
        payload = {
            "code": code, "name": name,
            "typeKind": "SOFT_TYPE",
            "parentOid": part_oid,
            "rootTypeCode": "PART",
            "description": f"津达线束科 · {name}（编码原则2026版）",
            "sortOrder": 100 + i,
            "enabled": True,
        }
        s, r = api("POST", "/type-definitions", payload)
        if s == 200 and r.get("code") == 200:
            existing[code] = r["data"]["oid"]
            created += 1
        else:
            print(f"  类型失败 {code}: {r.get('message') or r}")
    print(f"类型就绪（新建 {created}）")
    return existing


# ---------------- 编号规则 ----------------

def ff(field, label, sort, default=None):
    cfg = {"field": field, "label": label}
    if default is not None:
        cfg["default"] = default
    return {"segmentType": "FORM_FIELD", "sortOrder": sort,
            "config": json.dumps(cfg, ensure_ascii=False), "description": label}


def const(v, sort):
    return {"segmentType": "CONST", "fixedValue": v, "sortOrder": sort}


def sep(sort):
    return {"segmentType": "SEPARATOR", "fixedValue": "-", "sortOrder": sort}


def serial(length, sort):
    return {"segmentType": "SERIAL", "serialLength": length, "serialStart": 1,
            "currentValue": 0, "sortOrder": sort, "description": f"{length}位流水"}


RULES = {
    # C-DR00-00001-0000
    "JDW_C": {"name": "线束成品编号", "segments": [
        const("C", 1), sep(2), ff("cat1", "类别码(D电子线/M成型线/A汽车线/X新能源线)", 3),
        ff("eco", "环保码(R/H/G/C)", 4), ff("ext2", "类型扩充码", 5, "00"),
        sep(6), serial(5, 7), sep(8), ff("spec4", "特殊特性码", 9, "0000"),
    ]},
    # S-R010-00001-0000
    "JDW_S": {"name": "线束半成品编号", "segments": [
        const("S", 1), sep(2), const("R010", 3), sep(4),
        serial(5, 5), sep(6), ff("spec4", "特殊特性码", 7, "0000"),
    ]},
    # W-0001-100728RE-000
    "JDW_W": {"name": "线材编号", "segments": [
        const("W", 1), sep(2), ff("eco2", "环保/执行标准码(00/01/02)", 3, "00"),
        ff("core2", "芯线数(01-11)", 4), sep(5),
        ff("wireNo", "线材型号(如1007)", 6), ff("gauge", "规格(如28)", 7),
        ff("color", "颜色码(如RE)", 8), sep(9), ff("spec3", "特殊特性区分码", 10, "000"),
    ]},
    # T/H/Z/L: 类别码4位-流水8位-扩展2位
    "JDW_T": {"name": "端子（外购）编号", "segments": [
        const("T", 1), sep(2), ff("cat4", "类别码(0001连续/0002单粒)", 3, "0001"),
        sep(4), serial(8, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_H": {"name": "胶壳（外购）编号", "segments": [
        const("H", 1), sep(2), ff("cat4", "类别码(0001胶壳/0002杂项/0003护套)", 3, "0001"),
        sep(4), serial(8, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_Z": {"name": "针座（外购）编号", "segments": [
        const("Z", 1), sep(2), ff("cat4", "类别码(0001为90°针/0002为180°针)", 3, "0001"),
        sep(4), serial(8, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_L": {"name": "连接器（外购）编号", "segments": [
        const("L", 1), sep(2), ff("cat4", "类别码(0001USB/0002DB/0003DC/0004AC/0005电源/0006高压/0007低压)", 3, "0000"),
        sep(4), serial(8, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    # G/E/K/P/F: 类别码4位-流水5位-扩展2位
    "JDW_G": {"name": "套管编号", "segments": [
        const("G", 1), sep(2), ff("cat4", "类别码(0001热缩/0002PVC/0003玻纤/0004黄蜡/0005波纹/0006编织)", 3, "0000"),
        sep(4), serial(5, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_E": {"name": "电子元器件编号", "segments": [
        const("E", 1), sep(2), ff("cat4", "类别码(0001电阻/0002电容/0003磁环/0004开关/0005保险丝…)", 3, "0000"),
        sep(4), serial(5, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_K": {"name": "刀模治具编号", "segments": [
        const("K", 1), sep(2), ff("cat4", "类别码(0001上内刀/0002下内刀…)", 3, "0000"),
        sep(4), serial(5, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_P": {"name": "胶料编号", "segments": [
        const("P", 1), sep(2), ff("cat4", "类别码(0001PVC/0002PE/0003PP)", 3, "0000"),
        sep(4), serial(5, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
    "JDW_F": {"name": "辅料编号", "segments": [
        const("F", 1), sep(2), ff("cat4", "类别码(0001纸箱/0002PE袋/0003气泡膜…)", 3, "0000"),
        sep(4), serial(5, 5), sep(6), ff("ext2", "扩展码", 7, "00"),
    ]},
}


def setup_rules():
    created = 0
    for code, spec in RULES.items():
        payload = {"code": code, "name": spec["name"], "enabled": True,
                   "segments": spec["segments"]}
        s, r = api("POST", "/number-rules", payload)
        if s == 200 and r.get("code") == 200:
            created += 1
        elif r.get("code") == 400 and "已存在" in str(r.get("message", "")):
            continue
        else:
            print(f"  规则失败 {code}: {r.get('message') or r}")
    print(f"编号规则就绪（新建 {created}，共 {len(RULES)}）")


def setup_bindings(type_idx, cls_idx):
    ok = fail = 0
    for code, name, cls_id, rule in TYPES:
        tid = type_idx.get(code)
        cid = cls_idx.get(cls_id)
        s1, r1 = api("POST", "/type-number-rule-links",
                     {"typeOid": tid, "numberRuleCode": rule})
        s2, r2 = api("POST", f"/type-definitions/{tid}/classification",
                     {"classificationOid": cid})
        if (s1 == 200 and r1.get("code") == 200
                and s2 == 200 and r2.get("code") == 200):
            ok += 1
        else:
            fail += 1
            print(f"  绑定失败 {code}: rule={r1.get('message')} cls={r2.get('message')}")
    print(f"绑定就绪（成功 {ok}，失败 {fail}）")


def verify():
    samples = [
        ("JDW_C", {"cat1": "D", "eco": "R", "ext2": "00"}, "C-DR00-"),
        ("JDW_S", {}, "S-R010-"),
        ("JDW_W", {"eco2": "00", "core2": "04", "wireNo": "2725",
                   "gauge": "28", "color": "BK"}, "W-0004-272528BK-"),
        ("JDW_T", {"cat4": "0001"}, "T-0001-"),
        ("JDW_H", {"cat4": "0002"}, "H-0002-"),
        ("JDW_Z", {"cat4": "0002"}, "Z-0002-"),
        ("JDW_L", {"cat4": "0001"}, "L-0001-"),
        ("JDW_G", {"cat4": "0001"}, "G-0001-"),
        ("JDW_E", {"cat4": "0003"}, "E-0003-"),
        ("JDW_K", {"cat4": "0001"}, "K-0001-"),
        ("JDW_P", {"cat4": "0001"}, "P-0001-"),
        ("JDW_F", {"cat4": "0001"}, "F-0001-"),
    ]
    bad = 0
    for code, ctx, prefix in samples:
        s, r = api("POST", f"/number-rules/{code}/preview", ctx)
        if s == 200 and r.get("code") == 200:
            val = r.get("data") or ""
            mark = "✓" if val.startswith(prefix) else "✗"
            if not val.startswith(prefix):
                bad += 1
            print(f"  {mark} {code}: {val}")
        else:
            bad += 1
            print(f"  ✗ {code}: {r.get('message') or r}")
    print("预览验证完成" + ("，全部符合格式" if bad == 0 else f"，{bad} 项异常"))


if __name__ == "__main__":
    login()
    cls_idx = setup_classifications()
    type_idx = setup_types(cls_idx)
    setup_rules()
    setup_bindings(type_idx, cls_idx)
    verify()
