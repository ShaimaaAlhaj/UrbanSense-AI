# -*- coding: utf-8 -*-
"""Summarises what the assistant logged about the model:  python nlp/service/read_log.py [FILE]

"agree" and "disagree" compare the model's label with what the rules did. The rules are not the truth:
read the disagreements, they show where one of the two is wrong. The log holds no message text.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(encoding="utf-8")
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "assistant", "logs", "nlp_events.jsonl")
if not os.path.exists(path):
    sys.exit("No log yet. Start the platform with URBANSENSE_NLP_URL and URBANSENSE_NLP_MODE set, then send a message.")
with open(path, encoding="utf-8") as f:
    rows = [json.loads(x) for x in f if x.strip()]
kinds = collections.Counter(r["event"] for r in rows)
print("%d events:" % len(rows), ", ".join("%s %d" % k for k in kinds.most_common()))
for title, kind in (("model label / what the assistant did", "disagree"), ("model label / why it was not used", "not_used")):
    c = collections.Counter((r.get("label"), r.get("runtime") or r.get("reason")) for r in rows if r["event"] == kind)
    if c:
        print("\n%s (%s)" % (kind, title))
        for (a, b), n in c.most_common(25):
            print("%5d  %-32s %s" % (n, a, b))
