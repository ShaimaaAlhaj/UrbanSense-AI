# -*- coding: utf-8 -*-
"""T15: the same place through chat, dashboard, ranking, cell card and scenario must show the same numbers."""
import io, json, re, sys, time, urllib.request
B, tag, R = "http://localhost:8715", "cons%d" % time.time(), []
def call(p, b=None):
    r = urllib.request.Request(B + p, None if b is None else json.dumps(b).encode(), {"Content-Type": "application/json"}); return json.loads(urllib.request.urlopen(r, timeout=60).read())
clean = lambda t: re.sub("[\u2066-\u2069*]", "", t or "")
def check(what, a, b, tol): R.append({"check": what, "a": a, "b": b, "ok": a is not None and b is not None and abs(a - b) <= tol}); print("PASS" if R[-1]["ok"] else "FAIL", what, a, b)
def first(rx, t): m = re.search(rx, t); return float(m.group(1)) if m else None
rank = {m: call("/api/analytics/ranking?level=liwa&metric=" + m) for m in ("lst", "hpi")}
def dig(o, *names):
    if isinstance(o, dict):
        for n in names:
            if isinstance(o.get(n), (int, float)): return o[n]
        for v in o.values():
            r = dig(v, *names)
            if r is not None: return r
    if isinstance(o, list):
        for v in o:
            r = dig(v, *names)
            if r is not None: return r
for i, p in enumerate(("لواء ماركا", "لواء القويسمة", "لواء سحاب", "لواء ناعور", "لواء الجامعة")):
    t = clean(call("/api/ask", {"q": "شو حرارة %s؟" % p, "session": tag + str(i)})["text"]); d = call("/api/analytics/summary", {"scope": {"kind": "place", "place_key": "liwa|" + p}})
    lst, hpi, share = first(r"حرارة سطح الأرض[^:]*: (\d+\.\d+)", t), first(r"الأولوية الحرارية: (\d+\.\d+)", t), first(r"المساحة عالية الأولوية: (\d+\.\d+)", t)
    if i == 0: json.dump(d, io.open("consistency_sample.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    check(p + ": temperature, chat and dashboard", lst, dig(d, "mean_lst_c", "mean_observed_lst_c"), .006); check(p + ": priority index, chat and dashboard", hpi, dig(d, "mean_hpi", "mean_hpi_corrected"), .006); check(p + ": priority share, chat and dashboard", share, dig(d, "high_priority_pct", "high_priority_area_pct"), .006)
    row = next((r for r in rank["lst"]["ranked"] if r.get("name_ar") == p), {}); check(p + ": temperature, chat and ranking", lst, dig(row, "value", "lst", "mean_lst_c", "mean_observed_lst_c"), .006)
s = clean(call("/api/ask", {"q": "لو زدنا التشجير 3 نقاط مئوية بلواء ماركا", "session": tag + "s"})["text"]); d = call("/api/analytics/scenario", {"scope": {"kind": "place", "place_key": "liwa|لواء ماركا"}, "type": "trees", "pp": 3})
nums = lambda rx: first(rx, s)
check("Marka trees +3: mean over modified cells, chat and dashboard", nums(r"انطبق عليها التدخل: (-\d+\.\d+)"), dig(d, "mean_simulated_change_over_treated_c", "mean_treated_c"), .0006)
check("Marka trees +3: mean over the whole area, chat and dashboard", nums(r"كامل المنطقة[^\n]*?(-\d+\.\d+)"), dig(d, "mean_simulated_change_over_area_c", "mean_area_c"), .0006)
for c in (71198, 94235, 58039):
    a = clean(call("/api/ask", {"q": "شو حرارة الخلية %d؟" % c, "session": tag + "c"})["text"]); k = call("/api/cell/identify?cell_id=%d" % c)
    check("cell %d: temperature, chat and map card" % c, first(r"%d هي (\d+\.?\d*)" % c, a), dig(k, "observed_lst_c", "lst_c", "lst"), .051)
json.dump(R, io.open("consistency.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(sum(r["ok"] for r in R), "/", len(R)); sys.exit(any(not r["ok"] for r in R))
