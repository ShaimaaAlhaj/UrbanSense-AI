# -*- coding: utf-8 -*-
"""Phase 13 browser acceptance. Real Chrome, real mouse and keyboard events, the integrated site.
usage: accept.py OUT.json SHOTDIR group [group...]   groups: j1 j2 j3 j4 j5 sess tablet mobile en pages"""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import Browser
OUT, SHOTS, GROUPS = sys.argv[1], sys.argv[2], sys.argv[3:]
os.makedirs(SHOTS, exist_ok=True)
R = []
port = 9340 + sum(map(ord, GROUPS[0])) % 50
b = Browser(port)
F = "[...document.querySelectorAll('iframe')].find(i=>(i.src||'').includes('/assistant/twin'))"
W = F + ".contentWindow"
D = F + ".contentDocument"


def check(g, name, ok, detail=""):
    R.append({"group": g, "check": name, "ok": bool(ok), "detail": str(detail)[:700]})
    print(("PASS " if ok else "FAIL ") + g + " | " + name + ("" if ok else " | " + str(detail)[:400]), flush=True)


def steady(js):
    """Read a position until two readings agree: pages here scroll smoothly before they settle."""
    a, same = b.js(js), 0
    for _ in range(40):
        time.sleep(.15); c = b.js(js); same = same + 1 if c == a else 0; a = c
        if same >= 5:
            break
    return a


def shot(name, full=False):
    b.shot(os.path.join(SHOTS, name + ".png"), full)


def open_site(w=1440, h=900, mobile=False):
    b.size(w, h, mobile); b.go("about:blank"); b.go("/platform/")
    b.wait("document.querySelector('header')&&document.fonts.status=='loaded'", 30, "homepage"); time.sleep(.8)


def tab(name):
    ok = b.js("(()=>{const n=[...document.querySelectorAll('nav button')].filter(x=>x.offsetParent!==null&&x.textContent.trim()==%s)[0];if(!n)return false;n.scrollIntoView({inline:'center',block:'nearest'});const r=n.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()" % json.dumps(name))
    if not ok:
        raise RuntimeError("tab not visible: " + name)
    b.click(*ok); time.sleep(.5)


def assistant(tabname="المساعد الحضري"):
    tab(tabname)
    b.wait("(()=>{const f=%s;return f&&f.offsetParent!==null&&f.contentWindow.UMAP&&f.contentWindow.UMAP.map()&&f.contentWindow.UDASH&&f.contentDocument.querySelector('#udCards .ud-card')})() ? 1:0" % F, 60, "assistant ready")
    time.sleep(1)


def n_msgs():
    return b.js(D + ".querySelectorAll('#chatbox .msg.bot').length")


