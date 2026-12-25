/* UrbanSense-AI - Phase 11C: the chat imagery viewer.

   Two sources, never mixed up:
     * contextual  - a licensed aerial basemap (Esri World Imagery by default), shown so a
                     person can SEE the place. Not analysed, never cited as evidence.
     * scientific  - the Sentinel-2 six-band patch. Every caption, CNN prediction and index
                     in this project comes from it, and the card says so.
   The resolution and acquisition date shown come from the provider's own metadata service;
   when it publishes none, the card says the date is unknown instead of inventing one.      */
(function () {
  var CFG = null, META = {}, N = 0, MAPS = {};

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; });
  }
  function cfg() {
    if (CFG) return Promise.resolve(CFG);
    return fetch('/api/imagery/config').then(function (r) { return r.json(); })
      .then(function (c) { CFG = c; return c; });
  }

  /* --------------------------------------------------------------- one card */
  function card(cell, opts) {
    opts = opts || {};
    var id = 'uimg' + (++N);
    var title = opts.title_ar || ('الخلية ' + cell);
    return '<div class="uimg" id="' + id + '" data-cell="' + cell + '" data-pending="1">'
      + '<div class="uimg-head"><b>' + esc(title) + '</b>'
      + '<span class="uimg-id">خلية ' + cell + '</span></div>'
      + '<div class="uimg-tabs">'
      + '<button class="on" data-t="ctx" onclick="UIMG.tab(\'' + id + '\',\'ctx\')">صورة تفصيلية</button>'
      + '<button data-t="sci" onclick="UIMG.tab(\'' + id + '\',\'sci\')">الصورة العلمية</button>'
      + '</div>'
      + '<div class="uimg-body"><div class="uimg-ctx"></div>'
      + '<div class="uimg-sci" style="display:none"></div></div>'
      + '<div class="uimg-foot"><span class="uimg-meta">…</span>'
      + '<span class="uimg-acts">'
      + '<button onclick="UIMG.big(\'' + id + '\')">تكبير</button>'
      + '<button onclick="UIMG.toMap(\'' + id + '\')">عالخريطة</button>'
      + '</span></div></div>';
  }

  /* strip of cards - replaces the page's own imageStrip for chat replies */
  function strip(list, more, titles) {
    var ids = (list || []).map(function (x) {
      return (typeof x === 'object') ? (x.cell_id != null ? x.cell_id : x.cell) : x; });
    var h = '<div class="uimg-strip">' + ids.map(function (c, i) {
      return card(c, {title_ar: (titles && titles[i]) || null}); }).join('') + '</div>';
    if (more) h += '<div class="uimg-more">و' + more + ' صورة إضافية متاحة.</div>';
    setTimeout(hydrateAll, 30);
    return h;
  }

  /* ------------------------------------------------------------- hydration */
  function hydrateAll() {
    var pend = document.querySelectorAll('.uimg[data-pending]');
    if (!pend.length) return;
    cfg().then(function () {
      for (var i = 0; i < pend.length; i++) hydrate(pend[i]);
    });
  }

  function hydrate(root) {
    root.removeAttribute('data-pending');
    var cell = root.getAttribute('data-cell');
    fetch('/api/imagery/cell/' + cell).then(function (r) { return r.json(); })
      .then(function (v) {
        if (v.status !== 'OK') { root.querySelector('.uimg-ctx').textContent = 'ما لقيت الخلية.'; return; }
        root.__view = v;
        var head = root.querySelector('.uimg-head b');
        if (head && v.place && !head.getAttribute('data-fixed')) {
          var nm = v.place.neighbourhood_ar || v.place.subdistrict_ar || v.place.district_ar;
          if (nm) head.textContent = nm;
        }
        drawCtx(root, v);
        drawSci(root, v);
        if (CFG.has_metadata) {
          var k = v.lon.toFixed(3) + ',' + v.lat.toFixed(3);
          (META[k] ? Promise.resolve(META[k])
            : fetch('/api/imagery/meta?lon=' + v.lon + '&lat=' + v.lat)
                .then(function (r) { return r.json(); })
                .then(function (m) { META[k] = m; return m; }))
            .then(function (m) { foot(root, m); });
        } else {
          foot(root, {status: 'NO_METADATA'});
        }
      });
  }

  function foot(root, m) {
    var el = root.querySelector('.uimg-meta');
    var bits = [CFG.attribution];
    if (m && m.status === 'OK') {
      if (m.resolution_m) bits.unshift('دقة ' + m.resolution_m + ' م/بكسل');
      if (m.acquired) bits.unshift('التقاط ' + m.acquired);
      if (m.source) bits.push('المصدر ' + m.source);
    } else {
      bits.unshift('تاريخ الالتقاط والدقة غير منشورين لهذا الموقع');
    }
    el.innerHTML = esc(bits.join(' · '));
  }

  function drawCtx(root, v) {
    var host = root.querySelector('.uimg-ctx');
    if (!CFG.available) {
      // Say WHY, in the user's language, and send them to the image that IS available.
      host.innerHTML = '<div class="uimg-off">' + esc(CFG.off_reason_ar
        || 'ما في مزوّد صور تفصيلية مضبوط حالياً.') + '</div>';
      tab(root.id, 'sci');                      // fall back to the scientific patch
      return;
    }
    if (CFG.unverified_licence) {
      var w = document.createElement('div');
      w.className = 'uimg-warn';
      w.textContent = 'مزوّد الصور مشغّل بدون مفتاح وترخيصه غير موثّق.';
      host.parentNode.insertBefore(w, host);
    }
    host.innerHTML = '<div class="uimg-map"></div>';
    var el = host.querySelector('.uimg-map');
    var m = L.map(el, {center: [v.lat, v.lon], zoom: 17, zoomControl: false,
                       attributionControl: false, dragging: false, scrollWheelZoom: false,
                       doubleClickZoom: false, keyboard: false});
    L.tileLayer(CFG.tiles, {maxZoom: CFG.max_zoom}).addTo(m);
    if (v.footprint) {
      L.polygon(v.footprint.map(function (p) { return [p[1], p[0]]; }),
        {color: '#FFD166', weight: 2, fill: false, dashArray: '4,3'}).addTo(m);
    }
    MAPS[root.id] = m;
    setTimeout(function () { m.invalidateSize(); }, 60);
  }

  function drawSci(root, v) {
    var host = root.querySelector('.uimg-sci');
    if (!v.scientific_available) {
      host.innerHTML = '<div class="uimg-off">ما في رقعة Sentinel-2 لهاي الخلية ضمن '
        + 'مجموعات المشروع.</div>';
      return;
    }
    // the provenance line names the SENTINEL-2 source only - never the contextual provider
    var prov = [v.scientific_source, v.scientific_period].filter(Boolean).join(' · ');
    host.innerHTML = '<img src="/api/image/' + v.cell_id + '" alt="رقعة Sentinel-2 للخلية '
      + v.cell_id + '">'
      + '<div class="uimg-scinote">' + esc(v.scientific_note_ar)
      + (prov ? '<br>' + esc(prov) : '') + '</div>';
  }

  /* ------------------------------------------------------------------ tabs */
  function tab(id, which) {
    var root = document.getElementById(id); if (!root) return;
    root.querySelector('.uimg-ctx').style.display = which === 'ctx' ? '' : 'none';
    root.querySelector('.uimg-sci').style.display = which === 'sci' ? '' : 'none';
    var bs = root.querySelectorAll('.uimg-tabs button');
    for (var i = 0; i < bs.length; i++) bs[i].classList.toggle('on', bs[i].dataset.t === which);
    if (which === 'ctx' && MAPS[id]) setTimeout(function () { MAPS[id].invalidateSize(); }, 40);
  }

  /* ------------------------------------------------- enlarged / fullscreen */
  function big(id) {
    var root = document.getElementById(id); if (!root || !root.__view) return;
    var v = root.__view;
    var nm = (v.place && (v.place.neighbourhood_ar || v.place.district_ar)) || '';
    var ov = document.createElement('div');
    ov.className = 'uimg-ov';
    ov.innerHTML = '<div class="uimg-ov-bar">'
      + '<b>' + esc(nm || ('الخلية ' + v.cell_id)) + '</b>'
      + '<span class="uimg-ov-sub">خلية ' + v.cell_id
      + (v.observed_lst_c != null ? ' · حرارة ' + v.observed_lst_c.toFixed(2) + '°م' : '')
      + (v.hpi_corrected != null ? ' · أولوية ' + v.hpi_corrected.toFixed(2) : '') + '</span>'
      + '<span class="uimg-ov-acts">'
      + '<button id="uimgCmp">عرض جنب بعض</button>'
      + '<button id="uimgFs">ملء الشاشة</button>'
      + '<button id="uimgX">إغلاق</button></span></div>'
      + '<div class="uimg-ov-body"><div class="uimg-ov-pane" id="uimgPaneA">'
      + '<div class="uimg-ov-tag">صورة تفصيلية — ' + esc(CFG.label_ar || '') + '</div>'
      + '<div class="uimg-ov-map"></div></div>'
      + '<div class="uimg-ov-pane" id="uimgPaneB" style="display:none">'
      + '<div class="uimg-ov-tag">الصورة العلمية — Sentinel-2 (10 م/بكسل بصرياً)</div>'
      + (v.scientific_available
          ? '<img src="/api/image/' + v.cell_id + '" alt="رقعة Sentinel-2">'
            + '<div class="uimg-scinote">'
            + esc([v.scientific_source, v.scientific_period].filter(Boolean).join(' · '))
            + '</div>'
          : '<div class="uimg-off">ما في رقعة علمية لهاي الخلية.</div>')
      + '</div></div>'
      + '<div class="uimg-ov-foot"><span id="uimgOvMeta">' + esc(
          root.querySelector('.uimg-meta').textContent) + '</span>'
      + '<span>التحليل والتوصيف بالمشروع من Sentinel-2 وحدها — الصورة التفصيلية للعرض فقط.</span>'
      + '</div>';
    document.body.appendChild(ov);
    var m = L.map(ov.querySelector('.uimg-ov-map'),
      {center: [v.lat, v.lon], zoom: 18, attributionControl: false});
    if (CFG.available) L.tileLayer(CFG.tiles, {maxZoom: CFG.max_zoom}).addTo(m);
    if (v.footprint) {
      L.polygon(v.footprint.map(function (p) { return [p[1], p[0]]; }),
        {color: '#FFD166', weight: 2.5, fill: false}).addTo(m)
        .bindTooltip('حدود الخلية ' + v.cell_id + ' (100 × 100 م)', {className: 'lmap-tip'});
    }
    setTimeout(function () { m.invalidateSize(); }, 80);
    ov.querySelector('#uimgX').onclick = function () { m.remove(); ov.remove(); };
    ov.querySelector('#uimgFs').onclick = function () {
      (ov.requestFullscreen ? ov.requestFullscreen() : null);
      setTimeout(function () { m.invalidateSize(); }, 300);
    };
    ov.querySelector('#uimgCmp').onclick = function () {
      var b = ov.querySelector('#uimgPaneB');
      var on = b.style.display === 'none';
      b.style.display = on ? '' : 'none';
      ov.querySelector('.uimg-ov-body').classList.toggle('two', on);
      this.textContent = on ? 'عرض مفرد' : 'عرض جنب بعض';
      setTimeout(function () { m.invalidateSize(); }, 120);
    };
    ov.addEventListener('click', function (e) { if (e.target === ov) { m.remove(); ov.remove(); } });
  }

  function toMap(id) {
    var root = document.getElementById(id); if (!root || !root.__view) return;
    var v = root.__view;
    if (window.UMAP && UMAP.fromChat) {
      UMAP.fromChat({action: 'focus', focus: v.cell_id, cells: [v.cell_id], layer: 'lst'});
      var p = document.getElementById('lmapPanel');
      if (p) p.scrollIntoView({behavior: 'smooth', block: 'start'});
    }
  }

  window.UIMG = {card: card, strip: strip, tab: tab, big: big, toMap: toMap,
                 hydrate: hydrateAll, config: cfg};
})();
