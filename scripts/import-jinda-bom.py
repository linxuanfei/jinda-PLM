"""津达 1.25T-1 系列 BOM 正式导入（22 张表 / 131 成品 / 1601 行）

数据来源：_incoming/bom-xlsx/*.xlsx（由 LibreOffice 从 .xls 转换）

映射方案：
- 产品编号(内部料号) → Part.number（主键）；产品名称 → Part.name
- 产品角色：自制件→自制 / 委外件→委外 / 外购件→采购 → PartIteration.source
- 单位 → PartIteration.unit；数量+单位 → BomLinks.quantity/unit
- 分类按 B05 型态字母：W针座/Y胶壳/T端子/B胶芯/P端子PIN/C盖子/M锁扣，
  原材料(8/9 位数字编码) → 根级「原材料」分类（独立于连接器）；W/Y/T 挂 1.25mm 间距子节点
- IBA 平铺属性：series=1.25T-1、productModel(产品型号)、weight(单重)、moldNo(模具编号)
- BOM 行挂父件最新迭代（非精确引用，跟随最新版本）
- 数量归一化：源表数量按「成品绝对用量」书写（3P 针座→3 端子→3 素材），
  共享半成品在每个成品 BOM 里重复展开；导入时按 每1个父件用量 = 子件数量/父件行数量 归一，
  同一 (父件,子件,单位) 只保留一行。归一后数值不一致的记入冲突清单。

幂等：料号按 number 查重跳过；BOM 行按 (父迭代, 子件, 数量, 单位) 查重跳过。
注意：脚本通过 docker exec 直读数据库做查重快照（只读，不写库）。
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


def req(method, path, body=None, token=None):
    r = urllib.request.Request(BASE + path, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(r, data=data, timeout=30) as resp:
        return json.loads(resp.read().decode())


def db_query(sql):
    """docker exec psql 直读数据库（只读快照），返回逐行文本列表"""
    env = dict(os.environ, DOCKER_CONFIG=DOCKER_CONFIG)
    out = subprocess.run(DB + [sql], capture_output=True, text=True, env=env, check=True)
    return [ln for ln in out.stdout.splitlines() if ln.strip()]


# ========== 0. 登录 ==========
token = req("POST", "/auth/login", {"username": "demo", "password": ""})["data"]["token"]
print("login ok")

# ========== 1. 分类树（补建 BOM 需要的 5 个分类） ==========
NEW_CATS = [
    ("jinda-bobbin", "胶芯", "jinda-connector"),
    ("jinda-pin", "端子PIN", "jinda-connector"),
    ("jinda-cover", "盖子", "jinda-connector"),
    ("jinda-lock", "锁扣", "jinda-connector"),
    ("jinda-material", "原材料", None),   # 根级：原料不属于连接器零件
]
tree = req("GET", "/classifications/tree", token=token)["data"]
idx = {}


def index_tree(nodes):
    for n in nodes:
        idx[n.get("identifier")] = n["oid"]
        if n.get("children"):
            index_tree(n["children"])


index_tree(tree)
created_cls = 0
for identifier, display, parent in NEW_CATS:
    if identifier in idx:
        continue
    res = req("POST", "/classifications", {
        "code": identifier, "name": display,
        "identifier": identifier, "displayName": display,
        "parentOid": idx.get(parent),
    }, token)
    if res.get("code") == 200:
        idx[identifier] = res["data"]["oid"]
        created_cls += 1
    else:
        print("FAIL cls:", identifier, res.get("message"))
print(f"分类就绪（新建 {created_cls}）")

# 型态字母 → 分类节点（W/Y/T 用 1.25mm 间距子节点，与已导入的 93 条一致）
TYPE_CAT = {
    "W": "jinda-wafer-1.25mm",
    "Y": "jinda-housing-1.25mm",
    "T": "jinda-terminal-1.25mm",
    "B": "jinda-bobbin",
    "P": "jinda-pin",
    "C": "jinda-cover",
    "M": "jinda-lock",
    "L": "jinda-housing-1.25mm",   # LT-6A-9T-B 胶壳成品，按胶壳归类（见报告疑问）
}
ROLE_TO_SOURCE = {"自制件": "自制", "委外件": "委外", "外购件": "采购"}


def cls_for(num):
    if re.fullmatch(r"\d{8,9}", num):
        return idx.get("jinda-material")
    sp = num.split("-")
    if len(sp) >= 3 and sp[2] and sp[2][0].isalpha():
        return idx.get(TYPE_CAT.get(sp[2][0]))
    return None


# ========== 2. 解析 22 张 BOM 表（数量按「每 1 个父件」归一化） ==========
files = sorted(os.path.join(BOM_DIR, f) for f in os.listdir(BOM_DIR) if f.endswith(".xlsx"))
parts = {}       # num -> merged info
pairs = {}       # (parentNum, childNum, unit) -> per-unit qty
pair_conflicts = []   # 同一 (父,子,单位) 归一后数量不一致
parse_warn = []
for f in files:
    wb = openpyxl.load_workbook(f, data_only=True)
    if "数据表1" not in wb.sheetnames:
        parse_warn.append(f"{os.path.basename(f)}: 无数据表1")
        continue
    ws = wb["数据表1"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    hdr = [str(v).strip() if v is not None else "" for v in rows[0]]
    cols = {h: i for i, h in enumerate(hdr) if h}

    def g(vals, name):
        i = cols.get(name)
        if i is None or i >= len(vals) or vals[i] is None:
            return ""
        return str(vals[i]).strip()

    stack = []  # (num, depth, qty)
    for rno, r in enumerate(rows[1:], start=3):
        vals = list(r)
        if all(v is None or str(v).strip() == "" for v in vals):
            continue
        num = g(vals, "产品编号")
        if not num:
            parse_warn.append(f"{os.path.basename(f)} 行{rno}: 无产品编号")
            continue
        try:
            depth = int(float(g(vals, "深度")))
        except ValueError:
            parse_warn.append(f"{os.path.basename(f)} 行{rno}: 深度异常 {g(vals, '深度')}")
            continue
        try:
            qty = float(g(vals, "数量"))
        except ValueError:
            qty = 1.0
        d = parts.setdefault(num, {
            "name": g(vals, "产品名称"), "role": g(vals, "产品角色"),
            "model": g(vals, "产品型号"), "unit": g(vals, "单位"),
            "weight": g(vals, "单重"), "mold": g(vals, "模具编号"),
            "is_root": False,
        })
        if depth == 0:
            d["is_root"] = True
            stack = [(num, 0, qty)]
        else:
            while stack and stack[-1][1] >= depth:
                stack.pop()
            if not stack:
                parse_warn.append(f"{os.path.basename(f)} 行{rno}: 深度{depth}无父件")
                stack = [(num, depth, qty)]
                continue
            pnum, _, pqty = stack[-1]
            per_unit = round(qty / pqty, 6) if pqty else qty
            unit = g(vals, "单位")
            key = (pnum, num, unit)
            if key in pairs and abs(pairs[key] - per_unit) > 1e-9:
                pair_conflicts.append((f, rno, pnum, num, unit, pairs[key], per_unit))
            else:
                pairs[key] = per_unit
            stack.append((num, depth, qty))

print(f"解析完成：{len(files)} 文件，{len(parts)} 个料号，"
      f"{len(pairs)} 条归一化 BOM 行，警告 {len(parse_warn)}，数量冲突 {len(pair_conflicts)}")
for w in parse_warn[:10]:
    print("  !", w)
for c in pair_conflicts[:20]:
    print("  !! 数量冲突", c[1:])

# ========== 3. 建/找部件，拿迭代 oid ==========
existing = {num: oid for num, oid in
            (ln.split("|", 1) for ln in db_query("SELECT number, oid FROM ck_part"))}
print("库中已有部件:", len(existing))

ok_new, skip_exist, fail_part = 0, 0, 0
errors = []
iter_oid = {}

for num, d in parts.items():
    if num in existing:
        skip_exist += 1
        oid = existing[num]
    else:
        body = {
            "number": num,
            "name": d["name"] or num,
            "clsOid": cls_for(num),
            "source": ROLE_TO_SOURCE.get(d["role"]),
            "unit": d["unit"] or None,
            "series": "1.25T-1",
        }
        if d["model"]:
            body["productModel"] = d["model"]
        if d["weight"]:
            body["weight"] = d["weight"]
        if d["mold"]:
            body["moldNo"] = d["mold"]
        try:
            res = req("POST", "/parts", body, token)
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode()).get("message", e.reason)
            except Exception:
                msg = e.reason
            fail_part += 1
            errors.append(f"{num}: {msg}")
            continue
        if res.get("code") == 200 and res.get("data") and res["data"].get("oid"):
            oid = res["data"]["oid"]
            existing[num] = oid   # 写回索引，BOM 行按料号取子件 oid
            ok_new += 1
        else:
            fail_part += 1
            errors.append(f"{num}: {res.get('message')}")
            continue
    # 拿最新迭代 oid
    try:
        detail = req("GET", f"/parts/{oid}", token=token)["data"] or {}
        it = detail.get("iterationOid")
        if not it:
            fail_part += 1
            errors.append(f"{num}: 无迭代 oid")
            continue
        iter_oid[num] = it
    except Exception as e:
        fail_part += 1
        errors.append(f"{num}: 迭代查询失败 {e}")

print(f"部件：新建 {ok_new}，已存在 {skip_exist}，失败 {fail_part}")
for e in errors[:10]:
    print("  !", e)

# ========== 4. 建 BOM 行（幂等） ==========
have = set()
for ln in db_query(
        "SELECT parent_iteration_oid, child_part_oid, quantity, COALESCE(unit,'') "
        "FROM ck_bom_links"):
    p, c, q, u = ln.split("|")
    try:
        have.add((p, c, float(q), u))
    except ValueError:
        have.add((p, c, q, u))

ok_link, skip_link, fail_link = 0, 0, 0
link_errors = []
for (pnum, cnum, unit), qty in pairs.items():
    if pnum not in iter_oid or cnum not in iter_oid:
        fail_link += 1
        link_errors.append(f"{pnum}→{cnum}: 缺部件")
        continue
    pit, cpart = iter_oid[pnum], existing.get(cnum)
    if cpart is None:
        fail_link += 1
        link_errors.append(f"{pnum}→{cnum}: 子件无 oid")
        continue
    key = (pit, cpart, float(qty), unit or "")
    if key in have:
        skip_link += 1
        continue
    try:
        res = req("POST", "/bom-links", {
            "parentIterationOid": pit,
            "childPartOid": cpart,
            "quantity": qty,
            "unit": unit or "ea",
        }, token)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("message", e.reason)
        except Exception:
            msg = e.reason
        fail_link += 1
        link_errors.append(f"{pnum}→{cnum}: {msg}")
        continue
    if res.get("code") == 200:
        ok_link += 1
        have.add(key)
    else:
        fail_link += 1
        link_errors.append(f"{pnum}→{cnum}: {res.get('message')}")

print(f"BOM 行：新建 {ok_link}，跳过(已存在) {skip_link}，失败 {fail_link}")
for e in link_errors[:10]:
    print("  !", e)
print("完成。")
