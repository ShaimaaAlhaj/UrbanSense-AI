# -*- coding: utf-8 -*-
"""Says what is ready and what is missing on this computer:  python scripts/check_setup.py"""
import hashlib
import importlib.metadata as md
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")
problems = []


def say(ok, text, fix=None, needed=True):
    print("  %s  %s" % ("ok     " if ok else "MISSING" if needed else "absent ", text) + ("" if ok or not fix else "\n           " + fix))
    if not ok and needed:
        problems.append(text)


print("Python")
say(sys.version_info[:2] in ((3, 12), (3, 13)), "Python %s (needs 3.12 or 3.13, tested with 3.13)" % sys.version.split()[0],
    "delete the .venv folder, install Python 3.13 and run setup again")
for name, needed in (("requirements.txt", True), ("requirements-cnn.txt", False), ("requirements-dev.txt", False)):
    gone, other = [], []
    with open(os.path.join(REPO, name), encoding="utf-8") as f:
        for line in f:
            if "==" in line and not line.startswith("#"):
                p, v = line.strip().split("==")
                try:
                    if md.version(p).split("+")[0] != v:
                        other.append("%s %s (tested with %s)" % (p, md.version(p), v))
                except md.PackageNotFoundError:
                    gone.append(p)
    say(not gone, name + (": " + ", ".join(gone) if gone else ""), "pip install -r " + name, needed)
    if other:
        print("  note     other versions: " + ", ".join(other))

print("Data and models")
with open(os.path.join(REPO, "data", "DATA_MANIFEST.json"), encoding="utf-8") as f:
    rows = json.load(f)
large = os.environ.get("URBANSENSE_LARGE_DATA_DIR", os.path.join(REPO, "data", "large"))
bad, n = [], 0
for rel, r in rows.items():
    big = r.get("in_git") is False
    p = os.path.join(large, os.path.basename(rel)) if big else os.path.join(REPO, *rel.split("/"))
    if big and not os.path.exists(p):
        say(False, "%s (%.0f MB, optional)" % (os.path.basename(rel), r["bytes"] / 1e6), "see data/README.md for what works without it", False)
        continue
    h = hashlib.sha256()
    if os.path.exists(p):
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    if h.hexdigest() != r["sha256"]:
        bad.append(rel)
    else:
        n += 1
say(not bad, "%d files match their SHA-256" % n + (": wrong or missing: " + ", ".join(bad[:5]) if bad else ""),
    "clone again with .gitattributes in place (line endings must not be converted)")

print("Website")
say(os.path.isfile(os.path.join(REPO, "web_app", "frontend", "dist", "index.html")), "built website (web_app/frontend/dist)",
    "npm --prefix web_app/frontend ci   then   npm --prefix web_app/frontend run build")
print("\n" + ("Ready. Start it with start_platform.ps1 (Windows) or start_platform.sh (macOS, Linux)." if not problems
              else "%d thing(s) to fix, listed above." % len(problems)))
sys.exit(bool(problems))
