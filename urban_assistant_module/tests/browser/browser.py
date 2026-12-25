import os
# -*- coding: utf-8 -*-
"""Minimal headless-Chrome driver over the DevTools protocol (websockets is already installed).
Uses its own temporary profile, never the user's. Only talks to localhost."""
import base64, json, os, shutil, subprocess, tempfile, time, urllib.request
from websockets.sync.client import connect

CHROME = next((p for p in (os.environ.get("CHROME_PATH"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"),
                           shutil.which("chromium")) if p and os.path.exists(p)), "chrome")   # set CHROME_PATH if it is elsewhere
BASE = "http://localhost:8715"


SLOW = float(os.environ.get("P13_SLOW", "4"))      # this machine pages to disk when desktop apps are open


class Browser:
    def __init__(self, port=9333):
        self.port, self.n, self.log = port, 0, []
        self.dir = tempfile.mkdtemp(prefix="us_p13_")
        self.p = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=%d" % port,
                                   "--user-data-dir=" + self.dir, "--no-first-run", "--mute-audio",
                                   "--no-default-browser-check", "--hide-scrollbars", "about:blank"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % port, timeout=2))
                self.ws = connect([t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"],
                                  max_size=None, open_timeout=20)
                break
            except Exception:
                time.sleep(.5)
        for d in ("Page", "Runtime", "Log", "Network"):
            self.cmd(d + ".enable")

    def _event(self, m):
        k, p = m.get("method"), m.get("params", {})
        if k == "Runtime.exceptionThrown":
            d = p["exceptionDetails"]; self.log.append("EXC " + (d.get("exception", {}).get("description") or d.get("text", ""))[:300])
        elif k == "Runtime.consoleAPICalled" and p.get("type") == "error":
            self.log.append("ERR " + " ".join(str(a.get("value", a.get("description", ""))) for a in p["args"])[:300])
        elif k == "Log.entryAdded" and p["entry"]["level"] == "error":
            self.log.append("LOG %s %s" % (p["entry"]["text"][:200], p["entry"].get("url", "")[:160]))
        elif k == "Network.responseReceived" and p["response"]["status"] >= 400:
            self.log.append("HTTP %d %s" % (p["response"]["status"], p["response"]["url"][:160]))

    def cmd(self, method, timeout=60, **params):
        self.n += 1; i = self.n
        self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        end = time.time() + timeout
        while time.time() < end:
            m = json.loads(self.ws.recv(timeout=max(.1, end - time.time())))
            if m.get("id") == i:
                if "error" in m:
                    raise RuntimeError(method + ": " + json.dumps(m["error"]))
                return m.get("result", {})
            self._event(m)
        raise TimeoutError(method)

    def js(self, expr, timeout=60):
        r = self.cmd("Runtime.evaluate", timeout=timeout, expression=expr, returnByValue=True, awaitPromise=True, userGesture=True)
        if "exceptionDetails" in r:
            raise RuntimeError((r["exceptionDetails"].get("exception", {}).get("description") or "js error")[:500])
        return r["result"].get("value")

    def size(self, w, h, mobile=False):
        self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)

    def go(self, url):
        self.cmd("Page.navigate", url=url if url.startswith(("http", "about:")) else BASE + url); time.sleep(.6)

    def wait(self, expr, timeout=40, what=""):
        timeout *= SLOW          # correctness is checked here; speed is measured by perf.py
        end = time.time() + timeout
        while time.time() < end:
            try:
                v = self.js(expr)
                if v:
                    return v
            except Exception:
                pass
            time.sleep(.25)
        raise TimeoutError("waited %ss for %s" % (timeout, what or expr[:120]))

    def mouse(self, kind, x, y, **k):
        self.cmd("Input.dispatchMouseEvent", type=kind, x=x, y=y, **k)

    def click(self, x, y, count=1):
        self.mouse("mouseMoved", x, y)
        for c in range(1, count + 1):
            self.mouse("mousePressed", x, y, button="left", clickCount=c); self.mouse("mouseReleased", x, y, button="left", clickCount=c)

    def shot(self, path, full=False):
        k = {}
        if full:
            m = self.cmd("Page.getLayoutMetrics")["cssContentSize"]
            k = dict(captureBeyondViewport=True, clip=dict(x=0, y=0, width=m["width"], height=min(m["height"], 9000), scale=1))
        b = base64.b64decode(self.cmd("Page.captureScreenshot", format="png", **k)["data"])
        with open(path, "wb") as f:
            f.write(b)
        return path

    def close(self):
        try:
            self.cmd("Browser.close", timeout=5)
        except Exception:
            pass
        try:
            self.p.wait(8)
        except Exception:
            self.p.kill()
        shutil.rmtree(self.dir, ignore_errors=True)
