# -*- coding: utf-8 -*-
"""Serves the dialect model to the assistant:  python nlp/service/serve.py [--port 8790] [--mock]

    POST /predict  {"text": "...", "context": {...}}  ->  the reply described in NLP_Integration_Contract.json
    GET  /health

Listens on this computer only. Message text is neither printed nor stored.
--mock   needs no model. It knows only the hand-written examples of the contract, and is for trying
         the connection. It says nothing about the quality of any model.
"""
import argparse
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))


def spans(tags):
    """[(start, end, BIO tag)] -> [{"type", "start", "end"}]. The assistant reads the words itself."""
    out, kind = [], None
    for a, b, tag in tags:
        head, _, t = tag.partition("-")
        if head == "I" and t == kind:
            out[-1]["end"] = b
        elif head in ("B", "I"):               # an I without its B starts a span, as in seqeval
            out.append({"type": t, "start": a, "end": b})
        kind = t if head in ("B", "I") else None
    return out


def reply(model, text, context):
    from model import LABELS
    p = model.intent_scores(text, context)
    order = sorted(range(len(p)), key=lambda i: -p[i])
    row = [{"label": LABELS[i], "confidence": round(float(p[i]), 4)} for i in order[:4]]
    return dict({"primary": dict(row[0], alternatives=row[1:]),
                 "entities": spans(model.word_tags(text, context))}, **(model.details(text, context) or {}))


class Mock:
    name, version = "mock-examples", "0"

    def load(self):
        with open(os.path.join(HERE, "..", "NLP_Integration_Contract.json"), encoding="utf-8") as f:
            self.known = {e["text"]: e["expected"] for e in json.load(f)["examples"]}
        t = "طقطقلي على 71198 لو فيك"           # a message the assistant's own rules cannot read
        self.known[t] = {"primary": {"label": "get_cell_temperature"},
                         "entities": [{"type": "CELL_ID", "start": 11, "end": 16}]}

    def answer(self, text):
        e = self.known.get(text)
        if e is None:
            return {"primary": {"label": "request_clarification", "confidence": 0.0}}
        return dict(e, primary=dict(e["primary"], confidence=0.99))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", type=int, default=8790)
    a.add_argument("--mock", action="store_true")
    a = a.parse_args()
    if a.mock:
        m = Mock()
    else:
        from model import DialectModel
        m = DialectModel()
    m.load()
    one = threading.Lock()                     # one prediction at a time keeps memory predictable

    class H(BaseHTTPRequestHandler):
        def out(self, code, obj):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self.out(200, {"model": m.name, "version": m.version}) if self.path == "/health" else self.out(404, {})

        def do_POST(self):
            if self.path != "/predict":
                return self.out(404, {})
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100000)))
                text, ctx = str(d["text"]), d.get("context") or {}
            except (ValueError, KeyError, TypeError):
                return self.out(400, {"error": "send {\"text\": ..., \"context\": ...}"})
            with one:
                self.out(200, m.answer(text) if a.mock else reply(m, text, ctx))

        def log_message(self, *x):
            pass

    print("%s (version %s) on http://127.0.0.1:%d/predict" % (m.name, m.version, a.port), flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