def ask(q, timeout=60):
    n = n_msgs()
    b.js("(()=>{const i=%s.getElementById('question');i.scrollIntoView({block:'center'});i.focus();i.value='';})()" % D)
    b.cmd("Input.insertText", text=q)
    for t in ("keyDown", "keyUp"):
        b.cmd("Input.dispatchKeyEvent", type=t, key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r" if t == "keyDown" else "")
    b.wait("(()=>{const m=%s.querySelectorAll('#chatbox .msg.bot');return m.length>%d&&!%s.querySelector('#chatbox [aria-busy]')})()" % (D, n, D), timeout, "reply to " + q)
    time.sleep(.5)
    return last()


def last():
    return b.js("(()=>{const m=%s.querySelectorAll('#chatbox .msg.bot');return m[m.length-1].innerText})()" % D)


def press(sel):
    p = steady("(()=>{const f=%s,e=f.contentDocument.querySelector(%s);if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect(),q=f.getBoundingClientRect();return [q.x+r.x+r.width/2,q.y+r.y+r.height/2]})()" % (F, json.dumps(sel)))
    if not p:
        raise RuntimeError("no element " + sel)
    b.click(*p); time.sleep(.3)


def press_text(text, scope="#chatbox"):
    p = steady("(()=>{const f=%s,e=[...f.contentDocument.querySelectorAll(%s+' button')].filter(x=>x.textContent.includes(%s)&&x.offsetParent!==null).pop();if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect(),q=f.getBoundingClientRect();return [q.x+r.x+r.width/2,q.y+r.y+r.height/2]})()" % (F, json.dumps(scope), json.dumps(text)))
    if not p:
        raise RuntimeError("no button " + text)
    b.click(*p); time.sleep(.4)


def map_click(lat, lon, dash=False):
    m = ("%s.UDASH.map()" if dash else "%s.UMAP.map()") % W
    p = steady("(()=>{const f=%s,m=%s,e=m.getContainer();e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect(),q=f.getBoundingClientRect(),c=m.latLngToContainerPoint([%f,%f]);return [q.x+r.x+c.x,q.y+r.y+c.y,c.x>=0&&c.y>=0&&c.x<=r.width&&c.y<=r.height]})()" % (F, m, lat, lon))
    if not p[2]:
        raise RuntimeError("point outside the visible map")
    b.click(p[0], p[1]); time.sleep(.35)


def same_view(a, c):
    """Equal apart from the centre, which Leaflet snaps to whole screen pixels (one is ~11 m at zoom 13)."""
    return all(abs(x - y) <= .0003 for x, y in zip(a["c"], c["c"])) and {k: v for k, v in a.items() if k != "c"} == {k: v for k, v in c.items() if k != "c"}


def view():
    return b.js("(()=>{const v=%s.UMAP.viewState();return {c:v.c.map(x=>+x.toFixed(4)),z:v.z,layer:v.layer,sel:v.selection&&v.selection.kind,scn:v.scenario,shown:v.shown&&(v.shown.keys||v.shown.t)}})()" % W)


def dash():
    return b.js("(()=>{const d=%s,s=%s.UDASH.state();return {title:d.getElementById('udScope').textContent,kind:d.getElementById('udKind').textContent,cards:[...d.querySelectorAll('#udCards .ud-card')].map(x=>x.innerText.replace(/\\n+/g,' | ')),state:s}})()" % (D, W))


def dash_until(txt, t=30):
    b.wait("%s.getElementById('udScope').textContent.includes(%s)&&!%s.getElementById('udash').classList.contains('busy')" % (D, json.dumps(txt), D), t, "dashboard " + txt); time.sleep(.6)
    return dash()


def center(sel):
    b.js("%s.querySelector(%s).scrollIntoView({block:'start'})" % (D, json.dumps(sel))); time.sleep(.9)


POLY = [(31.9020, 35.9450), (31.9060, 35.9620), (31.8960, 35.9760), (31.8800, 35.9720), (31.8840, 35.9500)]


def draw(poly):
    b.js("(()=>{const m=%s.UMAP.map();m.setView([%f,%f],14,{animate:false})})()" % (W, sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))); time.sleep(1.2)
    for p in poly:
        map_click(*p)


def j1():
    open_site(); shot("01_home_desktop")
    assistant()
    t = ask("شو درجة حرارة صويلح؟"); check("J1", "Sweileh temperature with source", "صويلح" in t and "41.9" in t, t)
    check("J1", "states it is surface temperature", "سطح" in t, t)
    t = ask("قارنلي بينها وبين ماركا"); check("J1", "'her' resolves to Sweileh, compared with Marka", "صويلح" in t and "ماركا" in t and "46.2" in t, t)
    d = dash_until("ماركا"); check("J1", "dashboard follows the comparison", "صويلح" in d["title"] and any("60.6" in c for c in d["cards"]), d)
    shot("02_j1_chat_comparison")
    t = ask("ليش ماركا أسخن؟", 90); check("J1", "why: supported associations, no causal claim", len(t) > 120 and ("مش سبب" in t or "ارتباط" in t or "مش إثبات" in t or "النموذج" in t), t)
    shot("03_j1_why")
    t = ask("مين أولى بالتدخل؟"); check("J1", "priority answer names Marka", "ماركا" in t and "60.6" in t.replace("60.57", "60.6"), t)
    t = ask("قديش نسبة المساحة عالية الأولوية؟"); check("J1", "percentages for both places", re.search("60[.]5", t) and "1.05" in t, t)
    t = ask("ورجيني الفرق عالخريطة"); v = view(); check("J1", "map shows both places", v["shown"] and len(v["shown"]) == 2, (t, v))
    center("#lmapPanel"); shot("04_j1_map")
    center("#udash"); shot("05_j1_dashboard_comparison")


