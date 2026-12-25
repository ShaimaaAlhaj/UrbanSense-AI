# -*- coding: utf-8 -*-
"""All browser journeys, one after the other (about 6 minutes). The platform must be running.
usage: run_all.py [group ...]      results and screenshots: var/browser
On a busy computer a click can be missed and a journey times out. Repeat that group by name."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "var", "browser")
os.makedirs(OUT, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
total = good = 0
for g in sys.argv[1:] or "j1 j2 j3 j4 j5 sess tablet mobile en night".split():
    p = os.path.join(OUT, g + ".json")
    if os.path.exists(p):
        os.remove(p)
    # one group per run: the checks at the end of a journey belong to one group
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "accept.py"), p, OUT, g], capture_output=True,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    if not os.path.exists(p):
        print("%-7s did not finish\n%s" % (g, r.stderr.decode("utf-8", "replace")[-800:]))
        total += 1
        continue
    with open(p, encoding="utf-8") as f:
        rows = json.load(f)["results"]
    total, good = total + len(rows), good + sum(x["ok"] for x in rows)
    print("%-7s %d of %d" % (g, sum(x["ok"] for x in rows), len(rows)), flush=True)
    for x in rows:
        if not x["ok"]:
            print("        FAIL %s | %s" % (x["check"], x["detail"][:300]))
print("%d of %d checks passed%s" % (good, total, "" if sys.argv[1:] else " (Phase 13: 88 of 88)"))
sys.exit(good != total)
