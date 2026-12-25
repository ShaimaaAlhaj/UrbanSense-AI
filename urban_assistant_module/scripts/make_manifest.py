# -*- coding: utf-8 -*-
"""Rewrites data/DATA_MANIFEST.json: size and SHA-256 of every data and model file.
Run it only after a deliberate change of a data file."""
import hashlib
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDERS = ("data", "models", "traffic_model", "heat_engine/backend_inputs", "heat_engine/data", "heat_engine/dist")
SINGLE = ("heat_engine/backend/engine.py", "heat_engine/backend/app.py")
rows = {}
paths = [os.path.join(d, f) for x in FOLDERS for d, _, fs in os.walk(os.path.join(REPO, x)) for f in fs]
for p in sorted(paths + [os.path.join(REPO, x) for x in SINGLE]):
    rel = os.path.relpath(p, REPO).replace(os.sep, "/")
    if rel.endswith((".pyc", "README.md", "DATA_MANIFEST.json")):
        continue
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    rows[rel] = {"bytes": os.path.getsize(p), "sha256": h.hexdigest()}
    if rel.startswith("data/large/"):
        rows[rel]["in_git"] = False
with open(os.path.join(REPO, "data", "DATA_MANIFEST.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(rows, f, indent=1)
print(len(rows), "files")
