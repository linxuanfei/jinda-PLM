"""津达料号正式导入：建分类树（津达连接器→品类→间距）+ 导入 100 条料号

字段映射：
- number      ← 规格列（津达内部料号，主键）
- name        ← 料号列（客户型号，对外打标签）
- description ← 描述列
- clsOid      ← 品类+间距分类
- IBA 平铺属性：pitch 间距 / pins 针数 / voltage 额定电压 / current 额定电流 /
                material 材质 / flameClass 阻燃等级 / color 颜色 / series 系列 / productId 产品ID
幂等：分类按 identifier 查重；料号按 number 查重（已存在则跳过）。
"""
import json
import urllib.request
import openpyxl

BASE = "http://127.0.0.1:8082/api"
XLSX = "/Users/lin/Desktop/dhs plm测试-100条料号/100条料号.xlsx"


def req(method, path, body=None, token=None):
    r = urllib.request.Request(BASE + path, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(r, data=data, timeout=20) as resp:
        return json.loads(resp.read().decode())


def rows_of(res):
    d = res.get("data") if isinstance(res, dict) else None
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        return d.get("records") or d.get("list") or []
    return []


token = req("POST", "/auth/login", {"username": "demo", "password": ""})["data"]["token"]
print("login ok")

# ========== 1. 分类树 ==========
CATS = [
    ("jinda-connector", "津达连接器", None),
    ("jinda-wafer", "针座", "jinda-connector"),
    ("jinda-housing", "胶壳", "jinda-connector"),
    ("jinda-terminal", "端子", "jinda-connector"),
    ("jinda-smd", "贴片", "jinda-connector"),
]

# 拿现有分类做 identifier -> oid 索引
tree = req("GET", "/classifications/tree", token=token)["data"]
idx = {}


def index_tree(nodes):
    for n in nodes:
        idx[n.get("identifier")] = n["oid"]
        if n.get("children"):
            index_tree(n["children"])


index_tree(tree)

created_cls = 0
for identifier, display, parent in CATS:
    if identifier in idx:
        continue
    res = req("POST", "/classifications", {
        "code": identifier,
        "name": display,
        "identifier": identifier,
        "displayName": display,
        "parentOid": idx.get(parent) if parent else None,
    }, token)
    if res.get("code") == 200:
        idx[identifier] = res["data"]["oid"]
        created_cls += 1
    else:
        print("FAIL cls:", identifier, res.get("message"))
print(f"分类树就绪（新建 {created_cls}）")

# ========== 2. 读取 100 条料号 ==========
wb = openpyxl.load_workbook(XLSX, data_only=True)
ws = wb["100条料号"]
items = []
for r in ws.iter_rows(min_row=2, values_only=True):
    if r[0] is None:
        continue
    items.append({
        "seq": r[0], "label": str(r[1] or "").strip(), "cat": str(r[2] or "").strip(),
        "series": str(r[3] or "").strip(), "spec": str(r[4] or "").strip(),
        "pitch": str(r[5] or "").strip(), "pins": str(r[6] or "").strip(),
        "voltage": str(r[7] or "").strip(), "current": str(r[8] or "").strip(),
        "material": str(r[9] or "").strip(), "flame": str(r[10] or "").strip(),
        "color": str(r[11] or "").strip(), "desc": str(r[12] or "").strip(),
        "productId": str(r[13] or "").strip(),
    })
print("读入料号:", len(items))

CAT_TO_PARENT = {"针座": "jinda-wafer", "胶壳": "jinda-housing", "端子": "jinda-terminal", "贴片": "jinda-smd"}

# 间距子分类（幂等创建）
pitch_cache = {}
for it in items:
    p = it["pitch"]
    if not p or p in ("None", ""):
        continue
    parent = CAT_TO_PARENT.get(it["cat"])
    if not parent:
        continue
    key = f"{parent}-{p}"
    if key in idx or key in pitch_cache:
        continue
    res = req("POST", "/classifications", {
        "code": key, "name": p, "identifier": key, "displayName": p, "parentOid": idx[parent],
    }, token)
    if res.get("code") == 200:
        idx[key] = res["data"]["oid"]
        pitch_cache[key] = res["data"]["oid"]
    else:
        print("FAIL pitch cls:", key, res.get("message"))

# ========== 3. 导入料号 ==========
ok, skip, fail = 0, 0, 0
errors = []
for it in items:
    spec = it["spec"]
    if not spec:
        fail += 1
        errors.append(f"{it['seq']}: 无内部料号(规格)空")
        continue
    cat_parent = CAT_TO_PARENT.get(it["cat"])
    pitch_key = f"{cat_parent}-{it['pitch']}" if (cat_parent and it["pitch"]) else None
    cls_oid = idx.get(pitch_key) if pitch_key else (idx.get(cat_parent) if cat_parent else None)

    body = {
        "number": spec,
        "name": it["label"] or spec,
        "description": it["desc"] or None,
        "clsOid": cls_oid,
    }
    # IBA 平铺属性
    attrs = {
        "pitch": it["pitch"] or None,
        "pins": it["pins"] or None,
        "voltage": it["voltage"] or None,
        "current": it["current"] or None,
        "material": it["material"] or None,
        "flameClass": it["flame"] or None,
        "color": it["color"] or None,
        "series": it["series"] or None,
        "productId": it["productId"] or None,
    }
    for k, v in attrs.items():
        if v:
            body[k] = v

    try:
        res = req("POST", "/parts", body, token)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("message", e.reason)
        except Exception:
            msg = e.reason
        # 料号已存在（唯一冲突）→ 跳过
        if "重复" in msg or "已存在" in msg or "唯一" in msg:
            skip += 1
            continue
        fail += 1
        errors.append(f"{spec}: {msg}")
        continue
    if res.get("code") == 200:
        ok += 1
    else:
        fail += 1
        errors.append(f"{spec}: {res.get('message')}")

print(f"导入完成：成功 {ok}，跳过(已存在) {skip}，失败 {fail}")
for e in errors[:10]:
    print("  !", e)