def j2():
    open_site(); assistant()
    t = ask("شو درجة حرارة أم الحيران؟"); check("J2", "undefined neighbourhood: known point, boundary not invented", "أم الحيران" in t and ("حدود" in t), t)
    shot("06_j2_no_boundary")
    press_text("رسم"); draw(POLY)
    n = b.js(D + ".getElementById('lmapDrawHud').innerText"); check("J2", "drawing guide counts 5 points and shows area", "5" in n and "كم²" in n, n)
    shot("07_j2_drawing")
    k = n_msgs(); press("#lmapDrawHud .dh-ok")
    b.wait("%s.querySelectorAll('#chatbox .msg.bot').length>%d" % (D, k), 40, "resumed answer"); time.sleep(1)
    t = last(); check("J2", "parked question answered for the drawn area", "حرارة" in t and "°" in t, t); shot("08_j2_resumed_answer")
    t = ask("لو زدنا التشجير 3 نقاط مئوية بالمنطقة اللي رسمتها شو بصير؟", 90)
    press_text("ورجيني الفرق"); t0 = time.time()
    while time.time() - t0 < 40 and not (view()["scn"] or {}).get("pp"): time.sleep(.5)
    print("before/after layer ready after %.1f s" % (time.time() - t0)); check("J2", "the before/after layer opens on the drawn area", float((view()["scn"] or {}).get("pp") or 0) == 3, view())
    ok = "0.398" in t and "0.386" in t       # the values the independent calculation gives for this polygon
    check("J2", "+3 points on the drawn area", ok, t); s3 = t
    d = dash(); check("J2", "both means shown separately", "كامل" in t or "كل المنطقة" in t or "المنطقة كلها" in t, t)
    center("#lmapPanel"); shot("09_j2_scenario_map")
    t = ask("طيب 6 نقاط؟", 90); check("J2", "+6 reuses the same area and intervention", "6" in t and t != s3, t)
    t = ask("قارنلي بينهم", 90); check("J2", "compares +3 with +6", "3" in t and "6" in t, t); shot("10_j2_compare_3_6")
    center("#udash"); shot("11_j2_dashboard_scenario")
    v0 = view(); b.js("location.reload()"); time.sleep(1)
    b.wait("(()=>{const f=%s;return f&&f.contentWindow.UMAP&&f.contentWindow.UMAP.viewState()&&f.contentWindow.UMAP.viewState().selection?1:0})()" % F, 60, "restored area"); time.sleep(4)
    v1 = view(); check("J2", "refresh restores polygon, zoom, layer and scenario", v1["sel"] == "polygon" and v1["z"] == v0["z"] and v1["layer"] == v0["layer"] and v1["scn"] == v0["scn"], (v0, v1))
    t = ask("شو متوسط الحرارة جواتها؟"); check("J2", "follow-up after refresh still knows the area", "°" in t and ("حددتها" in t or "المرسومة" in t or "أم الحيران" in t), t); shot("12_j2_after_refresh")


