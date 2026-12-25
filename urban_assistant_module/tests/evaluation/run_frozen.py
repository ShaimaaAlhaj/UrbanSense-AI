# -*- coding: utf-8 -*-
"""Runs the FROZEN Phase 12B suite unchanged (same questions, expected sets and scoring rule,
imported from the frozen file), adding per-question timing and 3 parallel clients."""
import json, os, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assistant", "backend"))
import test_phase12b_independent as F
run = uuid.uuid4().hex[:6]
def ask(q, s):
    t = time.time()
    try: r = F.ask(q, s) or {}
    except Exception as e: r = {"intent": "ERROR:%s" % type(e).__name__}
    return r.get("intent"), round(time.time() - t, 2)
def single(a):
    i, (q, kind, exp) = a; got, dt = ask(q, "test-f%s_s%d" % (run, i))
    return dict(where="single", n=i+1, q=q, kind=kind, got=got, ok=got in exp, s=dt, exp=sorted(exp),
                silent=(got not in exp) and kind in ("clarify", "refuse") and got not in (F.CLARIFY | F.REFUSE))
def convo(a):
    ci, (name, turns) = a; out = []
    for ti, (q, exp) in enumerate(turns):
        got, dt = ask(q, "test-f%s_c%d" % (run, ci))
        out.append(dict(where="convo:%s t%d" % (name, ti+1), n=ti+1, q=q, kind="answer", got=got, ok=got in exp, s=dt, exp=sorted(exp), silent=False))
    return out
with ThreadPoolExecutor(3) as ex:
    R = list(ex.map(single, enumerate(F.CASES))); [R.extend(x) for x in ex.map(convo, enumerate(F.CONVOS))]
json.dump(R, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("TOTAL %d/%d  silent %d  | slowest: %s" % (sum(r["ok"] for r in R), len(R), sum(r["silent"] for r in R), sorted([(r["s"], r["q"][:40]) for r in R])[-6:]))
for r in R:
    if not r["ok"]: print(" ✗", r["where"], r["n"], "|", r["q"], "| got", r["got"], "| SILENT" if r["silent"] else "")
