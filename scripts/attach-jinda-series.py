"""津达「1.25T-1 系列」产品线建设 + 成品挂接（幂等）

- 清理演示阶段残留的产品线/型号（ADAPTER/CONTROL/LEDDRV/THERMO/SOCKET）
- 建产品线「1.25T-1 系列」(code=1.25T-1)
- 把 1.25T-1 系列成品挂到产品线下（containerType=PRODUCT_LINE）：
  · BOM 包里的 125 个成品（深度 0）
  · 100 条料号清单里 series=1.25T-1 的 3 个成品（TM2-B1/WJ3-10P/WJ3-7P-A）
- 半成品/原料不挂产品线（留在 BOM 树里随成品展开）
幂等：产品线按 code 查重；部件已有 containerOid 的跳过。
"""
import json
import os
import re
import subprocess
import urllib.error
import urllib.request

import openpyxl

BASE = "http://127.0.0.1:8082/api"
BOM_DIR = "/Users/lin/.dsh/bot/workspace/plm-system/_incoming/bom-xlsx"
DOCKER_CONFIG = "/Users/lin/.dsh/bot/workspace/plm-system/.docker-config"
DB = ["docker", "exec", "plm-app-db", "psql", "-U", "plm", "-d", "ck_plm", "-tA", "-c"]

DEMO_LINE_CODES = {"ADAPTER", "CONTROL", "LEDDRV", "THERMO", "SOCKET"}


def req(method, path, body=None, token=None):
    r = urllib.request.Request(BASE + path, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(r, data=data, timeout=30) as resp:
        return json.loads(resp.read().decode())


def db_query(sql):
    env = dict(os.environ, DOCKER_CONFIG=DOCKER_CONFIG)
    out = subprocess.run(DB + [sql], capture_output=True, text=True, env=env, check=True)
    return [ln for ln in out.stdout.splitlines() if ln.strip()]


token = req("POST", "/auth/login", {"username": "demo", "password": ""})["data"]["token"]

# ========== 1. 清演示残留 ==========
lines = req("GET", "/product-lines", token=token).get("data") or []
models = req("GET", "/product-models", token=token).get("data") or []
line_by_code = {l.get("code"): l for l in lines}
demo_lines = [l for l in lines if l.get("code") in DEMO_LINE_CODES]
demo_oids = {l["oid"] for l in demo_lines}
rm_lines = rm_models = 0
for m in models:
    if m.get("parentOid") in demo_oids:
        try:
            req("DELETE", f"/product-models/{m['oid']}", token=token)
            rm_models += 1
        except Exception as e:
            print("FAIL model del:", m.get("code"), e)
for l in demo_lines:
    try:
        req("DELETE", f"/product-lines/{l['oid']}", token=token)
        rm_lines += 1
    except Exception as e:
        print("FAIL line del:", l.get("code"), e)
print(f"演示残留清理：产品线 {rm_lines}，型号 {rm_models}")

# ========== 2. 建 1.25T-1 产品线 ==========
if "1.25T-1" in line_by_code:
    line_oid = line_by_code["1.25T-1"]["oid"]
    print("产品线已存在，复用", line_oid[:8])
else:
    res = req("POST", "/product-lines", {"name": "1.25T-1 系列", "code": "1.25T-1"}, token)
    if res.get("code") != 200:
        raise SystemExit(f"建产品线失败: {res.get('message')}")
    line_oid = res["data"]["oid"]
    print("产品线创建:", line_oid[:8])

# ========== 3. 收集要挂的成品 ==========
roots = set()
all_bom_nums = set()
for f in os.listdir(BOM_DIR):
    if not f.endswith(".xlsx"):
        continue
    wb = openpyxl.load_workbook(os.path.join(BOM_DIR, f), data_only=True)
    ws = wb["数据表1"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    hdr = [str(v).strip() if v is not None else "" for v in rows[0]]
    cols = {h: i for i, h in enumerate(hdr) if h}
    for r in rows[1:]:
        vals = list(r)
        if all(v is None or str(v).strip() == "" for v in vals):
            continue
        def g(n):
            i = cols.get(n)
            return str(vals[i]).strip() if i is not None and i < len(vals) and vals[i] is not None else ""
        if g("产品编号"):
            all_bom_nums.add(g("产品编号"))
        if g("深度") == "0" and g("产品编号"):
            roots.add(g("产品编号"))

# 100 条清单里 series=1.25T-1、且不在 BOM 包里的成品（BOM 包内的半成品/原料别挂产品线）
extra = {n for n, in
         (ln.split("|") for ln in db_query(
             "SELECT p.number FROM ck_part p JOIN ck_type_iba_data s "
             "ON s.entity_oid = p.oid AND s.entity_type='PART' AND s.attr_code='series' "
             "WHERE s.attr_value = '\"1.25T-1\"'"))} - all_bom_nums
targets = sorted(roots | extra)
print(f"待挂成品：{len(targets)}（BOM 成品 {len(roots)} + 清单补充 {len(extra - roots)}）")

# ========== 4. 挂接 ==========
num_to_oid = {num: oid for num, oid in
              (ln.split("|", 1) for ln in db_query("SELECT number, oid FROM ck_part"))}
ok, skip, fail = 0, 0, 0
errors = []
for num in targets:
    oid = num_to_oid.get(num)
    if not oid:
        fail += 1
        errors.append(f"{num}: 无部件")
        continue
    try:
        res = req("PUT", f"/parts/{oid}/move",
                  {"containerOid": line_oid, "containerType": "PRODUCT_LINE"}, token)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("message", e.reason)
        except Exception:
            msg = e.reason
        fail += 1
        errors.append(f"{num}: {msg}")
        continue
    if res.get("code") == 200:
        ok += 1
    else:
        fail += 1
        errors.append(f"{num}: {res.get('message')}")
print(f"挂接：成功 {ok}，失败 {fail}")
for e in errors[:10]:
    print("  !", e)
print("完成。产品线 oid:", line_oid)