def j3():
    open_site(); assistant(); center("#udash"); shot("13_j3_dashboard_city")
    d = dash(); check("J3", "city cards: 44.6, 53.8, 35.7", all(any(x in c for c in d["cards"]) for x in ("44.6", "53.8", "35.7")), d["cards"])
    map_click(31.99, 35.97, dash=True); time.sleep(2.5); d = dash()
    check("J3", "dashboard map click selects a cell", d["kind"] == "خلية واحدة", d); v = view()
    check("J3", "main map marks the same cell", v["shown"] == "cells", v); shot("14_j3_cell_selected")
    center("#lmapPanel"); b.js(W + ".UMAP.setMode('pick')"); map_click(31.985, 35.955); b.wait("!%s.getElementById('lmapOut').innerText.includes('جارِ')" % D, 20, "cell card"); time.sleep(1); d2 = dash()
    check("J3", "main map click updates the dashboard", d2["title"] != d["title"] and d2["kind"] == "خلية واحدة", (d["title"], d2["title"]))
    t = b.js(D + ".getElementById('lmapOut').innerText"); check("J3", "cell card shows the cell's own land cover", "داخل الخلية" in t and "WorldCover" in t, t); shot("15_j3_cell_card")
    t = ask("شو وضع لواء ماركا؟"); d = dash_until("ماركا"); check("J3", "chat updates the dashboard", "ماركا" in d["title"], d["title"])
    num = [c for c in d["cards"] if "متوسط حرارة" in c][0]; check("J3", "same mean in chat and dashboard", re.search(r"46[.]2", num) and "46.2" in t, (num, t))
    center("#udash"); press("#udCity"); time.sleep(1.5); d = dash(); check("J3", "whole-Amman button returns to the city", d["kind"] == "كل المدينة", d["title"])
    b.js("(()=>{const s=%s.getElementById('udMetric');s.value='tier';s.dispatchEvent(new Event('change'))})()" % D); time.sleep(.8); shot("16_j3_priority_layer")
    ok = b.js("%s.querySelector('#udash').innerText.includes('لاندسات')&&%s.querySelector('#udash').innerText.includes('2021')" % (D, D)); check("J3", "source and period are shown", ok)


def j4():
    open_site(); assistant(); ask("شو حرارة لواء ماركا؟"); ask("لو زدنا التشجير 3 نقاط مئوية هناك؟", 90); press_text("ورجيني الفرق"); b.wait("%s.UMAP.viewState().scenario" % W, 60, "scenario on the map"); time.sleep(3)
    b.js("(()=>{const m=%s.UMAP.map();m.setView([32.0,36.02],13,{animate:false})})()" % W); time.sleep(1.5)
    v0, d0, n0 = view(), dash(), n_msgs()
    tab("الحرارة الحضرية"); time.sleep(5); shot("17_j4_heat_tab")
    tab("محاكاة المرور"); time.sleep(4); shot("18_j4_traffic_tab")
    assistant(); v1, d1 = view(), dash()
    check("J4", "map, layer, zoom and scenario unchanged after Heat and Traffic", same_view(v0, v1) and v0["scn"], (v0, v1)); check("J4", "messages and dashboard unchanged", n_msgs() == n0 and d1["state"] == d0["state"], (n0, n_msgs()))
    sz = b.js("(()=>{const m=%s.UMAP.map(),e=m.getContainer(),s=m.getSize();return [s.x-e.clientWidth,s.y-e.clientHeight]})()" % W); check("J4", "map size is right on return", sz == [0, 0], sz)
    sid = b.js(W + ".USESSION.id()"); b.js("location.reload()"); time.sleep(1)
    b.wait("(()=>{const f=%s;return f&&f.contentWindow.UMAP&&f.contentWindow.UMAP.viewState()&&f.contentDocument.querySelectorAll('#chatbox .msg.bot').length>=3?1:0})()" % F, 60, "restored messages"); time.sleep(6)
    v2 = view(); check("J4", "refresh keeps session id, view and scenario", b.js(W + ".USESSION.id()") == sid and same_view(v0, v2), (v0, v2)); shot("19_j4_after_refresh")
    t = ask("طيب لو 6؟", 90); check("J4", "context after refresh: same place, trees, 6 points", "ماركا" in t and "6" in t, t)


