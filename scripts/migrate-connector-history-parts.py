#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
连接器历史料号迁移（幂等，2026-11-28 用户拍板）：
1. 真料号（号码能解析出④型态）→ 改成对应新类型 CONN_W/Y/T/B/P/S/K/M/C/N/D/U；
   不动号码、名称、分类（历史号在 ERP 里跑，只换 PLM 类型归属，不重新编号）。
2. 原材料（旧 7~10 位数字码，挂在「原材料」分类）→ 换成新类型 CONN_MATERIAL（原材料），
   从「连接器料号」列表摘出去，号码不动。
3. 22 个占位/演示件（客户系列、线束类目、CONN-* 演示件）→ 删除（无 BOM/引用）；
   其中 SM1004P110H-2254S 是真线束件，归位到 HARNESS_PRODUCT（线束成品）。
4. 解析不了的 3 个真件（1.25T-1-LT-6A-9T-B、JD56LED88-…、ST-4.8-…）保持不动（用户口径：
   历史料号不做编码原则、留在库里不做变动）。

只改 ck_part.type_definition_code 与分类，不碰 ck_bom_links / 迭代 / 号码。
"""
import json
import re
import subprocess
import sys
import requests

BASE = "http://localhost:8082/api"
TOKEN = None

NUM_PAT = re.compile(r"^([0-9.]+[TFYAEHCNB])-([^-]+)-([A-Z])([A-Z0-9]*)")
LEGACY_PAT = re.compile(r"^\d{7,10}$")

TYPE_BY_LETTER = {"W": "CONN_W", "Y": "CONN_Y", "T": "CONN_T", "B": "CONN_B", "P": "CONN_P",
                  "S": "CONN_S", "K": "CONN_K", "M": "CONN_M", "C": "CONN_C", "N": "CONN_N",
                  "D": "CONN_D", "U": "CONN_U"}

# 容器锚点件（系列/型号创建时由 ContainerPartProvisioner 自动生成，编号=容器 code）
# 绝不进删除名单 —— 2026-11-28 复盘：本清单曾含 PART-202611-0063 / WIRE-HARNESS / CONNECTOR
# 与 6 个客户系列码，误删了容器同名件锚点。迁移只删「CONN-*/HA-* 演示件」这类真占位。
CONTAINER_ANCHORS = {"1.25T-1", "WIRE-HARNESS", "CONNECTOR", "SM1254", "SM1004", "SM1504",
                     "82J11A", "3.15", "C.35"}
PLACEHOLDERS = ["CONN-SMD", "CONN-WAFER", "CONN-HOUSING",
                "CONN-TERMINAL", "CONN-OTHER", "HARNESS", "HA-APPLIANCE", "HA-MEDICAL",
                "HA-TELECOM", "HA-AUTO", "HA-INDUSTRIAL", "HA-OTHER"]
REAL_HARNESS = "SM1004P110H-2254S"

# 单租户口径（防误伤）：所有直连 psql 的 ck_part 语句都必须带本租户条件
TENANT = "f91b1946-f4cc-44ff-a32e-46fb184ee109"

KEEP_UNCHANGED = ["1.25T-1-LT-6A-9T-B", "JD56LED88-110010311-OP", "ST-4.8-TM1-A2-S-0.8"]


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


def psql(sql):
    args = ["docker", "exec", "plm-app-db", "psql", "-U", "plm", "-d", "ck_plm", "-t", "-A", "-F", "|", "-c", sql]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return [l for l in r.stdout.splitlines() if l.strip()]


def login():
    global TOKEN
    s, b = api("POST", "/auth/login", {"username": "demo", "password": ""})
    assert s == 200 and b.get("data"), f"登录失败 {b}"
    TOKEN = b["data"]["token"]


def ensure_material_type():
    """原材料类型 CONN_MATERIAL（挂 PART 下，绑 原材料 分类；不绑编号规则——历史号不重排）"""
    s, b = api("GET", "/type-definitions")
    idx = {t.get("code"): t for t in (b.get("data") or [])}
    part = idx.get("PART")
    assert part, "找不到 PART 类型"
    body = {"code": "CONN_MATERIAL", "name": "原材料", "parentOid": part["oid"],
            "rootTypeCode": "PART", "typeKind": "SOFT_TYPE",
            "description": "津达连接器 · 原材料（历史号，不套编码原则）",
            "sortOrder": 230, "enabled": True}
    td = idx.get("CONN_MATERIAL")
    if td:
        s, b = api("PUT", f"/type-definitions/{td['oid']}", body)
        oid = td["oid"]
    else:
        s, b = api("POST", "/type-definitions", body)
        oid = (b.get("data") or {}).get("oid")
    assert s == 200 and b.get("code") == 200, f"原材料类型创建失败 {b.get('message')}"

    # 绑原材料分类（jinda-material）
    tree = api("GET", "/classifications/tree")[1].get("data") or []
    cls_oid = None

    def find(nodes, ident):
        nonlocal cls_oid
        for n in nodes:
            if n.get("identifier") == ident:
                cls_oid = n["oid"]
            find(n.get("children") or [], ident)
    find(tree, "jinda-material")
    if cls_oid:
        api("POST", f"/type-definitions/{oid}/classification", {"classificationOid": cls_oid})
    return oid


def main():
    login()
    before = int(psql(f"select count(*) from ck_part where tenant_oid='{TENANT}';")[0])
    print(f"迁移前料号总数：{before}")

    material_oid = ensure_material_type()
    print("原材料类型就绪")

    rows = psql(f"select oid, number, name, coalesce(cls_oid,''), coalesce(container_type,'') "
                f"from ck_part where type_definition_code='PART' and tenant_oid='{TENANT}';")
    # 容器锚点判据（2026-11-28 复盘）：编号=所属容器 code 的才叫锚点，不能只凭
    # container_type 一刀切 —— 真正挂在产品线下、但编号是 B05/历史号的普通零件
    # 也在产品线下，它们该照常参与迁移。容器码从库内动态取，新环境重放也安全。
    line_codes = {x.strip() for x in psql(
        f"select code from ck_product_line where tenant_oid='{TENANT}';") if x.strip()}
    anchor_codes = line_codes | CONTAINER_ANCHORS
    plan = {"typed": {}, "material": [], "delete": [], "harness": None, "keep": []}
    for line in rows:
        oid, num, name, cls, container_type = line.split("|")
        if container_type and num in anchor_codes:
            # 容器锚点件（ContainerPartProvisioner 自动生成）：永不删除、不改类型
            plan["keep"].append(num)
            continue
        if num in KEEP_UNCHANGED:
            plan["keep"].append(num)
            continue
        if num == REAL_HARNESS:
            plan["harness"] = oid
            continue
        if num in PLACEHOLDERS:
            plan["delete"].append((oid, num))
            continue
        m = NUM_PAT.match(num)
        if m and m.group(3) in TYPE_BY_LETTER:
            plan["typed"].setdefault(TYPE_BY_LETTER[m.group(3)], []).append(oid)
        elif LEGACY_PAT.match(num):
            plan["material"].append(oid)
        else:
            plan["keep"].append(num)

    total_planned = sum(len(v) for v in plan["typed"].values()) + len(plan["material"]) + \
        len(plan["delete"]) + (1 if plan["harness"] else 0) + len(plan["keep"])
    print(f"计划：真料号 {sum(len(v) for v in plan['typed'].values())}、原材料 {len(plan['material'])}、"
          f"删除占位 {len(plan['delete'])}、线束归位 {1 if plan['harness'] else 0}、保持不动 {len(plan['keep'])}"
          f"（合计 {total_planned}）")

    # 1) 真料号改类型
    moved = 0
    for code, oids in plan["typed"].items():
        in_list = ",".join(f"'{o}'" for o in oids)
        psql(f"update ck_part set type_definition_code='{code}' where oid in ({in_list}) and tenant_oid='{TENANT}';")
        moved += len(oids)
        print(f"  → {code}: {len(oids)}")

    # 2) 原材料改类型
    if plan["material"]:
        in_list = ",".join(f"'{o}'" for o in plan["material"])
        psql(f"update ck_part set type_definition_code='CONN_MATERIAL' where oid in ({in_list}) and tenant_oid='{TENANT}';")
        print(f"  → CONN_MATERIAL: {len(plan['material'])}")

    # 3) 线束真件归位
    if plan["harness"]:
        psql(f"update ck_part set type_definition_code='HARNESS_PRODUCT' where oid='{plan['harness']}' and tenant_oid='{TENANT}';")
        tree = api("GET", "/classifications/tree")[1].get("data") or []
        target = None

        def find(nodes, ident):
            nonlocal target
            for n in nodes:
                if n.get("identifier") == ident:
                    target = n["oid"]
                find(n.get("children") or [], ident)
        find(tree, "jdh-product")
        if target:
            psql(f"update ck_part set cls_oid='{target}' where oid='{plan['harness']}' and tenant_oid='{TENANT}';")
        print(f"  → {REAL_HARNESS} 归位 HARNESS_PRODUCT")

    # 4) 删除占位件（走接口，级联清理迭代）
    deleted = 0
    for oid, num in plan["delete"]:
        s, b = api("DELETE", f"/parts/{oid}")
        if s == 200 and b.get("code") == 200:
            deleted += 1
        else:
            print(f"  删除失败 {num}: {b.get('message')}")

    print(f"\n完成：改类型 {moved + len(plan['material']) + (1 if plan['harness'] else 0)}，删除 {deleted}，保持不动 {len(plan['keep'])}")
    print("保持不动：", plan["keep"])

    after = int(psql("select count(*) from ck_part;")[0])
    print(f"迁移后料号总数：{after}（减少 {before - after}）")
    dist = psql("select type_definition_code, count(*) from ck_part group by 1 order by 2 desc;")
    print("类型分布：")
    for d in dist:
        print("  ", d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
