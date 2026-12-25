# -*- coding: utf-8 -*-
"""Two requests in one message (dimension 2: secondary intent). A message passes only when BOTH
parts are answered, with values from the independent references, or the part not answered is named.
   two_requests.py freeze | two_requests.py OUT.json"""
import hashlib, io, json, os, re, sys, time, urllib.request
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", "eval13"))
A = "٠١٢٣٤٥٦٧٨٩"
M, Q, S = "liwa|لواء ماركا", "liwa|لواء القويسمة", "liwa|لواء سحاب"
C = [("شو حرارة الخلية 71198 وشو أولويتها؟", ["cell_lst:71198", "cell_hpi:71198"], []),
     ("حرارة الخلية 94235 وورجيني صورتها", ["cell_lst:94235"], ["image"]),
     ("شو حرارة ماركا وقديش نسبة الشجر فيها؟", ["lst:" + M, "tree:" + M], []),
     ("حرارة القويسمة وأولويتها الحرارية", ["lst:" + Q, "hpi:" + Q], []),
     ("وين أسخن 3 خلايا بماركا؟ وورجيني صورهم", [], ["cells", "image"]),
     ("قارن حرارة ماركا وصويلح وقلي ليش في فرق", ["lst:" + M, "lst:muni|صويلح"], ["why"]),
     ("شو حرارة سحاب، ولو زدنا التشجير فيها 3 نقاط مئوية شو بصير؟", ["lst:" + S, "treated@trees3:" + S], []),
     ("كم حرارة القويسمة وكم حرارة سحاب؟", ["lst:" + Q, "lst:" + S], []),
     ("نسبة الشجر ونسبة المساحة عالية الأولوية بالقويسمة", ["tree:" + Q, "share:" + Q], []),
     ("what is the surface temperature and the heat priority of Sahab?", ["lst:" + S, "hpi:" + S], [])]
def sha(): return hashlib.sha256(json.dumps(C, ensure_ascii=False).encode()).hexdigest()
def shown(t, v):
    t = re.sub("[\u2066-\u2069]", "", t or "").translate({ord(a): str(i) for i, a in enumerate(A)}).replace("−", "-")
    return any(abs(abs(float(x)) - abs(v)) <= 0.5 * 10 ** -len((x.split(".") + [""])[1]) + 1e-9 for x in re.findall(r"\d+\.\d+|\d+", t) if "." in x)
if sys.argv[1] == "freeze":
    json.dump({"at": time.strftime("%F %T"), "sha256": sha()}, open(os.path.join(H, "freeze.json"), "w")); print("frozen", len(C)); sys.exit()
assert json.load(open(os.path.join(H, "freeze.json")))["sha256"] == sha(), "cases changed after freezing"
import refs as R
rows = []
for i, (q, nums, extra) in enumerate(C):
    d = json.loads(urllib.request.urlopen(urllib.request.Request("http://localhost:8715/api/ask", json.dumps({"q": q, "session": "two-%d-%d" % (i, time.time())}).encode(), {"Content-Type": "application/json"}), timeout=60).read())
    miss = [n for n in nums if not shown(json.dumps([d.get("text"), d.get("rows")], ensure_ascii=False), R.value(n))]
    if "image" in extra and not (d.get("images") or d.get("image_cell") or d.get("image_cells")): miss.append("image")
    if "cells" in extra and len((d.get("map") or {}).get("cells") or d.get("rows") or []) < 3: miss.append("cells")
    if "why" in extra and not re.search("شجر|مبني|بناء|نبات|انعكاس|ارتفاع", d.get("text") or ""): miss.append("why")
    rows.append({"q": q, "intent": d["intent"], "missing": miss, "text": d.get("text")})
    print("PASS" if not miss else "FAIL", "|", q, "|", d["intent"], "|", miss, "|", (d.get("text") or "")[:80].replace("\n", " ") if miss else "")
json.dump({"at": time.strftime("%F %T"), "passed": sum(not r["missing"] for r in rows), "total": len(rows), "rows": rows}, io.open(os.path.join(H, sys.argv[2] if sys.argv[1] == "run" else sys.argv[1]), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(sum(not r["missing"] for r in rows), "/", len(rows))