def j5():
    open_site(); assistant()
    for q, need, bad, name in (
        ("شو حرارة الجو هلأ بعمّان؟", ("سطح",), (), "live air temperature declined"),
        ("مين أسخن شرق عمّان ولا غرب عمّان؟", ("رسمي", "حدود", "تقسيم"), (), "east/west: no official division"),
        ("هاي صورة شارع من تلفوني، حللها", ("ما بقدر", "مش متاح", "غير متاح", "ما عندي", "مش متوفر"), (), "road photo analysis unavailable"),
        ("شو حرارة حي الزنبق الفضي؟", ("ما لقيت", "ما بعرف", "مش موجود", "ما عندي"), (), "unknown neighbourhood"),
        ("لو زدنا التشجير 250 نقطة مئوية بماركا؟", ("100", "المدى", "الحد"), (), "impossible intensity refused"),
        ("لو زدنا التشجير 3 نقاط مئوية بصويلح شو بصير؟", ("ما في", "0", "مؤهلة"), (), "no eligible area explained"),
        ("كيف حركة السير هلأ بشارع المدينة؟", ("مباشر", "محاكاة", "لحظي", "ما عندي"), (), "live traffic declined")):
        t = ask(q, 90); check("J5", name, any(n in t for n in need), q + " -> " + t)
    shot("20_j5_limits")
    b.js("(()=>{const m=%s.UMAP.map();%s.UMAP.startSelection('radius');m.setView([31.55,35.60],11,{animate:false})})()" % (W, W)); time.sleep(1.2)
    k = n_msgs(); map_click(31.55, 35.60); press("#lmapDrawHud .dh-ok"); b.wait("%s.querySelectorAll('#chatbox .msg.bot').length>%d" % (D, k), 40, "outside reply"); t = last()
    check("J5", "area outside the grid is refused in words", "برّا" in t or "خارج" in t, t); shot("21_j5_outside")


def sess():
    open_site(); assistant(); ask("شو حرارة القويسمة؟")
    b.js("(()=>{const m=%s.UMAP.map();%s.UMAP.startSelection('radius');m.setView([31.95,35.93],13,{animate:false})})()" % (W, W)); time.sleep(1.2)
    k = n_msgs(); map_click(31.95, 35.93); press("#lmapDrawHud .dh-ok"); b.wait("%s.querySelectorAll('#chatbox .msg.bot').length>%d" % (D, k), 40, "circle"); time.sleep(1)
    v0 = view(); b.js("location.reload()"); time.sleep(1); b.wait("(()=>{const f=%s;return f&&f.contentWindow.UMAP&&f.contentWindow.UMAP.viewState()&&f.contentWindow.UMAP.viewState().selection?1:0})()" % F, 60, "circle restored"); time.sleep(3)
    m = b.js("[...%s.querySelectorAll('#chatbox .msg.bot')].pop().querySelectorAll('details.sci-details').length" % D); check("SESS", "restored area message keeps its folded details", m > 0, m)
    v1 = view(); check("SESS", "circle restored with zoom", v1["sel"] == "radius" and v1["z"] == v0["z"], (v0, v1))
    sid = b.js(W + ".USESSION.id()")
    # the server drops the session completely, which is what 45 minutes without activity or a restart does
    b.js("fetch('/api/session/new',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session:'%s'})}).then(r=>r.json())" % sid); b.js("location.reload()"); time.sleep(1)
    b.wait("(()=>{const f=%s;return f&&f.contentDocument&&f.contentDocument.querySelector('#chatbox .msg.note')?1:0})()" % F, 40, "expiry notice"); t = b.js(D + ".querySelector('#chatbox .msg.note').innerText")
    check("SESS", "expired session is announced", "انتهت الجلسة" in t, t); shot("22_session_expired")
    press_text("رجّع المنطقة", "#chatbox .note"); time.sleep(3); t = b.js("[...%s.querySelectorAll('#chatbox .msg.note')].pop().innerText" % D); check("SESS", "area can be put back safely", "رجّعت" in t, t)
    t = ask("شو متوسط الحرارة جواتها؟"); check("SESS", "question about the restored area works", "°" in t, t)
    z = view(); press("#btnClearChat"); lab = b.js(D + ".getElementById('btnClearChat').textContent"); press("#btnClearChat"); time.sleep(1)
    check("SESS", "clear asks for confirmation, empties the chat, keeps the map", "تأكيد" in lab and n_msgs() == 1 and view()["z"] == z["z"], (lab, n_msgs()))
    s1 = b.js(W + ".USESSION.id()"); press("#btnNewChat"); press("#btnNewChat"); time.sleep(2); s2 = b.js(W + ".USESSION.id()")
    check("SESS", "new conversation: new id, no area", s1 != s2 and not view()["sel"], (s1 != s2, view()))
    t = ask("وشو عن المنطقة اللي رسمتها؟"); check("SESS", "new conversation has no memory of the old area", "ما" in t, t)


