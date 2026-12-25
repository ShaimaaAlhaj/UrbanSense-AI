/* UrbanSense-AI - Phase 11C: how a reply is rendered in the chat.
   Three jobs:
     1. imagery      - every cell the assistant shows becomes a real imagery card (UIMG),
                       contextual high-resolution first, the Sentinel-2 patch one tab away.
     2. area first   - a question about a whole place opens with a view of THAT PLACE, plus
                       named options; it never dumps six unexplained cells.
     3. readability  - the technical block the backend marks with <<<DETAILS>>> is folded
                       into a disclosure, so the answer itself stays short.                */
(function () {
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>]/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]; });
  }

  /* -------- <<<DETAILS:title>>> ... <<<END>>>  ->  a collapsible block ---------------- */
  function details(html) {
    return html.replace(/&lt;&lt;&lt;DETAILS:(.*?)&gt;&gt;&gt;<br>([\s\S]*?)&lt;&lt;&lt;END&gt;&gt;&gt;/g,
      function (_, title, body) {
        return '<details class="sci-details"><summary>' + title + '</summary><div>'
          + body.replace(/^(<br>)+/, '') + '</div></details>';
      });
  }

  /* -------- the "what do you want to see" menu for a whole area ---------------------- */
  function areaBlock(resp) {
    var ov = resp.overview;
    if (!ov || !ov.bbox) return '';
    var id = 'uarea' + Math.random().toString(36).slice(2, 8);
    var views = (resp.views || []).map(function (v) {
      return '<button class="view-btn" onclick="UCHAT.ask(' + JSON.stringify(v.query)
        .replace(/"/g, '&quot;') + ')">' + esc(v.label_ar) + '</button>'; }).join('');
    setTimeout(function () { drawArea(id, ov); }, 40);
    return '<div class="uarea" id="' + id + '" data-key="' + esc(ov.place_key) + '">'
      + '<div class="uarea-map"></div>'
      + '<div class="uarea-foot"><span class="uarea-attr">…</span></div></div>'
      + (views ? '<div class="view-row">' + views + '</div>' : '');
  }

  function drawArea(id, ov) {
    var host = document.getElementById(id);
    if (!host || !window.L) return;
    UIMG.config().then(function (cfg) {
      var el = host.querySelector('.uarea-map');
      var b = ov.bbox;
      var m = L.map(el, {attributionControl: false, scrollWheelZoom: false});
      if (cfg.available) L.tileLayer(cfg.tiles, {maxZoom: cfg.max_zoom}).addTo(m);
      else L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19}).addTo(m);
      m.fitBounds([[b.south, b.west], [b.north, b.east]], {padding: [12, 12]});
      UMAP.boundaries()
        .then(function (gj) {
          var f = (gj.features || []).filter(function (x) {
            return (x.properties || {}).place_key === ov.place_key; });
          if (f.length) {
            L.geoJSON({type: 'FeatureCollection', features: f},
              {style: {color: '#FFD166', weight: 3, fill: false}}).addTo(m);
          }
        });
      var attr = host.querySelector('.uarea-attr');
      attr.textContent = cfg.attribution || '';
      if (cfg.has_metadata) {
        fetch('/api/imagery/meta?lon=' + b.lon + '&lat=' + b.lat)
          .then(function (r) { return r.json(); }).then(function (md) {
            if (md.status === 'OK') {
              attr.textContent = ['التقاط ' + md.acquired, 'دقة ' + md.resolution_m + ' م/بكسل',
                                  cfg.attribution].join(' · ');
            }
          });
      }
      setTimeout(function () { m.invalidateSize(); }, 80);
    });
  }

  /* ---------------------------------------- Phase 12C: in-chat actions (TASK 2) */

  var ACT = {};   // id -> handler, filled as buttons are rendered

  function actionsHtml(resp) {
    var acts = resp.actions || [];
    if (!acts.length) return '';
    var h = '<div class="uc-acts">';
    if (resp.pending_summary) {
      h += '<div class="uc-pend">لسه بانتظار: ' + esc(resp.pending_summary) + '</div>';
    }
    acts.forEach(function (a, i) {
      var id = 'uca_' + (Date.now() % 1e7) + '_' + i;
      ACT[id] = a;
      var cls = (a.id === 'cancel') ? ' uc-x' : (i === 0 ? ' uc-primary' : '');
      h += '<button class="uc-act' + cls + '" data-uca="' + id + '">' + esc(a.label_ar) + '</button>';
    });
    return h + '</div>';
  }

  function runAction(id) {
    var a = ACT[id];
    if (!a || !window.UMAP) return;
    if (a.tool === 'cancel' || a.id === 'cancel') { UMAP.cancelSelection(); return; }
    if (a.tool) {
      // The map focuses on the place first, so drawing starts where the user is looking.
      UMAP.startSelection(a.tool, {point: window.__LAST_POINT__ || null});
      say(a.tool === 'poly'
        ? 'تمام، ارسم حدود المنطقة على الخريطة بالضغط على زواياها، وبعدين اضغط «اعتماد المنطقة».'
        : (a.tool === 'radius'
           ? 'اضغط على الخريطة لتحديد مركز الدائرة، وظبّط نصف القطر، وبعدين «اعتماد المنطقة».'
           : 'اضغط على الخريطة لاختيار الموقع.'));
      return;
    }
    if (a.value_pp != null) { ask(a.value_pp + ' نقاط مئوية'); return; }
    if (a.id === 'pp_custom') { say('اكتبلي القيمة اللي بدك ياها، مثلاً «4.5 نقاط مئوية».'); return; }
    if (a.compare) { ask('قارنلي بين ' + a.compare[0] + ' و' + a.compare[1] + ' نقاط مئوية'); return; }
    if (a.ask) { ask(a.ask); return; }
  }

  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-uca]');
    if (b) { e.preventDefault(); runAction(b.getAttribute('data-uca')); }
  });

  /** Put an assistant line in the thread without going through the backend. */
  function say(text) {
    // Phase 13: the same formatter as every other reply. Plain text showed the folded details,
    // the bold marks and their <<<END>>> tag as raw characters after a drawing was confirmed.
    if (typeof window.addMessage === 'function')
      window.addMessage(typeof window.buildReply === 'function' ? window.buildReply({text: text}) : esc(text), 'bot');
    if (window.USESSION) USESSION.log('s', text);
  }

  /** Render a full backend reply that arrived outside the normal ask() cycle -
      this is how a confirmed map selection answers the question already asked. */
  function inject(resp) {
    if (!resp) return;
    if (typeof window.buildReply === 'function' && typeof window.addMessage === 'function') {
      window.addMessage(window.buildReply(resp), 'bot');
      if (window.USESSION) USESSION.log('a', USESSION.slim(resp));
      if (resp.dash && window.UDASH) {      // the drawn area's own numbers, not the city's
        try { UDASH.show(resp.dash.scope, {compare: resp.dash.compare, scenario: resp.dash.scenario}); } catch (e) {}
      }
    } else {
      say(resp.text || '');
    }
  }

  /* -------- the whole reply ----------------------------------------------------------- */
  function build(resp, orig) {
    var html = details(orig.call(this, resp));
    html += actionsHtml(resp);
    // remember the last place the assistant resolved, so a drawing button can focus there
    try {
      var m = resp.map || {};
      var pt = m.point || ((m.lon != null) ? {lon: m.lon, lat: m.lat, label_ar: m.label_ar} : null);
      if (pt && pt.lon != null) {
        window.__LAST_POINT__ = {lon: pt.lon, lat: pt.lat, label_ar: pt.label_ar,
                                 approximate: true, zoom: 14};
      }
    } catch (e) {}
    // the page's own small <img> for a single cell is replaced by a real viewer
    if (resp.image_cell != null && window.UIMG) {
      html = html.replace(/<div style="margin-top:9px"><img src="\/api\/image\/\d+[\s\S]*?<\/div>/,
                          UIMG.strip([resp.image_cell]));
    }
    if (resp.overview) html += areaBlock(resp);
    if (resp.image_cells && resp.image_cells.length && window.UIMG
        && !/class="uimg-strip"/.test(html)) {
      html += UIMG.strip(resp.image_cells, 0);
    }
    setTimeout(function () { if (window.UIMG) UIMG.hydrate(); }, 50);
    return html;
  }

  function ask(q) {
    if (typeof window.submitQ === 'function') window.submitQ(q);
  }

  /* -------- suggested questions: geographic Arabic, folded after the first turn -------- */
  function presets() {
    var box = document.querySelector('.preset');
    if (!box) return;
    // Phase 12C TASK 9. Every one of these is answered by the current backend;
    // none of them asks the user to know a cell number.
    var QS = ['وين أحر منطقة بعمّان؟', 'قارنلي بين ماركا وصويلح',
              'شو تأثير زيادة التشجير؟', 'ورجيني صورة منطقتي',
              'وين الأولوية للتدخل؟', 'حدد منطقة على الخريطة'];
    box.innerHTML = '<div class="preset-head"><span>جرّب تسألني:</span>'
      + '<button class="preset-toggle" onclick="UCHAT.togglePresets()">إخفاء</button></div>'
      + '<div class="preset-list">'
      + QS.map(function (q) { return '<button>' + esc(q) + '</button>'; }).join('')
      + '</div>';
    box.querySelectorAll('.preset-list button').forEach(function (b) {
      b.onclick = function () { ask(b.textContent); };
    });
  }
  function togglePresets() {
    var box = document.querySelector('.preset');
    if (!box) return;
    box.classList.toggle('folded');
    var t = box.querySelector('.preset-toggle');
    if (t) t.textContent = box.classList.contains('folded') ? 'أسئلة مقترحة' : 'إخفاء';
  }
  function foldOnce() {
    var box = document.querySelector('.preset');
    if (box && !box.classList.contains('folded')) togglePresets();
  }

  window.UCHAT = {build: build, ask: ask, presets: presets,
                  togglePresets: togglePresets, foldOnce: foldOnce,
                  // Phase 12C
                  say: say, inject: inject, actionsHtml: actionsHtml};
})();
