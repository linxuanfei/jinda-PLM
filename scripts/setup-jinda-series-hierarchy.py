#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
纠正分类树 + 建系列树分组（幂等可重跑）：

1) 分类树回退（事业部/品类结构不属于分类树，分类树只作物料目录）：
   - 「其他」及其子节点撤销：胶芯/盖子/锁扣/端子PIN 移回连接器根
   - 6 个行业子节点删除，「成品线束」改回「成品类」
   - 分类树根名保持最终口径「连接器」「线束」（津达产品根由 restructure-jinda-product-root.py 负责）

2) 系列/型号树建「事业部 → 品类 → 系列」分组：
   - 连接器（贴片/针座/胶壳/端子/其他）
   - 线束（家电消费电子/医疗/通信安防/汽车/工业设备/其他）
   - 现有系列挂入：1.25T-1 系列 → 连接器/针座；线束加工 → 线束/其他线束
"""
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
    TOKEN = b["data"]["token"]


def cls_index():
    s, b = api("GET", "/classifications/tree")
    idx = {}

    def walk(nodes):
        for n in nodes:
            idx[n.get("identifier")] = n["oid"]
            walk(n.get("children") or [])

    walk(b.get("data") or [])
    return idx


def rename_cls(oid, new_name):
    s, b = api("GET", f"/classifications/{oid}")
    node = b.get("data") or {}
    if not node or node.get("name") == new_name:
        return True
    node["name"] = new_name
    if node.get("displayName"):
        node["displayName"] = new_name
    s, b = api("PUT", f"/classifications/{oid}", node)
    return s == 200 and b.get("code") == 200


def reparent_cls(oid, new_parent_oid):
    s, b = api("GET", f"/classifications/{oid}")
    node = b.get("data") or {}
    if not node or node.get("parentOid") == new_parent_oid:
        return True
    node["parentOid"] = new_parent_oid
    s, b = api("PUT", f"/classifications/{oid}", node)
    return s == 200 and b.get("code") == 200


def delete_cls(oid):
    s, b = api("DELETE", f"/classifications/{oid}")
    return s == 200 and b.get("code") == 200


# ---------------- 系列树 ----------------

def pl_index():
    s, b = api("GET", "/product-lines/tree")
    idx = {}

    def walk(nodes):
        for n in nodes:
            idx[n.get("code")] = n["oid"]
            walk(n.get("children") or [])

    walk(b.get("data") or [])
    return idx


def create_pl(code, name, parent_oid=None):
    payload = {"code": code, "name": name, "typeDefinitionCode": "PRODUCT_LINE"}
    if parent_oid:
        payload["parentOid"] = parent_oid
    s, b = api("POST", "/product-lines", payload)
    if s == 200 and b.get("code") == 200:
        return (b.get("data") or {}).get("oid")
    print(f"  系列创建失败 {code}: {b.get('message') or b}")
    return None


def move_pl(oid, parent_oid):
    # 产品线 PUT 是整条覆盖：先取完整对象，只改 parentOid 再回写（否则 name 等列被冲成 null）
    s, b = api("GET", f"/product-lines/{oid}")
    node = b.get("data") or {}
    if not node or node.get("parentOid") == parent_oid:
        return True
    node["parentOid"] = parent_oid
    s, b = api("PUT", f"/product-lines/{oid}", node)
    return s == 200 and b.get("code") == 200


def main():
    login()
    ok = fail = 0

    def check(name, flag, extra=""):
        nonlocal ok, fail
        if flag:
            ok += 1
        else:
            fail += 1
            print(f"  失败: {name} {extra}")

    print("===== 1. 分类树回退 =====")
    ci = cls_index()
    root = ci["jinda-connector"]
    # 其他 的子节点移回根
    if "jinda-other" in ci:
        other_oid = ci["jinda-other"]
        for ident in ["jinda-bobbin", "jinda-cover", "jinda-lock", "jinda-pin"]:
            check(f"移回 {ident}", reparent_cls(ci[ident], root))
        check("删除 其他", delete_cls(other_oid))
    for ident in ["jdh-ind-appliance", "jdh-ind-medical", "jdh-ind-telecom",
                  "jdh-ind-auto", "jdh-ind-industrial", "jdh-ind-other"]:
        if ident in ci:
            check(f"删除 {ident}", delete_cls(ci[ident]))
    check("成品线束→成品类", rename_cls(ci["jdh-product"], "成品类"))
    check("分类树根名保持 连接器", rename_cls(ci["jinda-connector"], "连接器"))
    check("分类树根名保持 线束", rename_cls(ci["jinda-wire-harness"], "线束"))

    print("===== 2. 系列树分组 =====")
    pi = pl_index()
    # 连接器
    conn_oid = pi.get("CONNECTOR") or create_pl("CONNECTOR", "连接器")
    groups = {
        "CONN-SMD": ("贴片", conn_oid),
        "CONN-WAFER": ("针座", conn_oid),
        "CONN-HOUSING": ("胶壳", conn_oid),
        "CONN-TERMINAL": ("端子", conn_oid),
        "CONN-OTHER": ("其他", conn_oid),
    }
    for code, (name, parent) in groups.items():
        oid = pi.get(code) or create_pl(code, name, parent)
        pi[code] = oid
    # 线束
    harness_oid = pi.get("HARNESS") or create_pl("HARNESS", "线束")
    industries = {
        "HA-APPLIANCE": ("家电/消费电子线束", harness_oid),
        "HA-MEDICAL": ("医疗线束", harness_oid),
        "HA-TELECOM": ("通信/安防线束", harness_oid),
        "HA-AUTO": ("汽车线束", harness_oid),
        "HA-INDUSTRIAL": ("工业设备线束", harness_oid),
        "HA-OTHER": ("其他线束", harness_oid),
    }
    for code, (name, parent) in industries.items():
        oid = pi.get(code) or create_pl(code, name, parent)
        pi[code] = oid

    # 挂现有系列
    if "1.25T-1" in pi:
        check("1.25T-1 系列 → 连接器/针座", move_pl(pi["1.25T-1"], pi["CONN-WAFER"]))
    if "WIRE-HARNESS" in pi:
        check("线束加工 → 线束/其他线束", move_pl(pi["WIRE-HARNESS"], pi["HA-OTHER"]))

    print(f"\n完成：成功 {ok}，失败 {fail}")

    # 打印系列树
    s, b = api("GET", "/product-lines/tree")
    print("\n===== 系列树 =====")

    def walk(nodes, ind=""):
        for n in nodes:
            print(ind + f"{n.get('name')}  [{n.get('code')}] {n.get('nodeType')}")
            walk(n.get("children") or [], ind + "  ")

    walk(b.get("data") or [])


if __name__ == "__main__":
    main()
