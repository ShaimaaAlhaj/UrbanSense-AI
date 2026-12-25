/* UrbanSense-AI - Phase 13: the conversation and the map survive a tab switch and a refresh.

   Where things are kept
     - The page itself stays loaded when the user moves to another tab of the site (React hides
       the frame instead of removing it), so nothing has to be restored in that case.
     - For a browser refresh, this browser tab's own sessionStorage holds the messages, the map
       view, the drawn area, the scenario on the map and the comparison list. sessionStorage is
       per tab and is erased when the tab closes; nothing is written to disk by the server.
     - The assistant's memory of the conversation is on the server under one random id. If it is
       gone (45 minutes without activity, or the server restarted) the page says so and offers
       to put the last area back. It never pretends to remember.

   One id, one browser tab: a duplicated tab copies sessionStorage, so on load the page asks the
   other open tabs whether the id is taken and, if it is, starts its own conversation. */
(function () {
  var KEY = 'urbansense.session.v1', MAX_LOG = 80, MAX_BYTES = 1500000;
  var st = {v: 1, id: null, at: 0, ttl: 2700, log: [], map: null, dash: null};
  var restoring = false, saveT = null, chan = null, me = Math.random().toString(36).slice(2);

  function read() {
    try {
      var d = JSON.parse(sessionStorage.getItem(KEY) || 'null');
      return (d && d.v === 1 && Array.isArray(d.log)) ? d : null;
    } catch (e) { return null; }
  }
  function write() {
    st.at = Date.now();
    try {
      if (window.UMAP && UMAP.viewState) st.map = UMAP.viewState() || st.map;
      if (window.UDASH && UDASH.state) st.dash = UDASH.state();
    } catch (e) {}
    if (st.log.length > MAX_LOG) st.log = st.log.slice(-MAX_LOG);
    for (var i = 0; i < 6; i++) {
      var t = JSON.stringify(st);
      if (t.length > MAX_BYTES && st.log.length > 4) { st.log = st.log.slice(Math.ceil(st.log.length / 3)); continue; }
      try { sessionStorage.setItem(KEY, t); return; } catch (e) { st.log = st.log.slice(Math.ceil(st.log.length / 2)); }
    }
  }
  function save() { if (restoring) return; clearTimeout(saveT); saveT = setTimeout(write, 250); }

  function newId() {
    var a = new Uint8Array(16);
    crypto.getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  function setId(id) { st.id = id; window.CHAT_SESSION = id; if (window.UMAP && UMAP.setSession) UMAP.setSession(id); save(); }
  function post(url, body) {
    return fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)}).then(function (r) { return r.json(); });
  }

  /* ---- what the page records ------------------------------------------------------- */
  function log(kind, value) { if (restoring) return; st.log.push({k: kind, v: value}); save(); }

  function slim(resp) {           // keep what the reply needs to be drawn again, nothing more
    var r = {};
    ['text', 'rows', 'rank_field', 'map', 'image_cell', 'images', 'images_more', 'image_cells',
     'overview', 'views', 'actions', 'pending_summary', 'scenario_view', 'intent'].forEach(function (k) {
      if (resp[k] !== undefined && resp[k] !== null) r[k] = resp[k]; });
    return r;
  }

  /* ---- notices --------------------------------------------------------------------- */
  function notice(text, btns) {
    var box = document.getElementById('chatbox'), d = document.createElement('div');
    d.className = 'msg note'; d.setAttribute('role', 'status'); d.textContent = text;
    (btns || []).forEach(function (b) {
      var x = document.createElement('button'); x.type = 'button'; x.className = 'mini-cta';
      x.textContent = b.label; x.onclick = function () { x.disabled = true; b.run(); }; d.appendChild(x);
    });
    box.appendChild(d); box.scrollTop = box.scrollHeight; return d;
  }

  function reattachArea() {       // the drawn area, confirmed again under the current id
    var s = st.map && st.map.selection;
    if (!s) return;
    post('/api/geo/selection', {session: st.id, confirm: true, kind: s.kind, ring: s.ring,
      lon: s.lon, lat: s.lat, radius_m: s.radius_m, label_ar: s.label_ar}).then(function (j) {
      notice(j && j.status === 'OK' ? 'رجّعت المنطقة اللي كنت محددها. فيك تكمّل تسأل عنها.'
                                    : 'ما قدرت أرجّع المنطقة. ارسمها من جديد على الخريطة.');
    }).catch(function () { notice('تعذّر الاتصال بالخادم.'); });
  }

  /* ---- restore after a refresh ------------------------------------------------------ */
  function drawLog() {
    restoring = true;
    try {
      st.log.forEach(function (m) {
        if (m.k === 'q') addMessage(m.v, 'user');
        else if (m.k === 'a') addMessage(buildReply(m.v), 'bot');
        else if (m.k === 's') UCHAT.say(m.v);
      });
    } catch (e) { console.error('restore failed', e); }
    restoring = false;
  }
  function boot() {
    var old = read();
    if (!old || !old.id) { setId(newId()); return; }
    st = old;
    claim(function (taken) {
      if (taken) {                // this is a duplicated tab: same history on screen, own memory
        var had = st.log.length; st = {v: 1, id: null, at: 0, ttl: st.ttl, log: [], map: st.map, dash: st.dash};
        if (st.map) { st.map.selection = null; st.map.scenario = null; }
        setId(newId()); restoreMap();
        if (had) notice('هاي نافذة جديدة، فبدأنا فيها محادثة مستقلة عن النافذة التانية.');
        return;
      }
      setId(st.id);
      drawLog(); restoreMap();
      if (!st.log.length && !(st.map && st.map.selection)) return;
      post('/api/session/status', {session: st.id}).then(function (j) {
        if (j && j.ttl_s) st.ttl = j.ttl_s;
        if (j && j.alive) return;
        setId(newId());
        var mins = Math.round(st.ttl / 60);
        notice('انتهت الجلسة السابقة (بعد ' + mins + ' دقيقة بدون نشاط، أو لأن الخدمة أُعيد تشغيلها). '
          + 'الرسائل لسه ظاهرة قدامك، بس المساعد ما عاد بيتذكر سياقها.',
          st.map && st.map.selection ? [{label: 'رجّع المنطقة المحددة', run: reattachArea}] : null);
      }).catch(function () {});
    });
  }
  function restoreMap() {
    if (!st.map || !window.UMAP || !UMAP.restoreView) return;
    restoring = true;
    UMAP.restoreView(st.map, function () { restoring = false; });
    setTimeout(function () { restoring = false; }, 4000);
  }

  /* ---- one id per tab ---------------------------------------------------------------- */
  function claim(cb) {
    if (!window.BroadcastChannel) { cb(false); return; }
    chan = new BroadcastChannel('urbansense-session');
    var taken = false;
    chan.onmessage = function (e) {
      var d = e.data || {};
      if (d.from === me) return;
      if (d.t === 'who' && d.id === st.id) chan.postMessage({t: 'mine', id: d.id, from: me});
      if (d.t === 'mine' && d.id === st.id) taken = true;
    };
    chan.postMessage({t: 'who', id: st.id, from: me});
    setTimeout(function () { cb(taken); }, 180);
  }

  /* ---- the two buttons ---------------------------------------------------------------- */
  function clearMessages() {
    var box = document.getElementById('chatbox');
    Array.prototype.slice.call(box.querySelectorAll('.msg')).slice(1).forEach(function (n) { n.remove(); });
    st.log = [];
  }
  function clearConversation() {  // messages and the assistant's memory; the map stays as it is
    clearMessages();
    if (window.UMAP && UMAP.dropPending) UMAP.dropPending();
    post('/api/session/reset', {session: st.id}).catch(function () {});
    save();
    notice('انمسحت المحادثة. الخريطة بقيت مثل ما هي.');
  }
  function newConversation() {    // everything: a new id, the whole city, no area, no scenario
    var old = st.id;
    clearMessages();
    if (window.UMAP && UMAP.resetAll) UMAP.resetAll();
    if (window.UDASH && UDASH.city) UDASH.city();
    post('/api/session/new', {session: old}).then(function (j) { setId((j && j.session) || newId()); })
      .catch(function () { setId(newId()); });
    save();
    notice('بدأنا محادثة جديدة.');
  }
  function arm(btn, run) {        // a second click confirms; no dialog
    var label = btn.textContent, t = null;
    btn.addEventListener('click', function () {
      if (btn.dataset.armed) { clearTimeout(t); delete btn.dataset.armed; btn.textContent = label; run(); return; }
      btn.dataset.armed = '1'; btn.textContent = 'تأكيد؟';
      t = setTimeout(function () { delete btn.dataset.armed; btn.textContent = label; }, 3500);
    });
  }

  window.USESSION = {log: log, slim: slim, save: save, id: function () { return st.id; },
    setId: setId, notice: notice, restoring: function () { return restoring; },
    dash: function () { return st.dash; },
    start: function () {
      var a = document.getElementById('btnClearChat'), b = document.getElementById('btnNewChat');
      if (a) arm(a, clearConversation);
      if (b) arm(b, newConversation);
      if (!chan && window.BroadcastChannel && !read()) {
        claim(function () {});
      }
      boot();
      window.addEventListener('pagehide', write);
    }};
})();
