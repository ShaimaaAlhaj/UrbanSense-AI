# -*- coding: utf-8 -*-
"""Checks a running model service against the contract:  python nlp/service/check_service.py [URL]

Uses the assistant's own validator, so "accepted" here means accepted there. The 43 example messages
are synthetic: agreement with them shows that labels and offsets are wired correctly. It is not an
accuracy score.
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "assistant", "backend"))
import nlp_gateway as N                                               # noqa: E402
N._LOG = os.path.join(tempfile.mkdtemp(), "check.jsonl")              # not the assistant's own log
sys.stdout.reconfigure(encoding="utf-8")

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8790/predict"
ask = N.local_service(url)
with open(os.path.join(HERE, "..", "NLP_Integration_Contract.json"), encoding="utf-8") as f:
    examples = json.load(f)["examples"]
ctx, bad, label, ents, want, ms = N._context({}), [], 0, 0, 0, []
try:
    ask("مرحبا", ctx)                                                 # the first call may load things
except OSError as e:
    sys.exit("No service answers at %s (%s)" % (url, e))
for e in examples:
    t, x = e["text"], e["expected"]
    t0 = time.perf_counter()
    try:
        raw = ask(t, ctx)
    except Exception as err:
        bad.append((t, "%s: %s" % (type(err).__name__, err)))
        continue
    ms.append((time.perf_counter() - t0) * 1000)
    got, why = N.validate(raw, t)
    if got is None:
        bad.append((t, why))
        continue
    if len(got["entities"]) != len(raw.get("entities") or []):
        bad.append((t, "an entity was dropped: wrong type or offsets"))
    same = got["label"] == x["primary"]["label"]
    label += same
    if not same:
        print("  label differs: %s | expected %s | got %s (%.2f)" % (t, x["primary"]["label"], got["label"], got["confidence"]))
    gold = {(q["type"], q["start"], q["end"]) for q in x.get("entities") or []}
    want += len(gold)
    ents += len(gold & {(q["type"], q["start"], q["end"]) for q in got["entities"]})
for t, why in bad:
    print("  REJECTED: %s | %s" % (t, why))
ms.sort()
print("accepted replies   %d of %d" % (len(examples) - len({t for t, _ in bad}), len(examples)))
print("same label         %d of %d  (synthetic examples, not an accuracy score)" % (label, len(examples)))
print("same entity spans  %d of %d" % (ents, want))
if ms:
    print("time per message   middle %.0f ms, slowest %.0f ms, limit %.0f ms" % (ms[len(ms) // 2], ms[-1], N.TIMEOUT_S * 1000))
slow = bool(ms) and ms[-1] > N.TIMEOUT_S * 1000
print("RESULT:", "connected correctly" if not bad and not slow else "fix the lines above")
sys.exit(bool(bad or slow))