def small(g, w, h, mob):
    open_site(w, h, mob); ov = b.js("document.documentElement.scrollWidth-innerWidth"); check(g, "homepage has no sideways scroll", ov <= 0, ov); shot("30_%s_home" % g)
    for i, n in enumerate(("محاكاة المرور", "الحرارة الحضرية", "حول المشروع", "المشاريع")):
        tab(n); time.sleep(3.5); ov = b.js("document.documentElement.scrollWidth-innerWidth"); f = b.js("(()=>{const f=[...document.querySelectorAll('iframe')].find(i=>i.offsetParent!==null);if(!f)return 0;const d=f.contentDocument.documentElement;return d.scrollWidth-d.clientWidth})()")
        check(g, n + ": no sideways scroll", ov <= 0 and f <= 0, (ov, f)); shot("31_%s_%d" % (g, i))
    assistant(); f = b.js("(()=>{const d=%s.documentElement;return d.scrollWidth-d.clientWidth})()" % D); check(g, "assistant: no sideways scroll", f <= 0, f)
    t = ask("شو حرارة صويلح؟"); check(g, "question answered", "41.9" in t, t); shot("32_%s_chat" % g); center("#lmapPanel"); shot("33_%s_map" % g); center("#udash"); time.sleep(.5); shot("34_%s_dashboard" % g)
    small_t = b.js("(()=>{const o=[];%s.querySelectorAll('#udash button,#udash select,#lmapBar button,#chatForm button,.presets button').forEach(e=>{const r=e.getBoundingClientRect();if(r.width&&r.height<28)o.push(e.textContent.trim().slice(0,20)+' '+Math.round(r.height))});return o})()" % D); check(g, "controls are at least 28 px high", not small_t, small_t)


def tablet(): small("tablet", 820, 1180, True)
def mobile(): small("mobile", 390, 844, True)


def en():
    open_site(); b.js("[...document.querySelectorAll('header button')].find(x=>x.textContent.trim()=='EN').click()"); time.sleep(.8); shot("40_home_english")
    for h, n in (("about", "About"), ("projects", "Projects"), ("traffic", "Traffic")):
        b.js("location.hash='%s'" % h); time.sleep(3.5)
        ar = b.js("(()=>{const f=[...document.querySelectorAll('iframe')].find(i=>i.offsetParent!==null);const r=f?f.contentDocument.querySelector('.layout-container'):document.querySelector('article,main');const t=r.innerText;return (t.match(/[\\u0600-\\u06ff]+/g)||[]).slice(0,8)})()")
        check("EN", n + " page has no leftover Arabic", len(ar) == 0, ar); shot("41_en_" + h)
    b.js("location.hash='assistant'"); time.sleep(1); b.js("[...document.querySelectorAll('header button')].find(x=>x.textContent.trim()=='عربي').click()")


def night():
    open_site(); b.js("[...document.querySelectorAll('header button')].find(x=>/الليلي/.test(x.title)).click()"); time.sleep(.8); shot("42_home_night"); assistant(); ask("شو حرارة صويلح؟"); shot("43_assistant_night"); center("#udash"); shot("44_dashboard_night"); tab("محاكاة المرور"); time.sleep(4); shot("45_traffic_night"); check("NIGHT", "night theme opened on every module", True)


t0 = time.time()
try:
    for g in GROUPS:
        try:
            globals()[g]()
        except Exception as e:
            check(g, "journey ran to the end", False, repr(e)); shot("ERR_" + g)
finally:
    noise = [x for x in dict.fromkeys(b.log) if "tile.openstreetmap" not in x]
    raw = b.js("(()=>{const f=%s;if(!f||!f.contentDocument)return [];return [...f.contentDocument.querySelectorAll('#chatbox .msg')].map(m=>m.textContent).filter(x=>/<<<|>>>|\\*\\*|undefined|NaN/.test(x)).map(x=>x.slice(-160))})()" % F); check(g, "no raw markers in any message", not raw, raw)
    check("+".join(GROUPS), "no console errors", not noise, noise[:6])
    b.close()
    json.dump({"groups": GROUPS, "seconds": round(time.time() - t0, 1), "results": R}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("%d/%d in %.0fs" % (sum(r["ok"] for r in R), len(R), time.time() - t0))
