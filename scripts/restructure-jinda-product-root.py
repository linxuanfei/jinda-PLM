#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
津达分类树最终口径（幂等可重跑，2026-11-28 用户拍板）：
- 顶层大文件夹「津达产品」
- 其下两个树：「连接器」「线束」
  - 连接器树 = 型态分类（贴片/针座/胶壳/端子/胶芯/盖子/锁扣/端子PIN）+ 原材料（磷铜/塑胶料/载带/纸箱等）
  - 线束树 = 12 大类（成品/半成品/线材/端子/胶壳/针座/连接器/套管/元器件/刀模/胶料/辅料）
- 全部操作只改节点 name/parentOid，oid 不变 → 料号挂接、类型-分类绑定、编号规则绑定不受影响
- 上游模板树（电子元器件/结构件）不动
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
    """取原对象 → 改 name → 回写（保留 code/identifier 等其它字段）"""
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


def create_root(identifier, name):
    s, b = api("POST", "/classifications", {
        "code": identifier, "name": name,
        "identifier": identifier, "displayName": name,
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

    # 1. 顶层大文件夹「津达产品」
    if "jinda-products" not in idx:
        check("新建根 津达产品", create_root("jinda-products", "津达产品"))
        idx = tree_index()
    root_oid = idx["jinda-products"]["oid"]

    # 2. 连接器树：改名 + 挂到津达产品下
    check("津达连接器→连接器", rename(idx["jinda-connector"]["oid"], "连接器"))
    check("连接器 挂到 津达产品", reparent(idx["jinda-connector"]["oid"], root_oid))

    # 3. 线束树：改名 + 挂到津达产品下
    check("津达线束→线束", rename(idx["jinda-wire-harness"]["oid"], "线束"))
    check("线束 挂到 津达产品", reparent(idx["jinda-wire-harness"]["oid"], root_oid))

    # 4. 原材料（磷铜/塑胶料/载带/纸箱等）→ 连接器树的材料细分
    check("原材料 挂到 连接器", reparent(idx["jinda-material"]["oid"], idx["jinda-connector"]["oid"]))

    print(f"重构完成：成功 {ok}，失败 {fail}")

    # 打印津达相关子树
    s, b = api("GET", "/classifications/tree")
    print("\n===== 津达产品分类树 =====")

    def walk(nodes, ind=""):
        for n in nodes:
            ident = n.get("identifier") or ""
            if ident.startswith(("jinda-", "jdh-")):
                print(ind + n.get("name") + f"  [{ident}]")
                walk(n.get("children") or [], ind + "  ")

    walk(b.get("data") or [])


if __name__ == "__main__":
    main()
