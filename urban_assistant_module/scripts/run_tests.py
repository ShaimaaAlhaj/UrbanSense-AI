# -*- coding: utf-8 -*-
"""Runs the project's tests.

    python scripts/run_tests.py quick     language, geography, scenarios, model socket   about 4 minutes, server OFF
    python scripts/run_tests.py engine    the heat engine's own checks                   about 1 minute, server OFF
    python scripts/run_tests.py live      frozen question sets through the real server   about 9 minutes, starts its own server
    python scripts/run_tests.py nlp       only the model socket                          under 1 minute

Outputs go to var/test_results (ignored by Git). `live` compares each frozen question set with the
stored Phase 13 result case by case, so a changed answer is shown even when the total is the same.
Use --keep-model with `live` to test the assistant together with the model named in the environment.
"""
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACK, HEAT, EVAL = (os.path.join(REPO, *p) for p in (("assistant", "backend"), ("heat_engine", "backend"), ("tests", "evaluation")))
OUT = os.path.join(REPO, "var", "test_results")
os.makedirs(OUT, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
KEEP = "--keep-model" in sys.argv
if not KEEP:                                   # the reference results were made without a model
    for k in ("URBANSENSE_NLP_URL", "URBANSENSE_NLP_MODE"):
        ENV.pop(k, None)
URL = "http://localhost:8715"
failed = []

QUICK = (("test_geo_phase11b", "test_phase12d_scenario_metrics", "test_conversation_integration"),
         ("test_scenario_integration", "test_phase12c_conversational_gis", "test_phase12d_selection_fixes", "test_arabic_intent_coverage"),
         ("test_cnn_integration", "test_nlp_gateway", "test_phase13_followups"))
ENGINE = (("reproduce_check", "test_domain_bounds_review", "custom_scenario_check"),
          ("test_bugfix_review", "test_pavement_scenario", "test_session4_review"))


def last_line(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        x = [s.strip() for s in f if s.strip()]
    return x[-1][:110] if x else "(no output)"


def run(name, args, cwd, ok_codes=(0,), word="PASS"):
    t, path = time.time(), os.path.join(OUT, name + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        code = subprocess.run([sys.executable, "-X", "utf8"] + args, cwd=cwd, env=ENV, stdout=f, stderr=subprocess.STDOUT).returncode
    ok = code in ok_codes
    if not ok:
        failed.append(name)
    print("%s  %-36s %4.0f s  %s" % (word if ok else "FAIL", name, time.time() - t, last_line(path) if word == "PASS" else ""), flush=True)


def lanes(groups, cwd):
    ts = [threading.Thread(target=lambda g=g: [run(n, [n + ".py"], cwd) for n in g]) for g in groups]
    [t.start() for t in ts]
    [t.join() for t in ts]


def up():
    try:
        return urllib.request.urlopen(URL + "/platform/", timeout=3).status == 200
    except OSError:
        return False


def compare(name, new, old):
    """Case by case against the stored Phase 13 run of the same frozen questions."""
    def cases(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        r = {}
        for x in d if isinstance(d, list) else d["rows"]:
            key = "%s|%s|%s" % (x.get("id", x.get("where")), x.get("turn", x.get("n")), x["q"])
            if "score" in x:
                r[key] = all(v[0] for v in x["score"].values())
            else:
                r[key] = bool(x["ok"]) if "ok" in x else not x["missing"]
        return r
    a, b = cases(old), cases(new)
    worse, better = [k for k in a if a[k] and not b.get(k)], [k for k in a if not a[k] and b.get(k)]
    print("%s  %-36s messages passed %d of %d (Phase 13: %d)%s" % (
        "FAIL" if worse else "PASS", name + " vs Phase 13", sum(b.values()), len(b), sum(a.values()),
        "" if not better else ", newly passed %d" % len(better)), flush=True)
    for k in worse:
        print("        now fails: " + k)
    if worse:
        failed.append(name + " vs Phase 13")


def live():
    if up():
        sys.exit("A server is already running on port 8715. Stop it first: this test starts its own.")
    log = open(os.path.join(OUT, "server.txt"), "w", encoding="utf-8")
    env = dict(ENV, URBAN_ASSISTANT_PORT="8715", URBANSENSE_IMAGERY_PROVIDER="none")
    env.pop("URBANSENSE_IMAGERY_KEY", None)
    if not KEEP:                               # an empty value also beats a line in .env
        env.update(URBANSENSE_NLP_URL="", URBANSENSE_NLP_MODE="off")
    srv = subprocess.Popen([sys.executable, "-X", "utf8", "api.py"], cwd=os.path.join(REPO, "assistant"), env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(180):
            if up() or srv.poll() is not None:
                break
            time.sleep(.5)
        if not up():
            sys.exit("The server did not start. See " + log.name)
        res = lambda n: os.path.join(OUT, n + ".json")
        old = lambda *p: os.path.join(EVAL, *p)
        pause = lambda: time.sleep(62)         # the site allows 240 messages a minute for everyone together
        run("consistency", [old("validation", "v10_consistency.py")], OUT)
        run("security", [os.path.join(REPO, "tests", "live", "security_check.py")], OUT)
        pause()
        run("frozen_134", [old("run_frozen.py"), res("frozen_134")], OUT, word="ran ")
        compare("frozen_134", res("frozen_134"), old("frozen_phase13_result.json"))
        pause()
        run("independent_99", [os.path.join(BACK, "test_phase12_independent.py")], BACK, (0, 1))
        pause()
        for s, n in (("eval13b", "set_B"), ("eval13c", "set_C")):
            run(n, [old(s, "run_eval.py"), res(n), "2"], OUT, (0, 1), "ran ")      # 1 = a known critical case
            compare(n, res(n), old(s, "phase13_result.json"))
        run("set_D", [old("eval13d", "two_requests.py"), res("set_D")], OUT, word="ran ")
        compare("set_D", res("set_D"), old("eval13d", "phase13_result.json"))
        pause()
        run("set_A", [old("eval13", "run_eval.py"), res("set_A"), "2"], OUT, (0, 1), "ran ")
        compare("set_A", res("set_A"), old("eval13", "phase13_result.json"))
    finally:
        if os.name == "nt":                    # a virtual environment's python has a child process
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            srv.terminate()
        log.close()


what = [a for a in sys.argv[1:] if not a.startswith("-")]
if len(what) != 1 or what[0] not in ("quick", "engine", "live", "nlp"):
    sys.exit(__doc__)
if what[0] == "quick":
    if importlib.util.find_spec("torch") is None:
        print("PyTorch is not installed: test_cnn_integration and one check of test_scenario_integration will fail.")
    ENV["URBANSENSE_CNN_ENABLED"] = "1"
    lanes(QUICK, BACK)
elif what[0] == "engine":
    lanes(ENGINE, HEAT)
elif what[0] == "nlp":
    run("test_nlp_gateway", ["test_nlp_gateway.py"], BACK)
else:
    live()
print("\n" + ("All passed." if not failed else "Failed: " + ", ".join(failed)) + "  Details: var/test_results")
sys.exit(bool(failed))
