#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
删除分类树「连接器」下的四个料号大类节点（幂等可重跑，2026-11-28 用户拍板）：
- 胶壳 / 端子 / 针座 / 贴片（含各自间距子节点）
- 用户口径：这些是料号大类（成品），归系列/型号树管，分类树只留材料
- 前置：其下 218 个料号已改挂到「连接器」节点（SQL 执行）
- 只动 jinda-housing/jinda-smd/jinda-terminal/jinda-wafer 及其子节点，
  胶芯/盖子/锁扣/端子PIN、原材料、线束 12 类不受影响
"""
import requests

BASE = "http://localhost:8082/api"
TOKEN = None
ROOTS = ("jinda-housing", "jinda-smd", "jinda-terminal", "jinda-wafer")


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


def collect(nodes, targets):
    """收集目标标识符下的全部节点 oid（含根与子节点），全程递归"""
    for n in nodes:
        ident = n.get("identifier") or ""
        if any(ident == r or ident.startswith(r + "-") for r in ROOTS):
            targets.append(n["oid"])
        collect(n.get("children") or [], targets)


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

    s, b = api("GET", "/classifications/tree")
    targets = []
    collect(b.get("data") or [], targets)
    print(f"待删除节点：{len(targets)} 个")
    if not targets:
        print("无需操作（已删除过）")
        return

    # 按「深度」倒序删：先删最深的叶子（间距子节点），再删四个大类根
    s, b = api("GET", "/classifications/tree")

    def depth(nodes, oid, d=0):
        for n in nodes:
            if n["oid"] == oid:
                return d
            r = depth(n.get("children") or [], oid, d + 1)
            if r is not None:
                return r
        return None

    nodes = (b.get("data") or [])
    ordered = sorted(targets, key=lambda o: -(depth(nodes, o) or 0))
    for oid in ordered:
        s, r = api("DELETE", f"/classifications/{oid}")
        if s == 200 and r.get("code") == 200:
            ok += 1
            print(f"  已删 {oid}")
        else:
            fail += 1
            print(f"  删除失败 {oid}: {r.get('message') or r}")

    print(f"删除完成：成功 {ok}，失败 {fail}")


if __name__ == "__main__":
    main()
