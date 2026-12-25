# -*- coding: utf-8 -*-
"""Phase 13 T12: the connection point for the dialect model, tested with MOCK models.

No trained model is used and none is implied: every "prediction" here is written by hand, to check
that good output helps, and that bad output can never put a number, a place or a refusal at risk.
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import nlp_gateway as N
N._LOG = os.path.join(tempfile.mkdtemp(), "nlp_events.jsonl")      # never the real log
import conversation as C

ok = bad = 0
_n = [0]


def check(name, cond, info=""):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond)
    print(("  PASS " if cond else "  FAIL ") + name + ("" if cond else "  -- " + str(info)[:260]))


def sid():
    _n[0] += 1
    return "nlp-test-%d" % _n[0]


def ent(text, piece, typ):
    a = text.index(piece)
    return {"type": typ, "text": piece, "start": a, "end": a + len(piece)}


def pred(label, conf=0.95, ents=(), **kw):
    return dict({"primary": {"label": label, "confidence": conf}, "entities": list(ents)}, **kw)


def use(p, mode):
    N.register((lambda t, c: p(t, c)) if callable(p) else (lambda t, c: p), "mock", "0", mode)


UNREADABLE = "زقطلي الفلفولة تبعت ماركا"           # nonsense for the rules, names one verified place
CELLQ = "طقطقلي على 71198 لو فيك"
N.register(None, None, None)
base = C.ask("شو حرارة لواء ماركا؟", sid())
unread = C.ask(UNREADABLE, sid())
print("== 0 without a model")
check("0.1 no model connected: status off", N.status()["mode"] == "off" and not N.status()["connected"])
check("0.2 answers carry no model trace", "nlp" not in base and base["intent"] == "GEO_PLACE_STATS")

print("== 1 output validation")
T = "شو حرارة لواء ماركا؟"
r, w = N.validate(pred("get_area_average_temperature", ents=[ent(T, "لواء ماركا", "LOCATION")]), T)
check("1.1 a valid prediction is accepted with its entity", r and r["entities"][0]["text"] == "لواء ماركا" and r["certain"])
check("1.2 not a dict -> malformed", N.validate("get_cell_hpi", T)[1] == "malformed")
check("1.3 no primary -> malformed", N.validate({"label": "x"}, T)[1] == "malformed")
check("1.4 unknown label -> unknown_label", N.validate(pred("get_wind_speed"), T)[1] == "unknown_label")
r, _ = N.validate(pred("run_vegetation_scenario", ents=[{"type": "PERCENTAGE_POINT_CHANGE", "text": "30", "start": 0, "end": 2}]), T)
check("1.5 an amount that is not written in the message is dropped", r["entities"] == [])
r, _ = N.validate(pred("get_cell_hpi", ents=[{"type": "CELL_ID", "start": 5, "end": 900}]), T)
check("1.6 offsets outside the message are dropped", r["entities"] == [])
r, _ = N.validate(pred("get_cell_hpi", ents=[{"type": "PLANET", "start": 0, "end": 2}]), T)
check("1.7 unknown entity type is dropped", r["entities"] == [])
r, _ = N.validate(pred("compare_locations", conf=float("nan")), T)
check("1.8 NaN confidence counts as zero", r["confidence"] == 0.0 and not r["certain"], r)
r, _ = N.validate({"primary": {"label": "get_cell_hpi", "confidence": .62,
                               "alternatives": [{"label": "get_cell_temperature", "confidence": .58}]}}, T)
check("1.9 two close labels are not certain", not r["certain"])
r, _ = N.validate(pred("get_area_average_temperature", geo={"operation": "fly", "metric": "co2", "level": "liwa"}), T)
check("1.10 unknown operation / metric dropped, known level kept", r["geo"] == {"operation": None, "metric": None, "level": "liwa"})

print("== 2 shadow mode never changes the answer")
use(pred("get_cell_hpi"), "shadow")
s = C.ask("شو حرارة لواء ماركا؟", sid())
check("2.1 wrong label in shadow: same text, intent and map", (s["text"], s["intent"], s["map"]) == (base["text"], base["intent"], base["map"]))
use(pred("get_area_average_temperature", ents=[]), "shadow")
s = C.ask(UNREADABLE, sid())
check("2.2 a message the rules cannot read stays as it was", s["intent"] == unread["intent"] and s["text"] == unread["text"])

print("== 3 assist mode")
use(pred("get_cell_hpi"), "assist")
s = C.ask("شو حرارة لواء ماركا؟", sid())
check("3.1 a clear rule answer is never replaced", s["text"] == base["text"])
use(lambda t, c: pred("get_cell_temperature", ents=[ent(t, "71198", "CELL_ID")]), "assist")
s = C.ask(CELLQ, sid())
check("3.2 an unread message about a written cell is answered from the data",
      "53.8" in (s["text"] or "").replace("\u2066", ""), (s["intent"], s["text"]))
N.register(None, None, None)
plain = C.ask(CELLQ, sid())
print("       (without the model: %s)" % plain["intent"])
STATE = {}


def after(p, text, got=("CLARIFICATION_REQUIRED", "CLARIFICATION_REQUIRED"), state=None, asked=None, mode="assist"):
    use(p, mode)
    log = [] if asked is None else asked

    def again(q):
        log.append(q)
        return C._ask(q, sid())
    return N.after(text, state or {}, {"intent": got[0], "status": got[1], "text": "?"}, again), log


t = "بدي اعرف كيف الدنيا عند لواء ماركا من ناحية السخونة"
o, l = after(pred("get_area_average_temperature", ents=[ent(t, "لواء ماركا", "LOCATION")]), t)
check("3.3 place question becomes a plain question", l and "لواء ماركا" in l[0] and o["intent"] == "GEO_PLACE_STATS", (l, o.get("intent")))
check("3.4 the reply says how it was read", "فهمت سؤالك هيك" in o["text"] and o["nlp"]["label"] == "get_area_average_temperature")
o, l = after(pred("get_area_average_temperature", geo={"operation": "rank_places", "metric": "hpi", "level": "qada"}), "مين فوق ومين تحت بالأقضية")
check("3.5 geo detail separates ranking from average", l and "الأقضية" in l[0] and o["intent"] == "GEO_TOP_PLACES", (l, o.get("intent")))
t = "ودي نحط شجر 3 نقاط مئوية بلواء سحاب ونشوف"
E = [ent(t, "شجر", "INTERVENTION_TYPE"), ent(t, "3 نقاط مئوية", "PERCENTAGE_POINT_CHANGE"), ent(t, "لواء سحاب", "LOCATION")]
o, l = after(pred("run_vegetation_scenario", ents=E), t)
check("3.6 a scenario runs with the written amount", o["intent"] == "GEO_AREA_SCENARIO" and (o.get("scenario_view") or {}).get("pp") == 3, (l, o.get("intent")))
o, l = after(pred("run_vegetation_scenario", ents=[E[0], E[2]]), t)
check("3.7 no amount from the model: the assistant asks, it does not choose", o["intent"] == "GEO_SCENARIO_NEEDS_AMOUNT", (l, o.get("intent")))
t = "ودي نحط شجر 4% بلواء سحاب ونشوف"
o, l = after(pred("run_vegetation_scenario", ents=[ent(t, "شجر", "INTERVENTION_TYPE"), ent(t, "4%", "PERCENTAGE"), ent(t, "لواء سحاب", "LOCATION")]), t)
check("3.8 a bare percent stays ambiguous", o["intent"] == "GEO_SCENARIO_UNIT_AMBIGUOUS", (l, o.get("intent")))
o, l = after(pred("compare_locations", ents=[ent("ماركا وبس", "ماركا", "LOCATION")]), "ماركا وبس")
check("3.9 one place is not enough for a comparison", not l and o["text"] == "?")

print("== 4 refusals and failures")
for lab in sorted(N.REFUSALS):
    o, l = after(pred(lab), "شي ما بعرفه")
    check("4.1 %s never produces a question" % lab, not l and o["text"] == "?")
for got in (("OUT_OF_SCOPE", "NOT_SUPPORTED"), ("GEO_METRIC_UNAVAILABLE", "NOT_SUPPORTED"),
            ("COMPLAINTS_UNAVAILABLE", "UNSUPPORTED"), ("UPLOADED_IMAGE_UNSUPPORTED", "NOT_SUPPORTED")):
    o, l = after(pred("get_area_average_temperature", ents=[ent("ماركا", "ماركا", "LOCATION")]), "ماركا", got=got)
    check("4.2 %s stays refused" % got[0], not l and o["text"] == "?")
o, l = after(pred("get_area_average_temperature", conf=.4, ents=[ent("ماركا", "ماركا", "LOCATION")]), "ماركا")
check("4.3 low confidence is not used", not l)
o, l = after(pred("get_wind_speed"), "ماركا")
check("4.4 unknown label is not used", not l and N.status()["counts"].get("unknown_label", 0) >= 1)


def boom(t, c):
    raise RuntimeError("model down")


o, l = after(boom, "ماركا")
check("4.5 a crashing model leaves the rule answer", o["text"] == "?" and N.status()["counts"].get("model_error", 0) >= 1)
use(boom, "assist")
s = C.ask("شو حرارة لواء ماركا؟", sid())
check("4.6 and the assistant still answers", s["text"] == base["text"])

print("== 5 a model in its own process, on this computer only")


class H(BaseHTTPRequestHandler):
    wait = 0

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        H.seen = b
        time.sleep(H.wait)
        try:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(pred("get_area_average_temperature")).encode("utf-8"))
        except OSError:
            pass

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
fn = N.local_service("http://127.0.0.1:%d/predict" % srv.server_port)
check("5.1 local service answers", N.validate(fn("ماركا", N._context({})), "ماركا")[0]["label"] == "get_area_average_temperature")
check("5.2 it receives the text and state kinds only", set(H.seen) == {"text", "context"} and
      set(H.seen["context"]) == {"last_intent", "waiting_for", "offer_open", "area_drawn", "scenario_runs"})
try:
    N.local_service("http://example.com/predict")
    check("5.3 a remote address is refused", False)
except ValueError:
    check("5.3 a remote address is refused", True)
H.wait = 2.6
N.register(fn, "slow", "0", "assist")
t0 = time.time()
s = C.ask("شو حرارة لواء ماركا؟", sid())
check("5.4 a slow model is dropped after %.0f s and the answer still arrives" % N.TIMEOUT_S, s["text"] == base["text"] and time.time() - t0 < 5)

print("== 6 log and versions")
log = open(N._LOG, encoding="utf-8").read()
check("6.1 the log holds events but no message text", log.count("\n") > 10 and "ماركا" not in log and "سحاب" not in log)
try:
    N.register(lambda t, c: {}, "x", "1", "shadow", "2.0.0")
    check("6.2 another major taxonomy version is refused", False)
except ValueError:
    check("6.2 another major taxonomy version is refused", True)
import conversation
import query_router
import config
labels = json.load(open(os.path.join(config.REPO_ROOT, "nlp", "taxonomy", "Revised_Intent_Taxonomy.json"), encoding="utf-8"))
names = {x.get("intent") or x.get("name") or x.get("id") for x in labels.get("intents", [])}
check("6.3 the 19 labels equal the dialect team's current taxonomy", names == set(N.LABELS), names ^ set(N.LABELS))
N.register(None, None, None)
print("PASS %d   FAIL %d" % (ok, bad))
sys.exit(bool(bad))
