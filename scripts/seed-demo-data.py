"""生成 PLM 模拟数据：5 个产品系列 × 每系列 10 个料号（5 个类别 × 2）"""
import json
import urllib.request

BASE = "http://127.0.0.1:8082/api"


def req(method, path, body=None, token=None):
    r = urllib.request.Request(BASE + path, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(r, data=data, timeout=20) as resp:
        return json.loads(resp.read().decode())


# 1) 登录
token = req("POST", "/auth/login", {"username": "demo", "password": ""})["data"]["token"]
print("login ok")

# 2) 分类树 → 找 5 个类别完整 oid
tree = req("GET", "/classifications/tree", token=token)["data"]
want = {
    "RC": "贴片电阻",
    "CC": "贴片电容(MLCC)",
    "D": "肖特基二极管",
    "Q": "N沟道MOSFET",
    "IC": "DC-DC电源芯片",
}
cls = {}


def walk(nodes):
    for n in nodes:
        for k, name in want.items():
            if n["name"] == name and k not in cls:
                cls[k] = n["oid"]
        if n.get("children"):
            walk(n["children"])


walk(tree)
missing = [k for k in want if k not in cls]
assert not missing, f"missing classification: {missing}"
print("classifications:", {k: cls[k][:8] for k in cls})

# 3) 产品系列与型号
series = [
    # (code, name, modelCode, modelName, [料号后缀列表])
    ("THERMO", "智能温控器系列", "THERMO-T100", "T100 基础款",
     [("RC", "0603 10KΩ 1%"), ("RC", "0805 100Ω 5%"), ("CC", "0603 100nF X7R"), ("CC", "0805 10uF 16V"),
      ("D", "SS34 肖特基"), ("D", "1N5819 肖特基"), ("Q", "AO3400 N-MOS"), ("Q", "SI2302 N-MOS"),
      ("IC", "MP1584 降压"), ("IC", "TPS5430 降压")]),
    ("SOCKET", "智能插座系列", "SOCKET-S100", "S100 基础款",
     [("RC", "0603 22KΩ 1%"), ("RC", "0805 470Ω 5%"), ("CC", "0603 47nF X7R"), ("CC", "0805 22uF 25V"),
      ("D", "SS54 肖特基"), ("D", "B5819W 肖特基"), ("Q", "SI2301 P-MOS"), ("Q", "CJ3400 N-MOS"),
      ("IC", "OB2225 电源"), ("IC", "HLK-PM01 电源模块")]),
    ("ADAPTER", "电源适配器系列", "ADAPTER-A100", "A100 12V2A",
     [("RC", "1206 100KΩ 1%"), ("RC", "0805 2.2KΩ 1%"), ("CC", "1206 1uF 50V"), ("CC", "插件 100uF 25V"),
      ("D", "GBU406 整流桥"), ("D", "US1M 快恢复"), ("Q", "STP75NF75 N-MOS"), ("Q", "IRF840 N-MOS"),
      ("IC", "TOP256 电源"), ("IC", "PC817 光耦")]),
    ("LEDDRV", "LED 驱动电源系列", "LEDDRV-L100", "L100 40W",
     [("RC", "1206 1MΩ 5%"), ("RC", "2512 0.1Ω 采样"), ("CC", "1206 10nF 1KV"), ("CC", "插件 47uF 400V"),
      ("D", "ES1J 快恢复"), ("D", "SS110 肖特基"), ("Q", "CS7N65 N-MOS"), ("Q", "SW6302 N-MOS"),
      ("IC", "BP2833 驱动"), ("IC", "SM2082 驱动")]),
    ("CONTROL", "小家电控制板系列", "CONTROL-C100", "C100 主控板",
     [("RC", "0603 10KΩ 1%"), ("RC", "0603 1KΩ 1%"), ("CC", "0603 100nF X7R"), ("CC", "0805 1uF 25V"),
      ("D", "BAT54 肖特基"), ("D", "SS8050 三极管"), ("Q", "AO3401 P-MOS"), ("Q", "SI2312 N-MOS"),
      ("IC", "LDO-AMS1117"), ("IC", "MCU-GD32F103")]),
]

# 4) 已有 THERMO 产品线/型号（前面测试已建），其余新建
known_lines = {
    "THERMO": "3823a673-d4fb-4a10-8e4b-b3a5d5f44ad7",
}
known_models = {
    "THERMO": "4ead260b-8027-4c29-beaa-ad4ee19dd36b",
}

stats = {"lines": 0, "models": 0, "parts": 0}
for code, name, modelCode, modelName, parts in series:
    # 产品线
    if code in known_lines:
        line_oid = known_lines[code]
        print(f"[{code}] 产品线已存在，复用 {line_oid[:8]}")
    else:
        res = req("POST", "/product-lines", {"name": name, "code": code}, token)
        if res.get("code") != 200:
            print("FAIL line:", code, res.get("message")); continue
        line_oid = res["data"]["oid"]
        stats["lines"] += 1
        print(f"[{code}] 产品线创建 {line_oid[:8]}")

    # 型号
    if code in known_models:
        model_oid = known_models[code]
    else:
        res = req("POST", "/product-models", {"name": modelName, "code": modelCode, "parentOid": line_oid}, token)
        if res.get("code") != 200:
            print("FAIL model:", code, res.get("message")); continue
        model_oid = res["data"]["oid"]
        stats["models"] += 1
        print(f"[{code}] 型号 {modelName} {model_oid[:8]}")

    # 料号：5 类别 × 2 = 10
    for i, (cat, spec) in enumerate(parts, 1):
        part_code = f"JDR-{code}-{cat}-{i:02d}"
        res = req("POST", "/parts", {
            "name": f"{want[cat]} {spec}",
            "code": part_code,
            "clsOid": cls[cat],
            "containerOid": model_oid,
            "containerType": "MODEL",
        }, token)
        if res.get("code") != 200:
            print("FAIL part:", part_code, res.get("message"))
        else:
            stats["parts"] += 1
    print(f"[{code}] 完成 {len(parts)} 个料号")

print("\n=== 汇总 ===", json.dumps(stats, ensure_ascii=False))
