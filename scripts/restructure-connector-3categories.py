#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
连接器分类树按「3 大类」重构（幂等可重跑，2026-11-28 用户拍板）。

目标结构：
津达产品
├── 连接器
│   ├── 成品
│   │   ├── 针座（W）┬ DIP 插件 / SMD 贴片
│   │   │            └ 胶壳（Y） / 端子（T）
│   ├── 半成品
│   │   ├── 胶芯（B） / 端子PIN（P） / 铁壳（S） / 卡钩（K） / 锁扣（M） / 盖子（C） / 嵌件（N）
│   ├── 配件
│   │   ├── 拉扣（D） / 套子（U）
│   └── 原材料（原有 54 件材料不动；载带节点归位到原材料）
└── 线束（12 类，不动）

料号归档：按料号第④码把「连接器」节点上的成品/半成品/配件挂到对应型态节点；
解析不了的（旧 8 位码、个别手写号）留在「连接器」节点，脚本末尾报告数量。

只动 jinda-* 节点与料号 cls_oid，不动类型/编号规则/容器；可重复执行。
"""
import json
import re
import subprocess
import requests

BASE = "http://localhost:8082/api"
TOKEN = None

# 3 大类（父 → 子型态）
CATEGORIES = {
    "jinda-conn-finished":  ("成品", [
        ("jinda-conn-wafer", "针座"),
        ("jinda-conn-housing", "胶壳"),
        ("jinda-conn-terminal", "端子"),
    ]),
    "jinda-conn-semi": ("半成品", [
        ("jinda-bobbin", "胶芯"),
        ("jinda-pin", "端子PIN"),
        ("jinda-conn-shell", "铁壳"),
        ("jinda-conn-hook", "卡钩"),
        ("jinda-lock", "锁扣"),
        ("jinda-cover", "盖子"),
        ("jinda-conn-insert", "嵌件"),
    ]),
    "jinda-conn-accessory": ("配件", [
        ("jinda-conn-latch", "拉扣"),
        ("jinda-conn-sleeve", "套子"),
    ]),
}

# 针座下的两种形态（2026-11-28 用户要求）：DIP 插件 / SMD 贴片
WAFER_SHAPES = [("jinda-conn-wafer-dip", "DIP 插件"), ("jinda-conn-wafer-smd", "SMD 贴片")]

# 料号第④码 → 型态节点
TYPE_NODE = {
    "W": "jinda-conn-wafer", "Y": "jinda-conn-housing", "T": "jinda-conn-terminal",
    "B": "jinda-bobbin", "P": "jinda-pin", "S": "jinda-conn-shell",
    "K": "jinda-conn-hook", "M": "jinda-lock", "C": "jinda-cover",
    "N": "jinda-conn-insert", "D": "jinda-conn-latch", "U": "jinda-conn-sleeve",
}

NUM_PAT = re.compile(r"^([0-9.]+[TFYAEHCNB])-([^-]+)-([A-Z])([A-Z0-9]*)")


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


# 单租户口径（防误伤）：所有直连 psql 的 ck_part 语句都必须带本租户条件
TENANT = "f91b1946-f4cc-44ff-a32e-46fb184ee109"


def psql(sql, tuples_only=True):
    """执行 SQL（分类改挂走 SQL：PUT /parts/{oid} 是部分更新，会把 type_definition_code 等字段清空）。"""
    args = ["docker", "exec", "plm-app-db", "psql", "-U", "plm", "-d", "ck_plm"]
    if tuples_only:
        args += ["-t", "-A", "-F", "|"]
    args += ["-c", sql]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return [l for l in r.stdout.splitlines() if l.strip()]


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
            idx[n.get("identifier")] = n
            walk(n.get("children") or [])

    walk(b.get("data") or [])
    return idx


def ensure_child(parent_oid, identifier, name):
    """幂等：存在则修正 parent/name，不存在则建。返回 oid。"""
    idx = tree_index()
    node = idx.get(identifier)
    if node:
        changed = False
        if node.get("parentOid") != parent_oid:
            node["parentOid"] = parent_oid
            changed = True
        if node.get("name") != name:
            node["name"] = name
            node["displayName"] = name
            changed = True
        if changed:
            s, b = api("PUT", f"/classifications/{node['oid']}", node)
            assert s == 200 and b.get("code") == 200, f"更新节点失败 {identifier}: {b.get('message')}"
        return node["oid"]
    s, b = api("POST", "/classifications", {
        "code": identifier, "name": name,
        "identifier": identifier, "displayName": name,
        "parentOid": parent_oid,
    })
    assert s == 200 and b.get("code") == 200, f"创建节点失败 {identifier}: {b.get('message') or b}"
    return (b.get("data") or {}).get("oid") or tree_index()[identifier]["oid"]


def main():
    login()
    idx = tree_index()
    conn = idx.get("jinda-connector")
    assert conn, "找不到「连接器」节点"
    conn_oid = conn["oid"]
    material_oid = idx.get("jinda-material", {}).get("oid")

    # 1) 3 大类 + 型态节点
    created = 0
    for cat_ident, (cat_name, leaves) in CATEGORIES.items():
        cat_oid = ensure_child(conn_oid, cat_ident, cat_name)
        for leaf_ident, leaf_name in leaves:
            ensure_child(cat_oid, leaf_ident, leaf_name)
            created += 1
        print(f"  {cat_name}: {len(leaves)} 个型态节点")

    # 1.1) 针座下的 DIP/SMD 两种形态
    wafer_oid = tree_index()["jinda-conn-wafer"]["oid"]
    for ident, nm in WAFER_SHAPES:
        ensure_child(wafer_oid, ident, nm)
        print(f"  针座 → {nm}")

    # 2) 载带（材料）归位到原材料
    if material_oid and "jinda-zaidai" in tree_index():
        z = tree_index()["jinda-zaidai"]
        if z.get("parentOid") != material_oid:
            z["parentOid"] = material_oid
            s, b = api("PUT", f"/classifications/{z['oid']}", z)
            print("  载带 → 原材料:", s == 200 and b.get("code") == 200)

    # 3) 料号按第④码归档（只动当前挂在「连接器」节点上的）
    idx = tree_index()
    target_oid = {k: idx[v]["oid"] for k, v in TYPE_NODE.items() if v in idx}
    rows = psql(f"select oid, number from ck_part where cls_oid='{conn_oid}' and tenant_oid='{TENANT}';")
    moved, unknown = 0, []
    groups = {}
    for line in rows:
        oid, _, num = line.partition("|")
        m = NUM_PAT.match(num)
        tgt = target_oid.get(m.group(3)) if m else None
        if not tgt:
            unknown.append(num)
            continue
        groups.setdefault(tgt, []).append(oid)
    for tgt, oids in groups.items():
        in_list = ",".join(f"'{o}'" for o in oids)
        psql(f"update ck_part set cls_oid='{tgt}' where oid in ({in_list}) and tenant_oid='{TENANT}';")
        moved += len(oids)

    # 4) 输出结果树 + 核对数量
    idx = tree_index()

    def count(cls_oid):
        out = psql(f"select count(*) from ck_part where cls_oid='{cls_oid}' and tenant_oid='{TENANT}';")
        return int(out[0]) if out else 0

    print(f"\n改挂料号：{moved} 个；留在「连接器」待人工归类 {len(unknown)} 个：{unknown}")

    def walk(nodes, name_map, d=0):
        for n in nodes:
            ident = n.get("identifier") or ""
            if ident in name_map:
                print("  " * d + f"{name_map[ident]}" + (f"（{n.get('name')}）" if n.get('name') != name_map[ident] else ""))
                walk(n.get("children") or [], name_map, d + 1)

    name_map = {"jinda-connector": "连接器"}
    for cat_ident, (cat_name, leaves) in CATEGORIES.items():
        name_map[cat_ident] = cat_name
        for leaf_ident, leaf_name in leaves:
            name_map[leaf_ident] = leaf_name
    name_map["jinda-material"] = "原材料"
    for ident, nm in WAFER_SHAPES:
        name_map[ident] = nm
    name_map["jinda-zaidai"] = "载带"

    s, b = api("GET", "/classifications/tree")

    def find(nodes, ident):
        for n in nodes:
            if n.get("identifier") == ident:
                return n
            r = find(n.get("children") or [], ident)
            if r:
                return r
        return None

    root = find(b.get("data") or [], "jinda-products")
    conn_node = find(root.get("children") or [], "jinda-connector") if root else None
    if conn_node:
        print("\n连接器树：")
        walk([conn_node], name_map, 1)
        print("\n各节点料号数：")
        for ident, nm in name_map.items():
            if ident in ("jinda-connector",):
                continue
            node = find(b.get("data") or [], ident)
            if node:
                print(f"  {nm}: {count(node['oid'])}")
        print(f"  连接器（待归类）: {count(conn_oid)}")


if __name__ == "__main__":
    main()
