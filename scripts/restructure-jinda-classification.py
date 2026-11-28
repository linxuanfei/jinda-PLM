#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
津达分类树重构（幂等可重跑）：
- 顶层两大事业部：连接器 / 线束
- 连接器下 5 品类：贴片 / 针座 / 胶壳 / 端子 / 其他（胶芯/盖子/锁扣/端子PIN 归入其他）
- 线束下：成品线束（6 行业大类：家电消费电子/医疗/通信安防/汽车/工业设备/其他）+ 半成品 + 材料大类
- 分类节点改名用「取原对象→改字段→回写」，避免整条更新丢字段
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
    assert s == 200 and b.get("data"), f"登录失败 {b}"
    TOKEN = b["data"]["token"]


def tree_index():
    s, b = api("GET", "/classifications/tree")
    idx = {}

    def walk(nodes):
        for n in nodes:
            idx[n.get("identifier")] = {"oid": n["oid"], "name": n.get("name")}
            walk(n.get("children") or [])

    walk(b.get("data") or [])
    return idx


def rename(oid, new_name):
    """取原对象 → 改 name → 回写（保留 code/identifier/displayName 等其它字段）"""
    s, b = api("GET", f"/classifications/{oid}")
    node = b.get("data") or {}
    if not node or node.get("name") == new_name:
        return True
    node["name"] = new_name
    if node.get("displayName"):
        node["displayName"] = new_name
    s, b = api("PUT", f"/classifications/{oid}", node)
    return s == 200 and b.get("code") == 200


def reparent(oid, new_parent_oid):
    s, b = api("GET", f"/classifications/{oid}")
    node = b.get("data") or {}
    if not node or node.get("parentOid") == new_parent_oid:
        return True
    node["parentOid"] = new_parent_oid
    s, b = api("PUT", f"/classifications/{oid}", node)
    return s == 200 and b.get("code") == 200


def create_child(parent_oid, identifier, name):
    s, b = api("POST", "/classifications", {
        "code": identifier, "name": name,
        "identifier": identifier, "displayName": name,
        "parentOid": parent_oid,
    })
    return s == 200 and b.get("code") == 200


def main():
    login()
    idx = tree_index()
    ok = fail = 0

    def check(name, flag, extra=""):
        nonlocal ok, fail
        if flag:
            ok += 1
        else:
            fail += 1
            print(f"  失败: {name} {extra}")

    # ===== 连接器 =====
    check("津达连接器→连接器", rename(idx["jinda-connector"]["oid"], "连接器"))
    # 其他 节点
    if "jinda-other" not in idx:
        check("新建 其他", create_child(idx["jinda-connector"]["oid"], "jinda-other", "其他"))
        idx = tree_index()
    other_oid = idx["jinda-other"]["oid"]
    for ident in ["jinda-bobbin", "jinda-cover", "jinda-lock", "jinda-pin"]:
        check(f"移动 {ident} → 其他", reparent(idx[ident]["oid"], other_oid))

    # ===== 线束 =====
    check("津达线束→线束", rename(idx["jinda-wire-harness"]["oid"], "线束"))
    check("成品类→成品线束", rename(idx["jdh-product"]["oid"], "成品线束"))
    industries = [
        ("jdh-ind-appliance", "家电/消费电子线束"),
        ("jdh-ind-medical", "医疗线束"),
        ("jdh-ind-telecom", "通信/安防线束"),
        ("jdh-ind-auto", "汽车线束"),
        ("jdh-ind-industrial", "工业设备线束"),
        ("jdh-ind-other", "其他线束"),
    ]
    for ident, name in industries:
        if ident not in idx:
            check(f"新建 {name}", create_child(idx["jdh-product"]["oid"], ident, name))
            idx = tree_index()

    print(f"重构完成：成功 {ok}，失败 {fail}")

    # 打印新树
    s, b = api("GET", "/classifications/tree")
    print("\n===== 新分类树（津达相关）=====")

    def walk(nodes, ind=""):
        for n in nodes:
            ident = n.get("identifier") or ""
            if ident.startswith(("jinda-", "jdh-", "jinda")):
                print(ind + n.get("name") + f"  [{ident}]")
                walk(n.get("children") or [], ind + "  ")

    walk(b.get("data") or [])


if __name__ == "__main__":
    main()
