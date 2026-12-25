/* UrbanSense-AI - Phase 11B interactive map (Leaflet, served locally, no CDN).
   Honesty rules enforced in the UI itself:
     - a circle or a drawn shape is ALWAYS labelled as such, never as a neighbourhood;
     - every statistic comes from the server, so the map cannot disagree with the assistant;
     - a name with no verified boundary offers a labelled radius instead of a fake average.
   Feature flag: window.TWIN_MAP_ENABLED === false disables the whole block. */
(function () {
  if (window.TWIN_MAP_ENABLED === false) return;
  var MAP = null, OV = {}, LAYER = 'lst', OPACITY = 0.78, BOUND = {}, SAT = null,
      BASE = {}, LABELS = null, IMGCFG = null,
      MODE = 'pick', PICK = null, RING = [], RINGLINE = null, CIRC = null, MARK = null,
      SELLAYER = null, BASKET = [], CFG = null, META = null, PLACES = {};
  var AR = {lst: 'حرارة سطح الأرض', hpi: 'مؤشر الأولوية الحرارية', tier: 'تصنيف الأولوية'};
  // TASK 5: the legend always names the period the science covers, so a reading is never
  // mistaken for today's weather.
  var PERIOD = 'لاندسات — وسيط صيف 2021–2025، شبكة 100 م';

  function el(id) { return document.getElementById(id); }

  // Phase 13: what is on the map, kept so a refresh can put it back and the analytics
  // dashboard can follow it. SELGEO is the drawn area; SHOWN the outline or marks on view.
  var SELGEO = null, SHOWN = null, BOUNDS_P = null, FITTED = false, RESTORED = false;
  function changed() { try { if (window.USESSION) USESSION.save(); } catch (e) {} }
  function dash(scope, extra) {
    try { if (window.UDASH && !(window.USESSION && USESSION.restoring())) UDASH.show(scope, extra); }
    catch (e) { console.error(e); }
  }
  function boundaries() {
    if (!BOUNDS_P) {
      BOUNDS_P = fetch('/api/geo/boundaries?level=all').then(function (r) { return r.json(); });
      BOUNDS_P.catch(function () { BOUNDS_P = null; });
    }
    return BOUNDS_P;
  }

  // TASK 5: Leaflet's default marker points at images/marker-icon.png, which this app does
  // not serve - that is the broken icon. A DivIcon needs no file at all.
  function pin(label) {
    return L.divIcon({className: 'lmap-pin', iconSize: [22, 30], iconAnchor: [11, 29],
      popupAnchor: [0, -26],
      html: '<svg width="22" height="30" viewBox="0 0 22 30" xmlns="http://www.w3.org/2000/svg">'
        + '<path d="M11 0C5 0 0 4.8 0 10.8 0 19 11 30 11 30s11-11 11-19.2C22 4.8 17 0 11 0z"'
        + ' fill="#B3122D" stroke="#fff" stroke-width="1.6"/>'
        + '<circle cx="11" cy="10.6" r="4.1" fill="#fff"/></svg>'
        + (label ? '<span class="lmap-pin-l">' + label + '</span>' : '')});
  }
  function marker(latlng, label) { return L.marker(latlng, {icon: pin(label)}); }
  // The page declares its grid as `const DATA = [...]`, which lives in the global LEXICAL
  // scope and is therefore NOT a property of window. Read it by name, not off window.
  function grid() { try { return (typeof DATA !== 'undefined') ? DATA : null; } catch (e) { return null; } }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>]/g, function (c) {
    return {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]; }); }

  function out(html, acts) {
    var o = el('lmapOut');
    o.innerHTML = '<div class="card">' + html + (acts ? '<div class="acts">' + acts + '</div>' : '') + '</div>';
    o.classList.add('show');
  }

  /* ------------------------------------------- Phase 12B: scenario layers */
  var SCN = {on: false, left: 'baseline', right: 'simulated', split: 0.5,
             ov: {}, layers: null, type: null, pp: null, place: null, meta: null};

  function scnUrl(layer) {
    return '/api/scenario/overlay?type=' + encodeURIComponent(SCN.type) +
           '&pp=' + encodeURIComponent(SCN.pp) + '&layer=' + encodeURIComponent(layer) +
           (SCN.place ? '&place=' + encodeURIComponent(SCN.place) : '');
  }

  function scnOverlay(layer, bounds) {
    if (SCN.ov[layer]) return SCN.ov[layer];
    var o = L.imageOverlay(scnUrl(layer), bounds,
      {opacity: 0.88, interactive: false, pane: 'udata', className: 'lmap-scn lmap-scn-' + layer});
    SCN.ov[layer] = o;
    return o;
  }

  function applySplit() {
    /* Clip the RIGHT layer to the part of the map right of the divider. The
       left layer is drawn whole underneath, so the divider reveals it. */
    var R = SCN.ov[SCN.right];
    if (!R || !R._image) return;
    var w = MAP.getSize().x, x = Math.round(w * SCN.split);
    var rect = R._image.getBoundingClientRect();
    var host = el('lmap').getBoundingClientRect();
    var off = rect.left - host.left;
    var cut = Math.max(0, x - off);
    R._image.style.clipPath = 'inset(0 0 0 ' + cut + 'px)';
    var h = el('lmapScnHandle');
    if (h) h.style.left = x + 'px';
    var lb = el('lmapScnLabL'), rb = el('lmapScnLabR');
    if (lb) lb.textContent = SCN.meta && SCN.meta.title[SCN.left] || SCN.left;
    if (rb) rb.textContent = SCN.meta && SCN.meta.title[SCN.right] || SCN.right;
  }

  function clearScenario() {
    Object.keys(SCN.ov).forEach(function (k) {
      if (MAP && MAP.hasLayer(SCN.ov[k])) MAP.removeLayer(SCN.ov[k]);
    });
    SCN.ov = {}; SCN.on = false; SCN.layers = null; changed();
    var p = el('lmapScn'); if (p) p.classList.remove('show');
    var h = el('lmapScnHandle'); if (h) h.style.display = 'none';
    if (OV[LAYER] && MAP && !MAP.hasLayer(OV[LAYER])) OV[LAYER].addTo(MAP);
    return true;
  }

  function scenarioView(opts) {
    opts = opts || {};
    SCN.type = opts.type || 'trees';
    SCN.pp = (opts.pp != null ? opts.pp : 3);
    SCN.place = opts.place || null;
    var url = '/api/scenario/layers?type=' + encodeURIComponent(SCN.type) +
              '&pp=' + encodeURIComponent(SCN.pp) +
              (SCN.place ? '&place=' + encodeURIComponent(SCN.place) : '');
    var c0 = MAP.getCenter(), z0 = MAP.getZoom(), wait = 'عم جهّز طبقات التجربة…';
    el('lmapHint').textContent = wait;
    return fetch(url).then(function (r) { return r.json(); }).then(function (d) {
      if (!d || d.status !== 'OK' || !d.renderable) {
        el('lmapHint').textContent = (d && d.reason_ar) || 'ما بقدر أرسم طبقات السيناريو حالياً.';
        return d;
      }
      SCN.layers = d.layers;
      SCN.meta = {title: {}, legend: {}};
      d.layers.forEach(function (l) {
        SCN.meta.title[l.id] = l.title_ar; SCN.meta.legend[l.id] = l.legend;
      });
      // the heat overlay steps aside so two temperature rasters are not stacked
      Object.keys(OV).forEach(function (k) {
        if (OV[k] && MAP.hasLayer(OV[k])) MAP.removeLayer(OV[k]);
      });
      Object.keys(SCN.ov).forEach(function (k) {
        if (MAP.hasLayer(SCN.ov[k])) MAP.removeLayer(SCN.ov[k]);
      });
      SCN.ov = {};
      var b = d.bounds;
      scnOverlay(SCN.left, b).addTo(MAP);
      scnOverlay(SCN.right, b).addTo(MAP);
      SCN.on = true; changed();
      buildScnPanel(d);
      dash(SCN.place ? {kind: 'place', place_key: SCN.place} : {kind: 'city'},
           {scenario: {type: SCN.type, pp: Number(SCN.pp)}});
      setTimeout(applySplit, 260);
      if (el('lmapHint').textContent === wait) el('lmapHint').textContent = '';
      // the map goes to the place, unless the person moved it while the layers were loading
      var stayed = MAP.getZoom() === z0 && MAP.getCenter().distanceTo(c0) < 1;
      if (stayed && !opts.keep && SCN.place && SELLAYER && SELLAYER.getBounds && SELLAYER.getBounds().isValid()) {
        MAP.fitBounds(SELLAYER.getBounds(), {padding: [24, 24]});
      }
      return d;
    });
  }

  function legendHtml(lg) {
    if (!lg) return '';
    var h = '<div class="lmap-scn-leg"><b>' + (lg.title_ar || '') + '</b>';
    if (lg.kind === 'categorical') {
      h += '<div class="rows">' + (lg.items || []).map(function (it) {
        return '<span><i style="background:rgba(' + it.rgba.join(',') + ')"></i>' +
               it.label_ar + '</span>';
      }).join('') + '</div>';
    } else {
      var st = (lg.stops || []);
      h += '<div class="bar" style="direction:ltr">' + st.map(function (s) {
        return '<i style="background:rgb(' + s.rgb.join(',') + ')"></i>';
      }).join('') + '</div><div class="ticks" style="direction:ltr">' + st.map(function (s) {
        return '<span>' + s.at + (lg.unit || '') + '</span>';
      }).join('') + '</div>';
    }
    if (lg.note_ar) h += '<div class="note">' + lg.note_ar + '</div>';
    return h + '</div>';
  }

  function num(v, n) {
    if (v == null || v === '') return '—';
    var x = Number(v); if (!isFinite(x)) return '—';
    return x.toFixed(n == null ? 2 : n);
  }

  function buildScnPanel(d) {
    var p = el('lmapScn');
    if (!p) return;
    var s = d.summary || {};
    var opts = (d.layers || []).map(function (l) {
      return '<option value="' + l.id + '">' + l.title_ar + '</option>';
    }).join('');
    var cards =
      '<div class="lmap-scn-cards">' +
      card('الحرارة المرصودة', num(s.mean_observed_lst_c) + '°م', 'قياس لاندسات — للسياق') +
      card('الأساس المتوقَّع', num(s.mean_predicted_baseline_lst_c) + '°م', 'النموذج بدون تدخّل') +
      card('بعد المحاكاة', num(s.mean_simulated_lst_c) + '°م', 'النموذج مع التدخّل') +
      card('التغيّر المحاكى', num(s.mean_simulated_change_c) + '°م', 'محاكاة − أساس متوقَّع') +
      card('المؤهّلة', num(s.eligible_area_pct, 2) + '%',
           num(s.area_eligible_km2, 3) + ' كم² من ' + num(s.area_valid_km2, 3) + ' كم² مغطّاة بالنموذج') +
      card('ما تغيّرت', num(s.unchanged_area_pct, 2) + '%', '') +
      card('سخنت', num(s.warming_area_pct, 2) + '%', 'نتيجة حقيقية للنموذج') +
      card('محدودة القدرة', num(s.area_capacity_limited_km2, 3) + ' كم²',
           (s.n_cells_capacity_limited != null ? s.n_cells_capacity_limited + ' خلية' : '')) +
      card('إسناد منخفض', num(s.low_support_area_pct, 2) + '%',
           'تشخيص إسناد، مش دقّة') +
      '</div>';
    p.innerHTML =
      '<div class="lmap-scn-head"><b>' +
        (d.place_name_ar ? 'سيناريو داخل «' + d.place_name_ar + '»' : 'سيناريو على عمّان كلها') +
        '</b><span>' + d.pp + ' نقطة مئوية</span>' +
        '<button id="lmapScnX" class="lmap-scn-x">إغلاق</button></div>' +
      cards +
      '<div class="lmap-scn-ctl">' +
        '<label>يسار <select id="lmapScnL">' + opts + '</select></label>' +
        '<label>يمين <select id="lmapScnR">' + opts + '</select></label>' +
        '<label class="wide">الفاصل <input id="lmapScnS" type="range" min="0" max="100" value="' +
          Math.round(SCN.split * 100) + '"></label>' +
        '<button id="lmapScnCmp" class="lmap-scn-b">قارن سيناريوهين</button>' +
        '<button id="lmapScnRst" class="lmap-scn-b">تصفير</button>' +
      '</div>' +
      '<div id="lmapScnLeg">' + legendHtml(SCN.meta.legend[SCN.right]) + '</div>' +
      '<div class="lmap-scn-note">' + (d.change_rule_ar || '') + '<br>' +
        (d.not_imagery_ar || '') +
        (s.bbox_caveat_ar ? '<br>' + s.bbox_caveat_ar : '') + '</div>' +
      '<div id="lmapScnCmpOut"></div>';
    p.classList.add('show');
    var h = el('lmapScnHandle');
    if (h) h.style.display = 'block';
    el('lmapScnL').value = SCN.left; el('lmapScnR').value = SCN.right;
    el('lmapScnL').onchange = function () { swapLayer('left', this.value); };
    el('lmapScnR').onchange = function () { swapLayer('right', this.value); };
    el('lmapScnS').oninput = function () { SCN.split = this.value / 100; applySplit(); };
    el('lmapScnX').onclick = clearScenario;
    el('lmapScnRst').onclick = function () {
      SCN.left = 'baseline'; SCN.right = 'simulated'; SCN.split = 0.5;
      scenarioView({type: SCN.type, pp: SCN.pp, place: SCN.place});
    };
    el('lmapScnCmp').onclick = function () { compareTwo(d); };
  }

  function card(t, v, sub) {
    return '<div class="lmap-scn-card"><span class="t">' + t + '</span>' +
           '<span class="v">' + v + '</span>' +
           (sub ? '<span class="s">' + sub + '</span>' : '') + '</div>';
  }

  function swapLayer(side, id) {
    var old = SCN[side];
    if (old === id) return;
    if (SCN.ov[old] && MAP.hasLayer(SCN.ov[old])) MAP.removeLayer(SCN.ov[old]);
    SCN[side] = id;
    var b = SCN.ov[old] ? SCN.ov[old].getBounds() : MAP.getBounds();
    delete SCN.ov[old];
    scnOverlay(id, b).addTo(MAP);
    el('lmapScnLeg').innerHTML = legendHtml(SCN.meta.legend[SCN[side]]);
    setTimeout(applySplit, 220);
  }

  function compareTwo(d) {
    var pp2 = prompt('قارن مع كم نقطة مئوية؟', String(Number(SCN.pp) * 2));
    if (pp2 == null) return;
    var out = el('lmapScnCmpOut');
    out.innerHTML = '<div class="lmap-scn-wait">عم أحسب…</div>';
    fetch('/api/scenario/compare?type=' + encodeURIComponent(SCN.type) +
          '&pp=' + encodeURIComponent(SCN.pp) + '&pp2=' + encodeURIComponent(pp2) +
          (SCN.place ? '&place=' + encodeURIComponent(SCN.place) : ''))
      .then(function (r) { return r.json(); }).then(function (c) {
        var A = (c.a && c.a.result) || {}, B = (c.b && c.b.result) || {};
        var row = function (lab, ka, kb, n) {
          return '<tr><td>' + lab + '</td><td>' + num(A[ka], n) + '</td><td>' +
                 num(B[kb != null ? kb : ka], n) + '</td></tr>'; };
        out.innerHTML =
          '<table class="lmap-scn-tbl"><thead><tr><th></th><th>' + c.a.pp +
          ' ن.م.</th><th>' + c.b.pp + ' ن.م.</th></tr></thead><tbody>' +
          row('التغيّر المحاكى (°م)', 'mean_simulated_change_c', null, 3) +
          row('بعد المحاكاة (°م)', 'mean_simulated_lst_c') +
          row('المساحة المعالَجة (كم²)', 'area_modified_km2', null, 3) +
          row('المؤهّلة (%)', 'eligible_area_pct') +
          row('سخنت (%)', 'warming_area_pct') +
          row('محدودة القدرة (كم²)', 'area_capacity_limited_km2', null, 3) +
          row('المعدّلة من المساحة (%)', 'modified_area_pct') +
          '</tbody></table><div class="note">' + (c.rule_ar || '') + '<br>' +
          (c.unit_ar || '') + '</div>';
      });
  }

  /* ---------------------------------------------------------------- boot */
  function boot() {
    var host = el('lmap');
    MAP = L.map(host, {center: [31.95, 35.93], zoom: 11, zoomControl: true,
                       attributionControl: true});
    // The page is hidden, not unloaded, while another tab of the site is open; Leaflet has to
    // be told when its box gets a size again.
    if (window.ResizeObserver) {
      new ResizeObserver(function () {
        if (!host.clientWidth || !host.clientHeight) return;
        MAP.invalidateSize(false);
        if (!FITTED && !RESTORED && META) { FITTED = true; MAP.fitBounds(META.bounds); }
        if (SCN.on) applySplit();
      }).observe(host);
    }
    MAP.on('moveend', changed);
    L.control.scale({imperial: false}).addTo(MAP);
    // TASK 5: three panes, so place names are never buried under the heat raster:
    //   basemap (streets) < data (heat/HPI) < labels (street + place names) < shapes
    MAP.createPane('ubase').style.zIndex = 200;
    MAP.createPane('udata').style.zIndex = 350;
    MAP.createPane('ulabels').style.zIndex = 450;
    MAP.getPane('ulabels').style.pointerEvents = 'none';
    MAP.createPane('ushapes').style.zIndex = 500;
    fetch('/api/map/config').then(function (r) { return r.json(); }).then(function (c) {
      CFG = c;
      BASE.street = L.tileLayer(c.street_basemap.url, {pane: 'ubase',
        maxZoom: c.street_basemap.max_zoom,
        attribution: c.street_basemap.attribution}).addTo(MAP);
      // a provider that fails should leave a quiet background, not broken tile icons
      BASE.street.on('tileerror', function () {
        if (!BASE.streetFailed) {
          BASE.streetFailed = true;
          el('lmapHint').textContent = 'خدمة خريطة الشوارع ما استجابت — الطبقات الحرارية '
            + 'والحدود شغّالة.';
        }
      });
      // PHASE 12 TASK 1. The CARTO label tiles now answer every request with an
      // "API KEY REQUIRED" PICTURE - HTTP 200, image/png - which tiled that text across
      // the whole map. Removed. Place names come from our own verified gazetteer instead
      // (same ODbL source as the boundaries), drawn in the labels pane above the heat
      // raster, with zoom bands and collision skipping.
      LABELS = L.layerGroup([], {pane: 'ulabels'}).addTo(MAP);
      loadLabels();
      MAP.on('zoomend moveend', drawLabels);
      if (c.satellite_configured) {
        el('lmapBase').insertAdjacentHTML('beforeend',
          '<option value="sat">قمر صناعي (' + esc(c.satellite_provider) + ')</option>');
      }
      el('lmapAttr').textContent = [c.heat_attribution, c.boundaries_attribution].join(' · ');
    });
    fetch('/overlays/overlays.json').then(function (r) { return r.json(); }).then(function (m) {
      META = m;
      ['lst', 'hpi', 'tier'].forEach(function (k) {
        OV[k] = L.imageOverlay('/overlays/overlay_' + k + '.png', m.bounds,
          {opacity: OPACITY, interactive: false, className: 'lmap-ov', pane: 'udata'});
      });
      OV[LAYER].addTo(MAP);
      // Phase 12. fitBounds on a container that has not been laid out yet computes
      // against a zero-sized map and leaves the view at world zoom - the map then opens
      // on the whole planet instead of Amman, with no labels, and nothing says why.
      // Size is settled first, and the fit is repeated once the next frame has run.
      MAP.invalidateSize();
      if (!RESTORED && host.clientWidth) { FITTED = true; MAP.fitBounds(m.bounds); }
      setTimeout(function () {
        MAP.invalidateSize();
        if (!RESTORED && host.clientWidth && MAP.getZoom() < 9) MAP.fitBounds(m.bounds);
        drawLabels();
      }, 350);
      legend();
    });
    MAP.on('click', onClick);
    MAP.on('dblclick', function () {
      // During a guided selection the user confirms with the button, so that they can
      // still undo or edit; outside one, double click keeps its old meaning.
      if (SELMODE && SELMODE.tool === 'poly') { if (RING.length >= 3) drawHud(); return; }
      if (MODE === 'poly' && RING.length >= 3) closeRing();
    });
  }

  function legend() {
    var box = L.control({position: 'bottomleft'});
    box.onAdd = function () {
      var d = L.DomUtil.create('div', 'lmap-legend');
      d.id = 'lmapLegend';
      return d;
    };
    box.addTo(MAP);
    paintLegend();
  }
  // ----------------------------------------------------------------- place labels
  var LABEL_DATA = null, LABELS_ON = true;

  function loadLabels() {
    fetch('/api/geo/labels').then(function (r) { return r.json(); }).then(function (j) {
      LABEL_DATA = j.labels || [];
      drawLabels();
    }).catch(function () { LABEL_DATA = []; });
  }

  function drawLabels() {
    if (!LABELS || !LABEL_DATA) return;
    LABELS.clearLayers();
    if (!LABELS_ON) return;
    var z = MAP.getZoom(), b = MAP.getBounds(), placed = [];
    for (var i = 0; i < LABEL_DATA.length; i++) {
      var d = LABEL_DATA[i];
      if (z < d.min_zoom) continue;                       // too small a place for this zoom
      var ll = L.latLng(d.lat, d.lon);
      if (!b.contains(ll)) continue;
      var p = MAP.latLngToContainerPoint(ll);
      // collision: a label owns a box; a later, lower-ranked one that overlaps is skipped
      var w = 8 + d.name_ar.length * 7, h = 16;
      var box = [p.x - w / 2, p.y - h / 2, p.x + w / 2, p.y + h / 2];
      var clash = false;
      for (var k = 0; k < placed.length; k++) {
        var q = placed[k];
        if (box[0] < q[2] && box[2] > q[0] && box[1] < q[3] && box[3] > q[1]) {
          clash = true; break;
        }
      }
      if (clash) continue;
      placed.push(box);
      LABELS.addLayer(L.marker(ll, {pane: 'ulabels', interactive: false,
        icon: L.divIcon({className: 'lmap-lbl r' + d.rank, iconSize: null,
                         html: '<span>' + esc(d.name_ar) + '</span>'})}));
      if (placed.length > 90) break;                      // keep the map readable
    }
  }

  function paintLegend() {
    var d = el('lmapLegend'); if (!d || !META) return;
    var L2 = META.layers[LAYER] || {};
    if (LAYER === 'tier') {
      var names = ['حرجة', 'عالية', 'متوسطة', 'منخفضة', 'منخفضة جداً'];
      var cols = ['rgb(203,69,68)', 'rgb(234,121,70)', 'rgb(244,194,100)',
                  'rgb(110,204,173)', 'rgb(102,159,208)'];
      d.innerHTML = '<b>' + AR.tier + '</b>' + names.map(function (n, i) {
        return '<div><span style="display:inline-block;width:11px;height:11px;border-radius:3px;'
             + 'background:' + cols[i] + ';margin-inline-start:5px"></span>' + n + '</div>'; }).join('')
        + '<div class="period">' + PERIOD + '</div>';
      return;
    }
    var st = L2.stops || [], dm = L2.domain || [0, 1];
    var grad = st.map(function (s) { return 'rgb(' + s.join(',') + ')'; }).join(',');
    d.innerHTML = '<b>' + AR[LAYER] + '</b>'
      + '<div class="bar" style="background:linear-gradient(to right,' + grad + ')"></div>'
      + '<div style="display:flex;justify-content:space-between;direction:ltr"><span>' + dm[0]
      + (LAYER === 'lst' ? '°م' : '') + '</span><span>' + dm[1]
      + (LAYER === 'lst' ? '°م' : '') + '</span></div>'
      + '<div class="period">' + PERIOD + '</div>';
  }

  /* ------------------------------------------------------------- layers */
  function setOverlay(k) {
    if (!OV[k]) return;
    Object.keys(OV).forEach(function (n) { if (MAP.hasLayer(OV[n])) MAP.removeLayer(OV[n]); });
    LAYER = k; OV[k].setOpacity(OPACITY).addTo(MAP); paintLegend();
    el('lmapLayer').value = k; changed();
  }

  // TASK 5: a white casing under each boundary so it reads over heat colours AND imagery
  var BND_STYLE = {5: {color: '#0F5132', weight: 3, fill: false, dashArray: null},
                   6: {color: '#1D4E89', weight: 2, fill: false, dashArray: '6,4'},
                   8: {color: '#8A4B10', weight: 2.5, fill: false, dashArray: '2,4'}};
  var CASING = {color: '#fff', weight: 6, opacity: .85, fill: false};
  function toggleBoundary(lvl, btn) {
    if (BOUND[lvl]) { MAP.removeLayer(BOUND[lvl]); delete BOUND[lvl]; btn.classList.remove('on'); return; }
    btn.classList.add('on');
    fetch('/api/geo/boundaries?level=' + lvl).then(function (r) { return r.json(); })
      .then(function (gj) {
        var grp = L.layerGroup([], {pane: 'ushapes'}).addTo(MAP);
        grp.addLayer(L.geoJSON(gj, {style: CASING, pane: 'ushapes', interactive: false}));
        grp.addLayer(L.geoJSON(gj, {style: BND_STYLE[lvl] || BND_STYLE[5], pane: 'ushapes',
          onEachFeature: function (f, lay) {
            var p = f.properties || {};
            lay.bindTooltip((p.name_ar || p.name || '') , {sticky: true, className: 'lmap-tip'});
            lay.on('click', function (e) { L.DomEvent.stop(e); askPlace(p.place_key, p.name_ar || p.name); });
          }}));
        BOUND[lvl] = grp;
      });
  }

  /* ------------------------------------------------------- place queries */
  function askPlace(key, name) {
    if (!key) return;
    out('جارِ حساب إحصاء «' + esc(name) + '» من الخادم…');
    fetch('/api/geo/place?key=' + encodeURIComponent(key))
      .then(function (r) { return r.json(); })
      .then(function (g) {
        if (g.status !== 'OK') {
          out('<b>' + esc(name) + '</b>\n' + esc(g.reason || 'ما في إحصاء موثّق لهاي المنطقة.'));
          return;
        }
        SHOWN = {t: 'places', keys: [key]}; changed();
        dash({kind: 'place', place_key: key});
        var q = 'شو متوسط حرارة ' + String(name).replace(/[\'\\]/g, '') + '؟';
        out(esc(g.text_ar || ''),
          btn('اسأل المساعد عن «' + esc(name) + '»', "UMAP.toChat('" + q + "')")
          + btn('ضيفها للمقارنة', "UMAP.basket('place','" + key.replace(/[\'\\]/g, '')
                + "','" + String(name).replace(/[\'\\]/g, '') + "')", 1));
      })
      .catch(function () { out('تعذّر الاتصال بالخادم.'); });
  }

  function fmt(v, nd) { return (v === null || v === undefined) ? '—' : Number(v).toFixed(nd === undefined ? 2 : nd); }
  function btn(label, onclick, ghost) {
    return '<button class="' + (ghost ? 'ghost' : '') + '" onclick="' + onclick + '">' + label + '</button>';
  }

  /* -------------------------------------------------- click / selections */
  function clearShapes() {
    [RINGLINE, CIRC, MARK, SELLAYER].forEach(function (l) { if (l) MAP.removeLayer(l); });
    RINGLINE = CIRC = MARK = SELLAYER = null; RING = []; SELGEO = null; SHOWN = null; changed();
  }

  function onClick(e) {
    if (MODE === 'poly') {
      RING.push([e.latlng.lng, e.latlng.lat]);
      if (RINGLINE) MAP.removeLayer(RINGLINE);
      RINGLINE = L.polyline(RING.map(function (p) { return [p[1], p[0]]; }),
        {color: '#1E6B5C', weight: 2, dashArray: '4,4'}).addTo(MAP);
      el('lmapHint').textContent = 'عدد الرؤوس: ' + RING.length + ' — دوبل كليك للإغلاق';
      if (SELMODE && SELMODE.tool === 'poly') drawHud();   // Phase 12C: live area + buttons
      return;
    }
    if (MODE === 'radius' && SELMODE && SELMODE.tool === 'radius') {
      PICK = e.latlng;
      if (CIRC) MAP.removeLayer(CIRC);
      CIRC = L.circle(e.latlng, {radius: Number(el('lmapRad').value || 1000),
        color: '#1E6B5C', weight: 2, fillColor: '#8EDAA7', fillOpacity: .15}).addTo(MAP);
      radiusHud();
      return;
    }
    if (MODE === 'radius') {
      PICK = e.latlng;
      if (CIRC) MAP.removeLayer(CIRC);
      CIRC = L.circle(PICK, {radius: +el('lmapRad').value, color: '#1E6B5C', weight: 2,
                             fillColor: '#8EDAA7', fillOpacity: .18}).addTo(MAP);
      runRadius();
      return;
    }
    // pick: the nearest grid cell, answered by the server's own resolvers
    var best = null, bd = 1e18;
    var G = grid();
    if (G) {
      for (var i = 0; i < G.length; i++) {
        var dx = (G[i][1] - e.latlng.lng) * 94000, dy = (G[i][2] - e.latlng.lat) * 111000;
        var d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = G[i]; }
      }
    }
    if (!best || bd > 250 * 250) { out('ما في خلية قريبة من هون ضمن منطقة الدراسة.'); return; }
    if (MARK) MAP.removeLayer(MARK);
    MARK = marker(e.latlng).addTo(MAP);
    var cid = best[0];
    out('جارِ قراءة بيانات الموقع…');
    SHOWN = {t: 'cells', ids: [cid]}; changed();
    dash({kind: 'cell', cell_id: cid});
    identifyCell(cid);
  }

  // ------------------------------------------------- Phase 12 TASK 2: click to identify
  function pct(v) { return (v === null || v === undefined) ? null : (v * 100).toFixed(1) + '%'; }

  function identifyCell(cid) {
    fetch('/api/cell/identify?cell_id=' + cid).then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.status !== 'OK') { out(esc(d.reason_ar || 'ما لقيت بيانات لهاي النقطة.')); return; }
        var mb = d.membership || {}, L = [];

        // 1. WHERE, stated for what it is. A nearby point is never dressed up as membership.
        if (mb.kind === 'verified_boundary') {
          L.push('<b>' + esc(mb.name_ar) + '</b>');
          L.push('<span class="lmap-badge ok">داخل حدود موثّقة</span>');
          if (mb.split_by_boundary)
            L.push('الخلية مقسومة على الحدّ — محسوبة بوزن ' +
                   (mb.overlap_fraction * 100).toFixed(0) + '%.');
        } else if (mb.kind === 'near_named_place') {
          L.push('<b>قرب ' + esc(mb.name_ar) + '</b>');
          L.push('<span class="lmap-badge warn">إشارة جغرافية تقريبية — على بُعد '
                 + mb.distance_m + ' م، مش انتماء إداري موثّق</span>');
        } else {
          L.push('<b>نقطة داخل شبكة الدراسة</b>');
          L.push('<span class="lmap-badge warn">ما في مرجع جغرافي موثّق قريب</span>');
        }
        var ad = d.administrative || {};
        if (ad.district_ar) L.push('الوحدة الإدارية: ' + esc(ad.district_ar)
          + (ad.subdistrict_ar ? ' · ' + esc(ad.subdistrict_ar) : ''));

        // 2. the numbers, each with what it is
        var h = d.heat || {};
        if (h.observed_lst_c !== null && h.observed_lst_c !== undefined)
          L.push('حرارة سطح الأرض: <b>' + h.observed_lst_c.toFixed(1) + '°م</b>  ('
                 + esc(h.source) + '، ' + esc(h.period) + ')');
        var pr = d.priority || {};
        if (pr.hpi_corrected !== null && pr.hpi_corrected !== undefined)
          L.push('مؤشر الأولوية: <b>' + pr.hpi_corrected.toFixed(1) + '</b> — '
                 + esc(tierAr(pr.hpi_tier)));
        else L.push('مؤشر الأولوية: غير محسوب — ' + esc(pr.note_ar || ''));

        // the 100 m cell itself first; the wider window is named as surroundings (Phase 13)
        var lc = d.land_cover, own = d.own_cell, around = '';
        if (own) {
          var o = [];
          if (own.tree_fraction !== null) o.push('أشجار ' + pct(own.tree_fraction));
          if (own.built_fraction !== null) o.push('مبني ' + pct(own.built_fraction));
          if (own.bare_fraction !== null) o.push('أرض جرداء ' + pct(own.bare_fraction));
          if (o.length) L.push('الغطاء داخل الخلية: ' + o.join(' · ')
            + ' <span class="tiny">(' + esc(own.source) + '، ' + esc(own.period) + ')</span>');
        }
        if (lc) {
          var bits = [];
          if (lc.vegetation_fraction !== null) bits.push('غطاء نباتي ' + pct(lc.vegetation_fraction));
          if (lc.tree_fraction !== null) bits.push('أشجار ' + pct(lc.tree_fraction));
          if (lc.built_fraction !== null) bits.push('مبني ' + pct(lc.built_fraction));
          if (bits.length) around = '<br>محيط الخلية (نافذة ' + d.land_cover_window_m + ' م، Dynamic World'
            + (lc.period ? '، ' + esc(lc.period) : '') + '): ' + bits.join(' · ');
        }
        var im = d.imagery || {};
        L.push(im.available ? 'صورة سنتينل-2 متوفرة لهاي الخلية.'
                            : 'صورة سنتينل-2 غير متوفرة لهاي الخلية.');

        // 3. technical detail, folded away - the cell id is not the headline any more
        L.push('<details class="lmap-tech"><summary>تفاصيل تقنية</summary>'
          + 'رقم الخلية: ' + cid + '<br>' + esc(d.grid_note_ar || '')
          + (mb.overlap_fraction != null ? '<br>وزن التقاطع: ' + mb.overlap_fraction.toFixed(3) : '')
          + around
          + '</details>');

        var iv = (d.interventions || {}).supported || [];
        var acts = btn('اسأل المساعد عن هاي النقطة',
                       "UMAP.toChat('اعطيني نظرة عامة عن الخلية " + cid + "')")
          + (im.available ? btn('ورجيني صورتها', "UMAP.toChat('ورجيني صورة الخلية " + cid + "')", 1) : '')
          + (iv.indexOf('trees') >= 0 && mb.name_ar
             ? btn('جرّب سيناريو تشجير هون',
                   "UMAP.toChat('لو زدنا التشجير 3 نقاط مئوية ب" + mb.name_ar + " شو بصير؟')")
             : '');
        out(L.join('\n'), acts);
      }).catch(function () { out('ما قدرت أوصل للخادم لقراءة بيانات هاي النقطة.'); });
  }

  var TIER_AR = {Critical: 'أولوية حرجة', High: 'أولوية مرتفعة', Moderate: 'أولوية متوسطة',
                 Low: 'أولوية منخفضة', Very_Low: 'أولوية منخفضة جداً',
                 Population_Data_Unavailable: 'بيانات السكان غير متوفّرة'};
  function tierAr(t) { return TIER_AR[t] || t || ''; }

  function runRadius() {
    if (!PICK) return;
    var r = +el('lmapRad').value;
    out('جارِ حساب الدائرة (' + r + ' م)…');
    post('/api/geo/selection', {kind: 'radius', lon: PICK.lng, lat: PICK.lat, radius_m: r,
      label_ar: 'دائرة نصف قطرها ' + r + ' م'}, function (j) {
      if (j.status !== 'OK') { out(esc(j.reason_ar || 'ما في بيانات داخل هاي الدائرة.')); return; }
      SELGEO = {kind: 'radius', lon: PICK.lng, lat: PICK.lat, radius_m: r,
                label_ar: 'دائرة نصف قطرها ' + r + ' م'};
      changed(); dash(SELGEO);
      out(esc(j.text_ar || ''),
        btn('ضيفها للمقارنة', "UMAP.basket('radius')", 1)
        + btn('اسأل المساعد', "UMAP.toChat('شو وضع الحرارة بدائرة نصف قطرها " + r
              + " متر حول النقطة اللي حددتها؟')"));
    });
  }

  function closeRing() {
    MODE = 'pick'; syncModes();
    if (RINGLINE) MAP.removeLayer(RINGLINE);
    SELLAYER = L.polygon(RING.map(function (p) { return [p[1], p[0]]; }),
      {color: '#1E6B5C', weight: 2, fillColor: '#8EDAA7', fillOpacity: .18}).addTo(MAP);
    out('جارِ حساب المضلّع…');
    post('/api/geo/selection', {kind: 'polygon', ring: RING, label_ar: 'المضلّع اللي رسمته'},
      function (j) {
        if (j.status !== 'OK') { out(esc(j.reason_ar || 'ما في بيانات داخل هاد الشكل.')); return; }
        SELGEO = {kind: 'polygon', ring: RING.slice(), label_ar: 'المنطقة المرسومة'};
        changed(); dash(SELGEO);
        out(esc(j.text_ar || ''), btn('ضيفه للمقارنة', "UMAP.basket('polygon')", 1));
      });
  }

  function post(url, body, cb) {
    fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)}).then(function (r) { return r.json(); }).then(cb)
      .catch(function () { out('تعذّر الاتصال بالخادم.'); });
  }

  /* -------------------------------------------------- user-defined compare */
  function basket(kind, key, name) {
    var item;
    if (kind === 'place') item = {kind: 'place', place_key: key, label_ar: name};
    else if (kind === 'radius' && PICK) item = {kind: 'radius', lon: PICK.lng, lat: PICK.lat,
      radius_m: +el('lmapRad').value, label_ar: 'دائرة ' + el('lmapRad').value + ' م'};
    else if (kind === 'polygon' && RING.length >= 3) item = {kind: 'polygon', ring: RING.slice(),
      label_ar: 'مضلّع ' + (BASKET.length + 1)};
    if (!item) return;
    BASKET.push(item); changed();
    el('lmapCmp').textContent = 'قارن (' + BASKET.length + ')';
    if (BASKET.length >= 2) el('lmapCmp').classList.add('on');
  }

  function runCompare() {
    if (BASKET.length < 2) {
      out('ضيفي مجموعتين عالأقل: منطقة من الخريطة، أو دائرة، أو مضلّع رسمته.'); return;
    }
    out('جارِ حساب المقارنة…');
    post('/api/geo/compare', {items: BASKET}, function (j) {
      if (j.status !== 'OK') { out('ما قدرت أحسب المقارنة: ' + esc(j.reason || '')); return; }
      out(esc(j.text_ar || ''), btn('ابدأي من جديد', 'UMAP.resetCompare()', 1));
      dash(null, {compare: BASKET.slice(0, 4)});
    });
  }
  function resetCompare() {
    BASKET = []; changed(); el('lmapCmp').textContent = 'قارن'; el('lmapCmp').classList.remove('on');
    clearShapes(); el('lmapOut').classList.remove('show');
  }

  /* ---------------------------------------------------------- name search */
  var tmr = null;
  function search(q) {
    clearTimeout(tmr);
    if (!q || q.trim().length < 2) { el('lmapHitBox').innerHTML = ''; return; }
    tmr = setTimeout(function () {
      fetch('/api/geo/places?q=' + encodeURIComponent(q)).then(function (r) { return r.json(); })
        .then(function (j) {
          var rs = j.results || [];
          if (!rs.length) { el('lmapHitBox').innerHTML = '<ul><li>ما في نتيجة</li></ul>'; return; }
          el('lmapHitBox').innerHTML = '<ul>' + rs.map(function (g, i) {
            PLACES[i] = g;
            return '<li onclick="UMAP.goto(' + i + ')">' + esc(g.name_ar)
              + '<span class="k">' + esc(kindAr(g.kind))
              + (g.has_polygon ? '' : ' <span class="np">· بدون حدود</span>') + '</span></li>';
          }).join('') + '</ul>';
        });
    }, 220);
  }
  function kindAr(k) {
    return ({liwa: 'لواء', qada_nahiya: 'قضاء/ناحية', municipality: 'بلدية',
             place_polygon: 'حي (حدود)', gam_district: 'منطقة أمانة', gam_neighbourhood: 'حي أمانة',
             osm_place_town: 'بلدة', osm_place_village: 'قرية', osm_place_suburb: 'ضاحية',
             osm_place_neighbourhood: 'حي'}[k]) || k;
  }
  function goto(i) {
    var g = PLACES[i]; if (!g) return;
    el('lmapHitBox').innerHTML = ''; el('lmapSearch').value = g.name_ar;
    if (g.has_polygon) { showPlace(g.key, g.name_ar); return; }
    if (g.lon != null) {
      MAP.setView([g.lat, g.lon], 14);
      if (MARK) MAP.removeLayer(MARK);
      MARK = marker([g.lat, g.lon]).addTo(MAP).bindTooltip(g.name_ar).openTooltip();
      PICK = L.latLng(g.lat, g.lon);
      out('<b>' + esc(g.name_ar) + '</b> — ' + esc(kindAr(g.kind))
        + '\nما عندي حدود موثّقة لهاد الاسم، فما بقدر أعطيك متوسط الحي.\n'
        + 'بقدر أحسبلك إحصاء <b>دائرة</b> حول الموقع — والنتيجة بتتوسم «دائرة»، مش «حي».',
        btn('احسبي دائرة ' + el('lmapRad').value + ' م', 'UMAP.radiusHere()')
        + btn('اسأل المساعد', "UMAP.toChat('شو حرارة " + g.name_ar.replace(/'/g, '') + "؟')", 1));
      return;
    }
    out('<b>' + esc(g.name_ar) + '</b> — ' + esc(kindAr(g.kind))
      + '\nعندي الاسم بس بدون حدود ولا موقع، فما بقدر أحسب عليه إشي.');
  }
  function radiusHere() {
    if (!PICK) return;
    MODE = 'radius'; syncModes();
    if (CIRC) MAP.removeLayer(CIRC);
    CIRC = L.circle(PICK, {radius: +el('lmapRad').value, color: '#1E6B5C', weight: 2,
      fillColor: '#8EDAA7', fillOpacity: .18}).addTo(MAP);
    runRadius();
  }

  function showPlace(key, name) {
    boundaries()
      .then(function (gj) {
        var f = (gj.features || []).filter(function (x) {
          return (x.properties || {}).place_key === key; });
        if (SELLAYER) MAP.removeLayer(SELLAYER);
        if (f.length) {
          SELLAYER = L.geoJSON({type: 'FeatureCollection', features: f},
            {pane: 'ushapes', style: {color: '#B3122D', weight: 3, fillColor: '#EA7946', fillOpacity: .10}}).addTo(MAP);
          MAP.fitBounds(SELLAYER.getBounds());
        }
        askPlace(key, name);
      });
  }

  /* -------------------------------------------------- chat <-> map sync */
  function toChat(q) {
    var inp = document.querySelector('.send input, #q, input[name=q]');
    if (inp) { inp.value = q; inp.focus(); }
    if (typeof window.submitQ === 'function') window.submitQ(q);
    var c = document.querySelector('.panel, #chat');
    if (c) c.scrollIntoView({behavior: 'smooth', block: 'center'});
  }

  function fromChat(m) {
    if (!m || !MAP) return;
    if (m.layer && OV[m.layer]) setOverlay(m.layer);
    // Phase 12C TASK 1: the assistant recognised a place - go there, do not wait for a
    // button. `navigate` is set by the backend only for a place it actually resolved.
    if (m.navigate) {
      if (m.action === 'center_point' || m.action === 'point') {
        navigateTo({lat: m.lat != null ? m.lat : (m.point || {}).lat,
                    lon: m.lon != null ? m.lon : (m.point || {}).lon,
                    label_ar: m.label_ar || (m.point || {}).label_ar,
                    zoom: m.zoom || 14, approximate: m.approximate !== false});
        return;
      }
      if (m.action === 'show_place' && m.place_key) { zoomToPlaces([m.place_key]); return; }
      if (m.action === 'show_places' && m.place_keys) { zoomToPlaces(m.place_keys); return; }
    }
    if (m.action === 'center_point' && m.lon != null) {
      navigateTo({lat: m.lat, lon: m.lon, label_ar: m.label_ar, zoom: m.zoom || 14,
                  approximate: true});
      return;
    }
    if (m.action === 'places' && m.place_keys && m.place_keys.length) {
      SHOWN = {t: 'places', keys: m.place_keys.slice()}; changed();
      boundaries()
        .then(function (gj) {
          var want = {}; m.place_keys.forEach(function (k) { want[k] = 1; });
          var f = (gj.features || []).filter(function (x) { return want[(x.properties || {}).place_key]; });
          if (SELLAYER) MAP.removeLayer(SELLAYER);
          if (f.length) {
            SELLAYER = L.geoJSON({type: 'FeatureCollection', features: f},
              {pane: 'ushapes',
               style: {color: '#B3122D', weight: 3.5, fillColor: '#EA7946', fillOpacity: .10},
               onEachFeature: function (ft, lay) {
                 lay.bindTooltip((ft.properties || {}).name_ar || '', {sticky: true, className: 'lmap-tip'});
               }}).addTo(MAP);
            MAP.fitBounds(SELLAYER.getBounds(), {padding: [24, 24]});
            el('lmapHint').textContent = 'المناطق اللي ردّ عليها المساعد معلّمة عالخريطة';
          }
        });
      return;
    }
    if (m.action === 'point' && m.point) {
      MAP.setView([m.point.lat, m.point.lon], 14);
      if (MARK) MAP.removeLayer(MARK);
      MARK = marker([m.point.lat, m.point.lon]).addTo(MAP);
      if (m.point.label_ar) MARK.bindTooltip(m.point.label_ar).openTooltip();
      PICK = L.latLng(m.point.lat, m.point.lon);
      return;
    }
    if (m.action === 'highlight' || m.action === 'focus') {
      var G = grid(); if (!G) return;
      var ids = {}; (m.cells || []).forEach(function (c) { ids[c] = 1; });
      if (m.focus != null) ids[m.focus] = 1;
      SHOWN = {t: 'cells', ids: Object.keys(ids).map(Number)}; changed();
      var pts = [];
      for (var i = 0; i < G.length; i++) if (ids[G[i][0]]) pts.push(G[i]);
      if (SELLAYER) MAP.removeLayer(SELLAYER);
      SELLAYER = L.layerGroup(pts.map(function (p) {
        return L.circleMarker([p[2], p[1]], {pane: 'ushapes', radius: 8, color: '#fff',
          weight: 2.5, fillColor: '#B3122D', fillOpacity: .95})
          .bindTooltip('الخلية ' + p[0] + ' · ' + fmt(p[3]) + '°م', {className: 'lmap-tip'});
      })).addTo(MAP);
      if (pts.length) {
        MAP.fitBounds(L.latLngBounds(pts.map(function (p) { return [p[2], p[1]]; })).pad(0.35));
      }
      el('lmapHint').textContent = 'نتائج المحادثة معلّمة عالخريطة (' + pts.length + ' خلية)';
    }
  }

  /* --------------------------------------------------------------- modes */
  function syncModes() {
    ['pick', 'radius', 'poly'].forEach(function (m) {
      var b = el('lmapMode_' + m);
      if (b) b.classList.toggle('on', MODE === m);
    });
    el('lmapHint').textContent = {pick: 'اضغط عالخريطة لاختيار خلية',
      radius: 'اضغط عالخريطة لتحديد مركز الدائرة',
      poly: 'اضغط لإضافة رؤوس، ودوبل كليك للإغلاق'}[MODE];
    MAP.doubleClickZoom[MODE === 'poly' ? 'disable' : 'enable']();
  }
  function setMode(m) { MODE = m; if (m !== 'poly') { RING = []; if (RINGLINE) { MAP.removeLayer(RINGLINE); RINGLINE = null; } } syncModes(); }


  /* ================================================ Phase 12C: conversational GIS
     TASK 1 - when the assistant recognises a place, the map GOES there by itself.
     TASK 2 - drawing is driven from buttons in the chat, with undo / cancel / confirm.
     TASK 3 - a confirmed selection carries the chat session, so the backend can
              resume the question the user already asked instead of asking it again.
     Nothing here invents a boundary: a point is shown as a point and said to be one. */

  var SESSION = null;           // the chat session id, set by the page
  var SELMODE = null;           // the pending selection request, when one is active
  var SELDONE = null;           // callback once a selection is confirmed
  var AREAHUD = null;

  function setSession(s) { SESSION = s || null; }

  function ensureSize() {
    // A Leaflet map created while its container had a different size keeps a stale
    // internal size, and every setView then lands in the wrong place or appears not to
    // move at all. In the React twin the assistant loads inside an iframe that is
    // resized after boot, so this is not hypothetical.
    try { if (MAP) MAP.invalidateSize(false); } catch (e) {}
  }

  function reveal() {
    // bring the map into view; harmless when it is already on screen
    try {
      var host = el('lmapPanel') || el('lmap');
      if (host && host.scrollIntoView) host.scrollIntoView({behavior: 'smooth', block: 'center'});
    } catch (e) {}
  }

  function navigateTo(p) {
    if (!MAP || !p || p.lat == null || p.lon == null) return false;
    ensureSize();
    reveal();
    MAP.setView([p.lat, p.lon], p.zoom || 14, {animate: true});
    if (MARK) { MAP.removeLayer(MARK); MARK = null; }
    MARK = marker([p.lat, p.lon]).addTo(MAP);
    SHOWN = {t: 'point', p: {lat: p.lat, lon: p.lon, label_ar: p.label_ar, approximate: !!p.approximate}};
    changed();
    if (p.label_ar) {
      MARK.bindTooltip(p.label_ar + (p.approximate ? ' (موقع تقريبي)' : ''),
                       {permanent: true, direction: 'top', className: 'lmap-tip'}).openTooltip();
    }
    PICK = L.latLng(p.lat, p.lon);
    el('lmapHint').textContent = p.approximate
      ? 'هاد موقع تقريبي للاسم — حدود الحي الدقيقة مش متوفرة.'
      : (p.label_ar || '');
    return true;
  }

  function zoomToPlaces(keys, cb, quiet) {
    if (!MAP || !keys || !keys.length) return;
    ensureSize();
    boundaries().then(function (gj) {
        SHOWN = {t: 'places', keys: keys.slice()};
        var want = {}; keys.forEach(function (k) { want[k] = 1; });
        var f = (gj.features || []).filter(function (x) { return want[(x.properties || {}).place_key]; });
        if (!f.length) return;
        if (SELLAYER) MAP.removeLayer(SELLAYER);
        SELLAYER = L.geoJSON({type: 'FeatureCollection', features: f},
          {pane: 'ushapes',
           style: {color: '#B3122D', weight: 3.5, fillColor: '#EA7946', fillOpacity: .10},
           onEachFeature: function (ft, lay) {
             lay.bindTooltip((ft.properties || {}).name_ar || '', {sticky: true, className: 'lmap-tip'});
           }}).addTo(MAP);
        if (!quiet) reveal();
        if (quiet !== 'keep') MAP.fitBounds(SELLAYER.getBounds(), {padding: [24, 24]});
        if (cb) cb();
      }).catch(function () {});
  }

  function apiUrl(p) {
    // api.py rewrites the '/api/...' literals in this file when the page is served
    // under a path prefix (/assistant/ in the integrated twin), so the literal passed
    // in already carries the right prefix. Nothing to add here.
    return p;
  }

  /* ---------------------------------------------- guided selection (TASK 2) */

  function areaOfRing(ring) {
    if (!ring || ring.length < 3) return 0;
    // spherical excess is overkill at city scale; project to metres locally
    var lat0 = ring[0][1] * Math.PI / 180, R = 6378137;
    var pts = ring.map(function (p) {
      return [R * (p[0] * Math.PI / 180) * Math.cos(lat0), R * (p[1] * Math.PI / 180)];
    });
    var a = 0;
    for (var i = 0, n = pts.length; i < n; i++) {
      var j = (i + 1) % n;
      a += pts[i][0] * pts[j][1] - pts[j][0] * pts[i][1];
    }
    return Math.abs(a / 2);
  }

  function hud(html) {
    if (!AREAHUD) {
      AREAHUD = document.createElement('div');
      AREAHUD.id = 'lmapDrawHud';
      (el('lmapPanel') || el('lmap').parentNode).appendChild(AREAHUD);
    }
    AREAHUD.innerHTML = html || '';
    AREAHUD.style.display = html ? 'block' : 'none';
  }

  function drawHud() {
    var n = RING.length;
    var km2 = areaOfRing(RING) / 1e6;
    var guide = n < 3
      ? 'اضغط على الخريطة لتحديد زوايا المنطقة (بدها 3 نقاط على الأقل).'
      : 'كمّل الزوايا، وإذا خلصت اضغط «اعتماد المنطقة».';
    hud('<div class="dh-g">' + guide + '</div>'
      + '<div class="dh-s">النقاط: <b>' + n + '</b>'
      + (n >= 3 ? ' · المساحة: <b>' + km2.toFixed(2) + ' كم²</b>' : '') + '</div>'
      + '<div class="dh-b">'
      + '<button class="dh-ok" ' + (n >= 3 ? '' : 'disabled ')
      + 'onclick="UMAP.confirmSelection()">اعتماد المنطقة</button>'
      + '<button onclick="UMAP.undoVertex()">تراجع عن آخر نقطة</button>'
      + '<button onclick="UMAP.redraw()">إعادة الرسم</button>'
      + '<button class="dh-x" onclick="UMAP.cancelSelection()">إلغاء</button>'
      + '</div>');
  }

  function radiusHud() {
    var r = Number(el('lmapRad').value || 1000);
    hud('<div class="dh-g">اضغط على الخريطة لتحديد مركز الدائرة، وبعدين «اعتماد المنطقة».</div>'
      + '<div class="dh-s">نصف القطر: <b>' + r + ' م</b>'
      + (PICK ? ' · المركز محدّد' : ' · لسه ما حددت المركز') + '</div>'
      + '<div class="dh-b">'
      + '<button class="dh-ok" ' + (PICK ? '' : 'disabled ')
      + 'onclick="UMAP.confirmSelection()">اعتماد المنطقة</button>'
      + '<button onclick="UMAP.redraw()">إعادة التحديد</button>'
      + '<button class="dh-x" onclick="UMAP.cancelSelection()">إلغاء</button>'
      + '</div>');
  }

  function startSelection(tool, opts) {
    opts = opts || {};
    SELMODE = {tool: tool, label_ar: opts.label_ar || null};
    SELDONE = opts.onDone || null;
    ensureSize();
    if (opts.point) navigateTo(opts.point);
    else reveal();
    clearShapes();
    if (tool === 'poly') { setMode('poly'); drawHud(); }
    else if (tool === 'radius') { setMode('radius'); radiusHud(); }
    else { setMode('pick'); hud('<div class="dh-g">اضغط على الخريطة لاختيار موقع.</div>'
      + '<div class="dh-b"><button class="dh-x" onclick="UMAP.cancelSelection()">إلغاء</button></div>'); }
  }

  function undoVertex() {
    if (!RING.length) return;
    RING.pop();
    if (RINGLINE) { MAP.removeLayer(RINGLINE); RINGLINE = null; }
    if (RING.length) {
      RINGLINE = L.polyline(RING.map(function (p) { return [p[1], p[0]]; }),
        {color: '#1E6B5C', weight: 2, dashArray: '4 4'}).addTo(MAP);
    }
    drawHud();
  }

  function redraw() {
    clearShapes();
    if (SELMODE && SELMODE.tool === 'poly') { setMode('poly'); drawHud(); }
    else if (SELMODE && SELMODE.tool === 'radius') { PICK = null; setMode('radius'); radiusHud(); }
  }

  function cancelSelection() {
    var had = !!SELMODE;
    SELMODE = null; SELDONE = null;
    clearShapes(); setMode('pick'); hud('');
    if (had && window.UCHAT && UCHAT.say) {
      UCHAT.say('تمام، ألغيت التحديد. اسألني من جديد وقت ما بتحب.');
    }
    // tell the backend the parked request is cancelled, so it is not resumed later
    if (had && SESSION) {
      fetch(apiUrl('/api/session/selection_cancel'),
        {method: 'POST', headers: {'Content-Type': 'application/json'},
         body: JSON.stringify({session: SESSION})}).catch(function () {});
    }
  }

  function confirmSelection() {
    if (!SELMODE) return;
    var body = {session: SESSION, confirm: true};
    if (SELMODE.tool === 'poly') {
      if (RING.length < 3) return;
      body.kind = 'polygon'; body.ring = RING.slice();
      body.label_ar = SELMODE.label_ar || 'منطقة الدراسة اللي حددتها';
      if (RINGLINE) MAP.removeLayer(RINGLINE);
      SELLAYER = L.polygon(RING.map(function (p) { return [p[1], p[0]]; }),
        {color: '#1E6B5C', weight: 2.5, fillColor: '#8EDAA7', fillOpacity: .20}).addTo(MAP);
    } else if (SELMODE.tool === 'radius') {
      if (!PICK) return;
      body.kind = 'radius'; body.lon = PICK.lng; body.lat = PICK.lat;
      body.radius_m = Number(el('lmapRad').value || 1000);
      body.label_ar = SELMODE.label_ar || ('دائرة نصف قطرها ' + body.radius_m + ' م');
    } else { return; }
    hud('<div class="dh-g">جارِ الحساب على المنطقة اللي حددتها…</div>');
    setMode('pick');
    fetch(apiUrl('/api/geo/selection'), {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        hud('');
        SELMODE = null;
        if (j && j.status === 'OK') {
          SELGEO = {kind: body.kind, ring: body.ring, lon: body.lon, lat: body.lat,
                    radius_m: body.radius_m, label_ar: body.label_ar};
          changed();
          if (!j.resumed) dash(SELGEO);
        }
        // The backend resumes whatever question was parked; the chat shows the answer,
        // so the user never retypes it.
        if (j && j.resumed && window.UCHAT && UCHAT.inject) { UCHAT.inject(j.resumed); }
        else if (j && j.status === 'OK' && window.UCHAT && UCHAT.say) {
          UCHAT.say(j.text_ar || 'تمام، اعتمدت المنطقة.');
        } else if (j && j.status !== 'OK' && window.UCHAT && UCHAT.say) {
          UCHAT.say(j.reason_ar || 'ما قدرت أحسب على هاد التحديد. جرّب تحديد تاني.');
        }
        if (SELDONE) { try { SELDONE(j); } catch (e) {} }
        SELDONE = null;
      })
      .catch(function () { hud(''); SELMODE = null;
        if (window.UCHAT && UCHAT.say) UCHAT.say('تعذّر الاتصال بالخادم.'); });
  }

  /* Several failed tiles in a row: go back to the street map and say so, instead of a grey map. */
  function watchTiles(layer) {
    var bad = 0;
    layer.on('tileload', function () { bad = 0; });
    layer.on('tileerror', function () {
      if (++bad < 6 || !MAP.hasLayer(layer)) return;
      bad = 0; el('lmapBase').value = 'street'; UMAP.base('street');
      fetch('/api/imagery/config').then(function (r) { return r.json(); }).then(function (c) {
        IMGCFG = c; if (!c.available) SAT = null;
        el('lmapHint').textContent = c.available
          ? 'الصور الجوية مش واصلة حالياً، فرجعنا لخريطة الشوارع. جرّب بعد شوي.' : c.off_reason_ar;
      }).catch(function () {});
    });
  }

  window.UMAP = {boot: boot, setOverlay: setOverlay, toggleBoundary: toggleBoundary,
    setMode: setMode, search: search, goto: goto, basket: basket, runCompare: runCompare,
    resetCompare: resetCompare, toChat: toChat, fromChat: fromChat, radiusHere: radiusHere,
    runRadius: runRadius, clearShapes: function () { clearShapes(); el('lmapOut').classList.remove('show'); },
    // Phase 12C
    setSession: setSession, navigateTo: navigateTo, zoomToPlaces: zoomToPlaces,
    startSelection: startSelection, confirmSelection: confirmSelection,
    cancelSelection: cancelSelection, undoVertex: undoVertex, redraw: redraw,
    selectionActive: function () { return !!SELMODE; },
    opacity: function (v) { OPACITY = v / 100; if (OV[LAYER]) OV[LAYER].setOpacity(OPACITY); changed(); },
    base: function (v) {
      // TASK 5: streets <-> detailed imagery. The imagery provider is the SAME adapter the
      // chat cards use, so the two views can never show different imagery.
      var wantImg = (v === 'img' || v === 'sat');
      if (wantImg && !SAT) {
        if (!IMGCFG) { fetch('/api/imagery/config').then(function (r) { return r.json(); })
          .then(function (c) { IMGCFG = c; UMAP.base(v); }); return; }
        if (!IMGCFG.available) { el('lmapHint').textContent = IMGCFG.off_reason_ar;
          el('lmapBase').value = 'street'; return; }
        SAT = L.tileLayer(IMGCFG.tiles, {pane: 'ubase', maxZoom: IMGCFG.max_zoom,
          attribution: IMGCFG.attribution});
        watchTiles(SAT);
      }
      if (wantImg) {
        if (BASE.street && MAP.hasLayer(BASE.street)) MAP.removeLayer(BASE.street);
        SAT.addTo(MAP);
      } else {
        if (SAT && MAP.hasLayer(SAT)) MAP.removeLayer(SAT);
        if (BASE.street) BASE.street.addTo(MAP);
      }
      changed();
    },
    labels: function (on) { LABELS_ON = !!on; drawLabels(); changed(); },

    /* ---- Phase 13: restore, reset, and the link with the analytics dashboard --------- */
    boundaries: boundaries,
    selection: function () { return SELGEO; },
    focusCell: function (id) {          // from the dashboard: mark the cell without scrolling
      var G = grid(), p = null;
      for (var i = 0; G && i < G.length; i++) if (G[i][0] === id) { p = G[i]; break; }
      if (!p) return;
      clearShapes();
      MARK = marker([p[2], p[1]]).addTo(MAP);
      SHOWN = {t: 'cells', ids: [id]}; changed();
      if (!MAP.getBounds().contains([p[2], p[1]])) MAP.panTo([p[2], p[1]]);
      identifyCell(id);
    },
    showPlaces: function (keys) { clearShapes(); zoomToPlaces(keys, null, true); },
    wholeCity: function () {
      clearShapes(); el('lmapOut').classList.remove('show');
      if (META) MAP.fitBounds(META.bounds);
    },
    dropPending: function () { SELMODE = null; SELDONE = null; hud(''); setMode('pick'); },
    resetAll: function () {
      SELMODE = null; SELDONE = null; hud('');
      if (SCN.on) clearScenario();
      SCN.left = 'baseline'; SCN.right = 'simulated'; SCN.split = 0.5;
      resetCompare(); setMode('pick'); PICK = null; window.__LAST_POINT__ = null;
      setOverlay('lst');
      if (META) MAP.fitBounds(META.bounds);
    },
    viewState: function () {
      if (!MAP || !MAP._loaded) return null;
      var c = MAP.getCenter();
      return {c: [c.lat, c.lng], z: MAP.getZoom(), layer: LAYER, op: OPACITY, labels: LABELS_ON,
              base: el('lmapBase').value, rad: Number(el('lmapRad').value),
              bnd: Object.keys(BOUND).filter(function (l) { return BOUND[l] && MAP.hasLayer(BOUND[l]); }),
              selection: SELGEO, shown: SHOWN, basket: BASKET,
              scenario: SCN.on ? {type: SCN.type, pp: SCN.pp, place: SCN.place, left: SCN.left,
                                  right: SCN.right, split: SCN.split} : null};
    },
    restoreView: function (s, done) {
      RESTORED = true;
      var tries = 0;
      (function go() {
        if (!MAP || !META || !BASE.street) { if (tries++ < 80) setTimeout(go, 100); else if (done) done(); return; }
        try {
          if (s.layer && OV[s.layer]) setOverlay(s.layer);
          if (s.op) { UMAP.opacity(s.op * 100); el('lmapOp').value = Math.round(s.op * 100); }
          if (s.labels === false) { el('lmapLbl').checked = false; LABELS_ON = false; }
          if (s.rad) { el('lmapRad').value = s.rad; el('lmapRadV').textContent = s.rad + ' م'; }
          if (s.base && s.base !== 'street') { el('lmapBase').value = s.base; UMAP.base(s.base); }
          (s.bnd || []).forEach(function (l) { toggleBoundary(Number(l), el('lmapB' + l)); });
          if (s.basket && s.basket.length) {
            BASKET = s.basket; el('lmapCmp').textContent = 'قارن (' + BASKET.length + ')';
            el('lmapCmp').classList.toggle('on', BASKET.length >= 2);
          }
          var g = s.selection;
          if (g && g.kind === 'polygon') {
            RING = g.ring.slice();
            SELLAYER = L.polygon(g.ring.map(function (p) { return [p[1], p[0]]; }),
              {color: '#1E6B5C', weight: 2.5, fillColor: '#8EDAA7', fillOpacity: .20}).addTo(MAP);
          } else if (g && g.kind === 'radius') {
            PICK = L.latLng(g.lat, g.lon);
            CIRC = L.circle(PICK, {radius: g.radius_m, color: '#1E6B5C', weight: 2,
              fillColor: '#8EDAA7', fillOpacity: .18}).addTo(MAP);
          }
          SELGEO = g || null;
          var w = s.shown;
          if (!g && w && w.t === 'places') zoomToPlaces(w.keys, null, 'keep');
          else if (!g && w && w.t === 'point') {
            MARK = marker([w.p.lat, w.p.lon]).addTo(MAP); PICK = L.latLng(w.p.lat, w.p.lon);
            if (w.p.label_ar) MARK.bindTooltip(w.p.label_ar + (w.p.approximate ? ' (موقع تقريبي)' : ''),
              {permanent: true, direction: 'top', className: 'lmap-tip'});
          } else if (!g && w && w.t === 'cells') {
            var ids = {}, G = grid() || []; w.ids.forEach(function (i) { ids[i] = 1; });
            SELLAYER = L.layerGroup(G.filter(function (p) { return ids[p[0]]; }).map(function (p) {
              return L.circleMarker([p[2], p[1]], {pane: 'ushapes', radius: 8, color: '#fff', weight: 2.5,
                fillColor: '#B3122D', fillOpacity: .95});
            })).addTo(MAP);
          }
          SHOWN = w || null;
          MAP.setView(s.c, s.z, {animate: false});
          if (s.scenario) {
            SCN.left = s.scenario.left; SCN.right = s.scenario.right; SCN.split = s.scenario.split;
            scenarioView({type: s.scenario.type, pp: s.scenario.pp, place: s.scenario.place, keep: true})
              .then(function () { MAP.setView(s.c, s.z, {animate: false}); });
          }
        } catch (e) { console.error('map restore', e); }
        if (done) setTimeout(done, 400);
      })();
    },

    /* ---- Phase 12B TASK 4: before/after scenario visualization ------------
       Two ImageOverlays of the SAME scenario in the SAME pixel space, one
       clipped by a draggable divider. Because both rasters are the engine's
       own per-cell output on one shared temperature scale, what the slider
       reveals is a real difference, not a rendering artefact. */
    scenario: function (opts) { return scenarioView(opts); },
    scenarioClear: function () { return clearScenario(); },
    scenarioState: function () {
      return {on: !!SCN.on, type: SCN.type, pp: SCN.pp, place: SCN.place,
              left: SCN.left, right: SCN.right, split: SCN.split,
              layers: SCN.layers ? SCN.layers.map(function (l) { return l.id; }) : null};
    },
    map: function () { return MAP; },
    labelState: function () {
      return {loaded: LABEL_DATA ? LABEL_DATA.length : null, on: LABELS_ON,
              zoom: MAP ? MAP.getZoom() : null,
              drawn: LABELS ? LABELS.getLayers().length : null};
    }};
})();
