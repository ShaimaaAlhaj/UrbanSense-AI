/* UrbanSense-AI - Phase 13 TASK 10: the Urban Heat Analytics Dashboard.

   It takes the place of the classic grid map that Phase 12C hid, and is not a second copy of
   the main map: the main map is for finding and drawing, this one is for reading the numbers of
   whatever is selected there. Both follow each other.

   Every figure comes from /api/analytics/*, which aggregates with the same function the chat
   answers use. Nothing is estimated in this file; the only arithmetic here is drawing. */
(function () {
  'use strict';
  var L_ = window.L, MAPD = null, GRID = null, CELLS = null, BYID = null, LAYER = null, MARK = null, SHAPE = null;
  var STREET = null, AERIAL = null, IMGPTS = null, CITY = null, CUR = null, CMP = null, SCN = null, SCNCELLS = null, RANK = null;
  var ST = {scope: {kind: 'city'}, compare: null, scenario: null, metric: 'lst', level: 'liwa', rank: 'lst', imgs: false, sat: false};
  var seq = 0, booted = false;

  var LST_STOPS = [[255, 241, 184], [253, 190, 94], [232, 96, 52], [138, 16, 48]];
  var LST_DOM = [35.7, 53.8];
  var TIERS = [['Very_Low', 'منخفضة جداً'], ['Low', 'منخفضة'], ['Moderate', 'متوسطة'], ['High', 'مرتفعة'], ['Critical', 'حرجة']];
  var TIER_COL = ['#f3d9b1', '#eab676', '#dd8447', '#b8472f', '#74142c'];
  var GREEN = [[238, 240, 214], [170, 205, 140], [84, 150, 86], [18, 84, 50]];
  var GREY = [[240, 238, 232], [196, 190, 200], [138, 128, 158], [70, 58, 98]];
  var METRICS = {
    lst: {ar: 'حرارة سطح الأرض', unit: '°م', src: 'lst', stops: LST_STOPS, dom: LST_DOM, nd: 1},
    tier: {ar: 'فئة الأولوية الحرارية (HPI)', unit: '', src: 'hpi'},
    ndvi: {ar: 'مؤشر النبات NDVI', unit: '', src: 'ndvi', stops: GREEN, dom: [0, 0.4], nd: 2},
    built: {ar: 'نسبة البناء', unit: '%', src: 'landcover', stops: GREY, dom: [0, 100], nd: 0},
    delta: {ar: 'فرق السيناريو', unit: '°م', src: 'scenario', nd: 2}
  };

  /* ------------------------------------------------------------------ small helpers */
  function el(id) { return document.getElementById(id); }
  function mk(tag, cls, text) {
    var n = document.createElement(tag); if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text; return n;
  }
  function sv(tag, at, text) {
    var n = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (var k in at) n.setAttribute(k, at[k]);
    if (text !== undefined) n.textContent = text; return n;
  }
  function f(v, nd) {
    return (v === null || v === undefined || !isFinite(v)) ? 'غير متوفر'
      : Number(v).toLocaleString('en-US', {minimumFractionDigits: nd, maximumFractionDigits: nd});
  }
  function signed(v, nd) { return (v === null || v === undefined) ? 'غير متوفر' : (v > 0 ? '+' : v < 0 ? '−' : '') + f(Math.abs(v), nd); }
  function ltr(s) { return '\u2066' + s + '\u2069'; }
  function ramp(stops, t) {
    t = Math.max(0, Math.min(1, t)); var n = stops.length - 1, j = Math.min(n - 1, Math.floor(t * n)), a = t * n - j;
    return 'rgb(' + [0, 1, 2].map(function (i) { return Math.round(stops[j][i] * (1 - a) + stops[j + 1][i] * a); }).join(',') + ')';
  }
  function deltaCol(d, m) {            // blue = cooler, orange = warmer, grey = no change
    if (Math.abs(d) < 0.0005) return '#d9d9d6';
    var t = Math.min(1, Math.abs(d) / m), a = d < 0 ? [206, 224, 244] : [250, 218, 196], b = d < 0 ? [16, 74, 150] : [178, 62, 8];
    return 'rgb(' + [0, 1, 2].map(function (i) { return Math.round(a[i] * (1 - t) + b[i] * t); }).join(',') + ')';
  }
  function post(url, body) {
    return fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})
      .then(function (r) { return r.json(); });
  }
  function save() { try { if (window.USESSION) USESSION.save(); } catch (e) {} }
  function srcLine(k) {
    var s = CITY && CITY.sources && CITY.sources[k]; return s ? 'المصدر: ' + s.ar : '';
  }

  /* ------------------------------------------------------------------ tooltip */
  var TIP = null;
  function tip(ev, lines) {
    if (!TIP) { TIP = mk('div', 'ud-tip'); TIP.setAttribute('role', 'tooltip'); document.body.appendChild(TIP); }
    if (!lines) { TIP.style.display = 'none'; return; }
    TIP.textContent = '';
    lines.forEach(function (t, i) { TIP.appendChild(mk(i ? 'div' : 'b', null, t)); });
    TIP.style.display = 'block';
    var x = ev.clientX + 14, y = ev.clientY + 14, w = TIP.offsetWidth, h = TIP.offsetHeight;
    if (x + w > innerWidth - 8) x = ev.clientX - w - 14;
    if (y + h > innerHeight - 8) y = ev.clientY - h - 14;
    TIP.style.left = Math.max(6, x) + 'px'; TIP.style.top = Math.max(6, y) + 'px';
  }
  function hover(node, lines) {
    node.addEventListener('pointermove', function (e) { tip(e, lines); });
    node.addEventListener('pointerleave', function () { tip(null, null); });
    node.setAttribute('tabindex', '0'); node.setAttribute('aria-label', lines.join('، '));
    node.addEventListener('focus', function () { var r = node.getBoundingClientRect(); tip({clientX: r.left + r.width / 2, clientY: r.top}, lines); });
    node.addEventListener('blur', function () { tip(null, null); });
  }

  /* ------------------------------------------------------------------ the grid layer */
  // Neighbour offsets of the UTM grid in degrees, measured from the page's own cell centres, so
  // each 100 m cell is drawn as the slightly rotated square it is.
  var DC = null, DR = null;
  function measureSteps() {
    var sc = [0, 0, 0], sr = [0, 0, 0];
    for (var i = 0; i < CELLS.length && (sc[2] < 4000 || sr[2] < 4000); i += 3) {
      var p = CELLS[i], a = BYID.get(p[0] + 1), b = BYID.get(p[0] + 1000);
      if (a) { sc[0] += a[1] - p[1]; sc[1] += a[2] - p[2]; sc[2]++; }
      if (b) { sr[0] += b[1] - p[1]; sr[1] += b[2] - p[2]; sr[2]++; }
    }
    DC = [sc[0] / sc[2], sc[1] / sc[2]]; DR = [sr[0] / sr[2], sr[1] / sr[2]];
  }
  function cellColour(i) {
    var m = ST.metric, p = CELLS[i];
    if (m === 'lst') return p[3] === null ? null : ramp(LST_STOPS, (p[3] - LST_DOM[0]) / (LST_DOM[1] - LST_DOM[0]));
    if (m === 'delta') {
      if (!SCNCELLS) return null;
      var d = SCNCELLS.cells[p[0]]; return d === undefined ? null : deltaCol(d, SCNCELLS.span);
    }
    if (!GRID) return null;
    var g = GRID.at.get(p[0]); if (g === undefined) return null;
    if (m === 'tier') { var t = GRID.tier[g]; return t === null ? '#b9c0bb' : TIER_COL[t]; }
    var v = m === 'ndvi' ? GRID.ndvi_pm[g] : GRID.built_pm[g];
    if (v === null) return null;
    var q = METRICS[m]; v = m === 'ndvi' ? v / 1000 : v / 10;
    return ramp(q.stops, (v - q.dom[0]) / (q.dom[1] - q.dom[0]));
  }
  function gridLayer() {
    var G = L_.GridLayer.extend({
      createTile: function (c) {
        var size = this.getTileSize(), t = document.createElement('canvas');
        var r = Math.min(window.devicePixelRatio || 1, 2);
        t.width = size.x * r; t.height = size.y * r;
        var x = t.getContext('2d'); x.scale(r, r);
        var o = c.scaleBy(size), z = c.z;
        var nw = MAPD.unproject(o, z), se = MAPD.unproject(o.add(size), z), pad = 0.0015;
        for (var i = 0; i < CELLS.length; i++) {
          var p = CELLS[i];
          if (p[1] < nw.lng - pad || p[1] > se.lng + pad || p[2] > nw.lat + pad || p[2] < se.lat - pad) continue;
          var col = cellColour(i); if (!col) continue;
          var k = 0.505, q = [[-k, -k], [k, -k], [k, k], [-k, k]];
          x.beginPath();
          for (var j = 0; j < 4; j++) {
            var pt = MAPD.project([p[2] + q[j][0] * DC[1] + q[j][1] * DR[1], p[1] + q[j][0] * DC[0] + q[j][1] * DR[0]], z).subtract(o);
            if (j) x.lineTo(pt.x, pt.y); else x.moveTo(pt.x, pt.y);
          }
          x.closePath(); x.fillStyle = col; x.fill();
          if (z >= 15) { x.strokeStyle = 'rgba(255,255,255,.55)'; x.lineWidth = 1; x.stroke(); }
        }
        return t;
      }
    });
    return new G({opacity: 0.82, attribution: ''});
  }
  function cellAt(ll) {
    var best = null, bd = 1e9, cx = Math.cos(ll.lat * Math.PI / 180);
    for (var i = 0; i < CELLS.length; i++) {
      var dx = (CELLS[i][1] - ll.lng) * cx, dy = CELLS[i][2] - ll.lat, d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = CELLS[i]; }
    }
    return Math.sqrt(bd) * 111320 <= 71 ? best : null;       // half a cell diagonal
  }

  /* ------------------------------------------------------------------ the map */
  function bootMap() {
    MAPD = L_.map(el('udMap'), {center: [31.95, 35.93], zoom: 11, scrollWheelZoom: false, preferCanvas: true, zoomSnap: 0.5});
    STREET = L_.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19,
      attribution: '© OpenStreetMap contributors (ODbL)'}).addTo(MAPD);
    if (window.UIMG && UIMG.config) UIMG.config().then(function (c) {      // offered only when it is on
      if (!c || !c.available) return;
      AERIAL = L_.tileLayer(c.tiles, {maxZoom: c.max_zoom, attribution: c.attribution});
      el('udSatBox').hidden = false; if (ST.sat) aerial(true);
    });
    MAPD.on('focus', function () { MAPD.scrollWheelZoom.enable(); });
    MAPD.on('blur', function () { MAPD.scrollWheelZoom.disable(); });
    LAYER = gridLayer().addTo(MAPD);
    var t = 0;
    MAPD.on('mousemove', function (e) {
      if (t) return; t = requestAnimationFrame(function () {
        t = 0; var p = cellAt(e.latlng); if (!p) { tip(null, null); return; } tip(e.originalEvent, cellLines(p));
      });
    });
    MAPD.on('mouseout', function () { tip(null, null); });
    MAPD.on('click', function (e) {
      var p = cellAt(e.latlng);
      if (!p) { note('هاي النقطة خارج منطقة الدراسة، وما عندي قياس إلها.'); return; }
      show({kind: 'cell', cell_id: p[0]});
      if (window.UMAP && UMAP.focusCell) UMAP.focusCell(p[0]);
    });
    if (window.ResizeObserver) new ResizeObserver(function () {
      if (!el('udMap').clientWidth) return; MAPD.invalidateSize(false);
      if (!booted) { booted = true; fit(); }
    }).observe(el('udMap'));
  }
  function cellLines(p) {
    var a = ['حرارة السطح: ' + ltr(f(p[3], 1)) + '°م'], g = GRID && GRID.at.get(p[0]);
    if (g !== undefined && GRID) {
      a.push('الأولوية: ' + (GRID.tier[g] === null ? 'غير محسوبة (ما في بيانات سكان)' : TIERS[GRID.tier[g]][1]));
      a.push('NDVI: ' + ltr(f(GRID.ndvi_pm[g] / 1000, 2)));
    }
    if (SCNCELLS) {
      var d = SCNCELLS.cells[p[0]];
      a.push(d === undefined ? 'السيناريو: ما تعدّلت' : 'فرق السيناريو: ' + ltr(signed(d, 2)) + '°م');
    }
    a.push('الخلية ' + p[0]); return a;
  }
  function cityBounds() {
    var b = [90, 180, -90, -180];
    CELLS.forEach(function (p) { b[0] = Math.min(b[0], p[2]); b[1] = Math.min(b[1], p[1]); b[2] = Math.max(b[2], p[2]); b[3] = Math.max(b[3], p[1]); });
    return [[b[0], b[1]], [b[2], b[3]]];
  }
  function fit() {
    if (!MAPD || !el('udMap').clientWidth) return;
    if (SHAPE && SHAPE.getBounds && SHAPE.getBounds().isValid()) MAPD.fitBounds(SHAPE.getBounds(), {padding: [26, 26], maxZoom: 15});
    else if (MARK) MAPD.setView(MARK.getLatLng(), Math.max(MAPD.getZoom(), 14));
    else MAPD.fitBounds(cityBounds(), {padding: [6, 6]});
  }
  var OUTLINE = {color: '#0b3a2c', weight: 3, fill: false, interactive: false};
  function outline() {
    if (SHAPE) { MAPD.removeLayer(SHAPE); SHAPE = null; }
    if (MARK) { MAPD.removeLayer(MARK); MARK = null; }
    var s = ST.scope, keys = [], my = seq;
    if (ST.compare) keys = ST.compare.filter(function (x) { return x.kind === 'place'; }).map(function (x) { return x.place_key; });
    else if (s.kind === 'place') keys = [s.place_key];
    if (keys.length && window.UMAP && UMAP.boundaries) {
      UMAP.boundaries().then(function (gj) {
        if (my !== seq) return;
        var fs = (gj.features || []).filter(function (x) { return keys.indexOf((x.properties || {}).place_key) >= 0; });
        if (fs.length) SHAPE = L_.geoJSON({type: 'FeatureCollection', features: fs}, {style: OUTLINE}).addTo(MAPD);
        fit();
      }).catch(function () {});
      return;
    }
    if (!ST.compare) {
      var g = s;
      if (s.kind === 'area' && window.UMAP && UMAP.selection) g = UMAP.selection() || s;
      if (g.kind === 'polygon' && g.ring) SHAPE = L_.polygon(g.ring.map(function (p) { return [p[1], p[0]]; }), OUTLINE).addTo(MAPD);
      else if (g.kind === 'radius') SHAPE = L_.circle([g.lat, g.lon], Object.assign({radius: g.radius_m}, OUTLINE)).addTo(MAPD);
      else if (s.kind === 'cell') {
        var p = BYID.get(s.cell_id);
        if (p) MARK = L_.circleMarker([p[2], p[1]], {radius: 9, color: '#0b3a2c', weight: 3, fill: false, interactive: false}).addTo(MAPD);
      }
    }
    fit();
  }
  function aerial(on) {
    if (!AERIAL) return;
    ST.sat = !!on; el('udSat').checked = ST.sat;
    MAPD.removeLayer(on ? STREET : AERIAL); (on ? AERIAL : STREET).addTo(MAPD).bringToBack();
    if (LAYER) LAYER.setOpacity(on ? 0.5 : 0.82);
    save();
  }
  function images() {
    if (IMGPTS) { MAPD.removeLayer(IMGPTS); IMGPTS = null; }
    if (!ST.imgs) return;
    IMGPTS = L_.layerGroup(CELLS.filter(function (p) { return p[6]; }).map(function (p) {
      return L_.circleMarker([p[2], p[1]], {radius: 3.5, color: '#fff', weight: 1, fillColor: '#257de0', fillOpacity: 1, interactive: false});
    })).addTo(MAPD);
  }
  function legend() {
    var h = el('udLegend'), m = METRICS[ST.metric]; h.textContent = '';
    h.appendChild(mk('b', null, m.ar + (m.unit ? ' (' + m.unit + ')' : '')));
    if (ST.metric === 'tier') {
      TIERS.forEach(function (t, i) { var r = mk('span', 'ud-key'), c = mk('i'); c.style.background = TIER_COL[i]; r.appendChild(c); r.appendChild(mk('span', null, t[1])); h.appendChild(r); });
      var n = mk('span', 'ud-key'), nc = mk('i'); nc.style.background = '#b9c0bb'; n.appendChild(nc); n.appendChild(mk('span', null, 'غير محسوبة')); h.appendChild(n);
    } else {
      var b = mk('div', 'ud-ramp'), lo, hi, cs = [], i;
      if (ST.metric === 'delta') {
        var sp = SCNCELLS ? SCNCELLS.span : 1; lo = '−' + f(sp, 1) + ' أبرد'; hi = '+' + f(sp, 1) + ' أسخن';
        for (i = 0; i <= 10; i++) cs.push(deltaCol(-sp + i * sp / 5, sp));
      } else {
        lo = f(m.dom[0], m.nd) + (ST.metric === 'ndvi' ? ' أو أقل' : ''); hi = f(m.dom[1], m.nd) + (ST.metric === 'ndvi' ? ' أو أكثر' : '');
        for (i = 0; i <= 10; i++) cs.push(ramp(m.stops, i / 10));
      }
      b.style.background = 'linear-gradient(to right,' + cs.join(',') + ')'; h.appendChild(b);
      var e = mk('div', 'ud-ends'); e.appendChild(mk('span', null, lo)); e.appendChild(mk('span', null, hi)); h.appendChild(e);
      if (ST.metric === 'delta') h.appendChild(mk('small', null, 'المناطق بدون لون ما انطبق عليها التدخّل.'));
    }
    h.appendChild(mk('small', null, srcLine(m.src)));
  }
  function setMetric(m) {
    if (!METRICS[m] || (m === 'delta' && !SCNCELLS)) m = 'lst';
    ST.metric = m; el('udMetric').value = m; legend(); if (LAYER) LAYER.redraw(); save();
  }

  /* ------------------------------------------------------------------ cards */
  function card(label, value, unit, sub) {
    var c = mk('div', 'ud-card'); c.appendChild(mk('span', 'l', label));
    var v = mk('span', 'v'); v.appendChild(mk('bdi', null, value)); if (unit) v.appendChild(mk('small', null, ' ' + unit)); c.appendChild(v);
    if (sub) c.appendChild(mk('span', 's', sub)); return c;
  }
  function dv(v, base, nd, unit) { // difference from the city, in words
    if (v === null || base === null || v === undefined) return '';
    var d = v - base; if (Math.abs(d) < Math.pow(10, -nd) / 2) return 'مثل متوسط عمّان';
    return (d > 0 ? 'أعلى' : 'أقل') + ' من متوسط عمّان بـ ' + ltr(f(Math.abs(d), nd)) + unit;
  }
  function cards() {
    var h = el('udCards'), c = CUR.cards, city = CUR.scope.kind === 'city', cc = CITY.cards; h.textContent = '';
    if (ST.compare) {                  // one pair of cards per compared area, never the city's numbers
      CMP.items.forEach(function (x) {
        var k = x.cards, n = x.scope.label_ar;
        h.appendChild(card('حرارة السطح: ' + n, f(k.mean_lst_c, 1), '°م', dv(k.mean_lst_c, cc.mean_lst_c, 1, '°م')));
        h.appendChild(card('أولوية مرتفعة أو حرجة: ' + n, k.high_priority_pct === null ? 'غير متوفر' : f(k.high_priority_pct, 1),
          k.high_priority_pct === null ? '' : '%', 'من ' + ltr(f(k.hpi_area_km2 || 0, 1)) + ' كم² إلها مؤشر أولوية'));
      });
      return;
    }
    if (CUR.scope.kind === 'cell') {
      var p = BYID.get(CUR.scope.cell_id), g = GRID && GRID.at.get(CUR.scope.cell_id);
      h.appendChild(card('حرارة سطح الأرض', f(c.mean_lst_c, 1), '°م', dv(c.mean_lst_c, cc.mean_lst_c, 1, '°م')));
      h.appendChild(card('أولوية الخلية', p[4] === null ? 'غير محسوبة' : f(p[4], 1), p[4] === null ? '' : 'من 100',
        p[4] === null ? 'ما في بيانات سكان لهاي الخلية' : (g !== undefined && GRID.tier[g] !== null ? 'فئة ' + TIERS[GRID.tier[g]][1] : '')));
      h.appendChild(card('مؤشر النبات NDVI', f(c.ndvi_mean, 2), '', dv(c.ndvi_mean, cc.ndvi_mean, 2, '')));
      h.appendChild(card('غطاء الأشجار', f(CUR.landcover.tree_pct, 1), '%', 'ESA WorldCover لعام 2021'));
      h.appendChild(card('نسبة البناء', f(CUR.landcover.built_pct, 1), '%', 'ESA WorldCover لعام 2021'));
      h.appendChild(card('مساحة الخلية', '0.01', 'كم²', 'مربع 100 × 100 م'));
      return;
    }
    h.appendChild(card('متوسط حرارة السطح', f(c.mean_lst_c, 1), '°م', city ? 'كل خلايا الدراسة' : dv(c.mean_lst_c, cc.mean_lst_c, 1, '°م')));
    h.appendChild(card('أعلى حرارة', f(c.max_lst_c, 1), '°م', 'الخلية ' + c.hottest_cell));
    h.appendChild(card('أقل حرارة', f(c.min_lst_c, 1), '°م', 'الخلية ' + c.coolest_cell));
    h.appendChild(card('مساحة أولويتها مرتفعة أو حرجة', c.high_priority_pct === null ? 'غير متوفر' : f(c.high_priority_pct, 1), c.high_priority_pct === null ? '' : '%',
      city ? 'الفئات مقسومة حسب ترتيب الخلايا، فهاي النسبة ثابتة للمدينة'
        : c.hpi_area_km2 ? 'من ' + ltr(f(c.hpi_area_km2, 1)) + ' كم² إلها مؤشر أولوية' : ''));
    h.appendChild(card('المساحة المغطّاة بالبيانات', f(c.valid_area_km2, c.valid_area_km2 < 10 ? 2 : 1), 'كم²', 'مساحة فيها قياس حرارة'));
    h.appendChild(card('عدد الخلايا', f(c.n_cells, 0), '', city ? 'كل خلية 100 × 100 م' : 'منها خلايا جزء منها فقط داخل الحدود'));
    h.appendChild(card('مؤشر النبات NDVI', f(c.ndvi_mean, 2), '', city ? 'كل ما زاد الرقم زاد النبات' : dv(c.ndvi_mean, cc.ndvi_mean, 2, '')));
    h.appendChild(card('غطاء الأشجار', f(c.tree_pct, 1), '%', 'ESA WorldCover لعام 2021'));
  }
  function coverageNote(cov) {
    var h = el('udCov'); h.textContent = ''; h.hidden = true;
    if (!cov || !(cov.missing_pct > 0.5)) return;
    h.hidden = false;
    h.appendChild(mk('b', null, 'البيانات بتغطي ' + ltr(f(cov.data_coverage_pct, 1) + '%') + ' من هاي المنطقة. '));
    h.appendChild(document.createTextNode('الأرقام محسوبة على ' + ltr(f(cov.valid_observation_km2, 2)) + ' كم² من أصل '
      + ltr(f(cov.selected_km2, 2)) + ' كم²، وباقي المساحة ما إلها قياسات.'));
  }

  /* ------------------------------------------------------------------ charts */
  function chart(id, title, sub, src) {
    if (ST.compare && id !== 'udCmp') title += '، كل عمّان';
    var h = el(id); h.textContent = ''; h.appendChild(mk('h4', null, title)); if (sub) h.appendChild(mk('p', 'sub', sub));
    var body = mk('div', 'body'); h.appendChild(body);
    if (src) h.appendChild(mk('p', 'src', src)); return body;
  }
  function table(h, head, rows) {
    var d = mk('details', 'ud-tbl'); d.appendChild(mk('summary', null, 'عرض الأرقام بجدول'));
    var w = mk('div', 'scroll'), t = mk('table'), r = mk('tr');
    head.forEach(function (x) { var c = mk('th', null, x); c.scope = 'col'; r.appendChild(c); }); t.appendChild(r);
    rows.forEach(function (x) { var q = mk('tr'); x.forEach(function (y) { q.appendChild(mk('td', null, y)); }); t.appendChild(q); });
    w.appendChild(t); d.appendChild(w); h.appendChild(d);
  }
  function legendRow(h, items) {
    var l = mk('div', 'ud-leg'); items.forEach(function (x) { var s = mk('span'), i = mk('i', x[2] || ''); i.style.setProperty('--c', x[1]); s.appendChild(i); s.appendChild(mk('span', null, x[0])); l.appendChild(s); });
    h.appendChild(l);
  }
  var W = 420;

  function histogram() {
    var cell = CUR.scope.kind === 'cell', city = CUR.scope.kind === 'city';
    var h = chart('udHist', 'توزيع حرارة السطح', cell ? 'وين بتقع الخلية المختارة بين كل خلايا عمّان' : 'نسبة المساحة عند كل درجة حرارة', srcLine('lst'));
    var A = CUR.histogram.share_pct, B = CITY.histogram.share_pct, E = CITY.histogram.edges_c, a = 0, b = B.length - 1;
    while (a < b && !A[a] && !B[a]) a++; while (b > a && !A[b] && !B[b]) b--;
    var mx = 0, i; for (i = a; i <= b; i++) mx = Math.max(mx, cell ? 0 : A[i], B[i]);
    var H = 190, l = 34, r = 8, t = 10, bt = 34, n = b - a + 1, bw = (W - l - r) / n, st = mx > 24 ? 10 : mx > 10 ? 5 : 2;
    var y = function (v) { return t + (H - t - bt) * (1 - v / (mx * 1.06)); };
    var s = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'توزيع حرارة السطح'});
    for (i = 0; i <= mx; i += st) { s.appendChild(sv('line', {x1: l, x2: W - r, y1: y(i), y2: y(i), class: i ? 'g' : 'ax'})); s.appendChild(sv('text', {x: l - 5, y: y(i) + 3, class: 'tk e'}, i + '%')); }
    for (i = a; i <= b; i++) {
      var x = l + (i - a) * bw, v = (cell || city) ? B[i] : A[i], w = Math.min(24, bw - 2);
      if (v > 0) s.appendChild(sv('rect', {x: x + (bw - w) / 2, y: y(v), width: w, height: Math.max(1, y(0) - y(v)), rx: Math.min(3, w / 3), class: cell ? 'ref' : 's1'}));
      if ((i - a) % 3 === 0) s.appendChild(sv('text', {x: x, y: H - bt + 14, class: 'tk m'}, E[i]));
      var hit = sv('rect', {x: x, y: t, width: bw, height: H - t - bt, class: 'hit'});
      hover(hit, ['من ' + ltr(E[i]) + ' إلى ' + ltr(E[i + 1]) + '°م'].concat(city || cell ? [ltr(f(B[i], 1) + '%') + ' من مساحة عمّان'] : [ltr(f(A[i], 1) + '%') + ' من المنطقة', ltr(f(B[i], 1) + '%') + ' من عمّان'])); s.appendChild(hit);
    }
    if (!city && !cell) {                       // the city's shape as a line over the bars
      var d = ''; for (i = a; i <= b; i++) d += (i === a ? 'M' : 'L') + (l + (i - a) * bw) + ' ' + y(B[i]) + 'H' + (l + (i - a + 1) * bw);
      s.appendChild(sv('path', {d: d, class: 'cityline'}));
    }
    var mark = cell ? CUR.cards.mean_lst_c : null;
    if (mark !== null) {
      var mxp = l + (mark - E[a]) * bw; s.appendChild(sv('line', {x1: mxp, x2: mxp, y1: t, y2: y(0), class: 'mk'}));
      s.appendChild(sv('text', {x: mxp + (mxp > W * .7 ? -6 : 6), y: t + 10, class: 'lb ' + (mxp > W * .7 ? 'e' : '')}, f(mark, 1) + '°'));
    }
    s.appendChild(sv('text', {x: l + (W - l - r) / 2, y: H - 4, class: 'tk m'}, 'حرارة سطح الأرض (°م)'));
    h.appendChild(s);
    if (!city) legendRow(h, cell ? [['كل عمّان', 'var(--ud-ref)'], ['الخلية المختارة', 'var(--ud-ink)', 'line']] : [[CUR.scope.label_ar, 'var(--ud-1)'], ['كل عمّان', 'var(--ud-ink)', 'line']]);
    var rows = []; for (i = a; i <= b; i++) rows.push([E[i] + '–' + E[i + 1], f(A[i], 2) + '%', f(B[i], 2) + '%']);
    table(h, ['°م', city ? 'عمّان' : CUR.scope.label_ar, 'عمّان كاملة'], rows);
  }

  function tiers() {
    var cell = CUR.scope.kind === 'cell', D = cell ? CITY : CUR, city = D === CITY;
    var h = chart('udTiers', 'فئات الأولوية الحرارية', cell ? 'نسب كل عمّان، لأن الخلية الواحدة إلها فئة واحدة' : 'نسبة المساحة بكل فئة من مؤشر HPI', srcLine('hpi') + '. مؤشر بحثي لترتيب الأولويات، مش قياس صحي.');
    if (!D.cards.hpi_area_km2) { h.appendChild(mk('p', 'empty', 'ما في مؤشر أولوية محسوب لهاي المنطقة.')); return; }
    var mx = Math.max.apply(null, D.tiers.concat(city ? [] : CITY.tiers).map(function (x) { return x.share_pct; }).concat([1]));
    D.tiers.forEach(function (x, i) {
      var r = mk('div', 'ud-row'); r.appendChild(mk('span', 'n', TIERS[i][1]));
      var b = mk('span', 'b'), q = mk('i'); q.style.width = (100 * x.share_pct / mx) + '%'; q.style.background = TIER_COL[i]; b.appendChild(q);
      if (!city) { var m = mk('u'); m.style.insetInlineStart = (100 * CITY.tiers[i].share_pct / mx) + '%'; b.appendChild(m); }
      r.appendChild(b); r.appendChild(mk('bdi', 'x', f(x.share_pct, 1) + '%'));
      hover(r, ['أولوية ' + TIERS[i][1], ltr(f(x.area_km2, 2)) + ' كم²، يعني ' + ltr(f(x.share_pct, 1) + '%')].concat(city ? [] : ['بكل عمّان: ' + ltr(f(CITY.tiers[i].share_pct, 1) + '%')])); h.appendChild(r);
    });
    if (!city) legendRow(h, [['الخط العمودي: نسبة كل عمّان', 'var(--ud-ink)', 'line']]);
  }

  function land() {
    var c = CUR.landcover, h = chart('udLand', 'الغطاء الأرضي', 'نسبة كل نوع من المساحة. كل نوع محسوب لحاله، ومجموعهم مش بالضرورة 100%', srcLine('landcover'));
    [['مباني وطرق', 'built_pct'], ['أشجار', 'tree_pct'], ['أرض جرداء', 'bare_pct']].forEach(function (x) {
      var r = mk('div', 'ud-row'); r.appendChild(mk('span', 'n', x[0]));
      var b = mk('span', 'b'), q = mk('i'), city = CUR.scope.kind === 'city'; q.style.width = Math.min(100, c[x[1]] || 0) + '%'; q.style.background = 'var(--ud-1)'; b.appendChild(q);
      if (!city) { var m = mk('u'); m.style.insetInlineStart = CITY.landcover[x[1]] + '%'; b.appendChild(m); }
      r.appendChild(b); r.appendChild(mk('bdi', 'x', f(c[x[1]], 1) + '%'));
      hover(r, [x[0], ltr(f(c[x[1]], 1) + '%') + ' من المساحة'].concat(city ? [] : ['بكل عمّان: ' + ltr(f(CITY.landcover[x[1]], 1) + '%')])); h.appendChild(r);
    });
    if (CUR.scope.kind !== 'city') legendRow(h, [['الخط العمودي: نسبة كل عمّان', 'var(--ud-ink)', 'line']]);
  }

  function scatter() {
    var cell = CUR.scope.kind === 'cell', D = cell ? CITY : CUR, S = D.scatter;
    var h = chart('udScat', 'الحرارة مقابل النبات', S.sampled ? 'عيّنة منتظمة من ' + f(S.points.length, 0) + ' خلية من أصل ' + f(S.n_cells, 0) : 'كل خلية بنقطة (' + f(S.n_cells, 0) + ')', srcLine('ndvi'));
    if (S.points.length < 2) { h.appendChild(mk('p', 'empty', 'ما في خلايا كفاية للرسم.')); return; }
    var X = S.points.map(function (p) { return p[0]; }), x0 = Math.floor(Math.min.apply(null, X) * 20) / 20, x1 = Math.ceil(Math.max.apply(null, X) * 20) / 20, y0 = 35, y1 = 54;
    var H = 220, l = 34, r = 10, t = 8, bt = 34, x = function (v) { return l + (W - l - r) * (v - x0) / (x1 - x0); }, y = function (v) { return t + (H - t - bt) * (1 - (v - y0) / (y1 - y0)); };
    var s = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'حرارة السطح مقابل مؤشر النبات'}), i;
    for (i = 35; i <= 54; i += 5) { s.appendChild(sv('line', {x1: l, x2: W - r, y1: y(i), y2: y(i), class: i === 35 ? 'ax' : 'g'})); s.appendChild(sv('text', {x: l - 5, y: y(i) + 3, class: 'tk e'}, i + '°')); }
    var sx = (x1 - x0) > 0.35 ? 0.1 : 0.05; for (i = Math.ceil(x0 / sx - 1e-9) * sx; i <= x1 + 1e-9; i += sx) s.appendChild(sv('text', {x: x(i), y: H - bt + 14, class: 'tk m'}, i.toFixed(2)));
    var gg = sv('g', {class: 'dots'}); S.points.forEach(function (p) { gg.appendChild(sv('circle', {cx: x(p[0]).toFixed(1), cy: y(p[1]).toFixed(1), r: 2.6})); }); s.appendChild(gg);
    if (cell) s.appendChild(sv('circle', {cx: x(CUR.cards.ndvi_mean), cy: y(CUR.cards.mean_lst_c), r: 6, class: 'pick'}));
    s.appendChild(sv('text', {x: l + (W - l - r) / 2, y: H - 4, class: 'tk m'}, 'مؤشر النبات NDVI'));
    s.addEventListener('pointermove', function (e) {
      var b = s.getBoundingClientRect(), px = (e.clientX - b.left) * W / b.width, py = (e.clientY - b.top) * H / b.height, q = null, bd = 144;
      S.points.forEach(function (p) { var d = Math.pow(x(p[0]) - px, 2) + Math.pow(y(p[1]) - py, 2); if (d < bd) { bd = d; q = p; } });
      if (q) tip(e, ['حرارة السطح: ' + ltr(f(q[1], 1)) + '°م', 'NDVI: ' + ltr(f(q[0], 2)), 'الخلية ' + q[2]]); else tip(null, null);
    });
    s.addEventListener('pointerleave', function () { tip(null, null); });
    s.addEventListener('click', function (e) {
      var b = s.getBoundingClientRect(), px = (e.clientX - b.left) * W / b.width, py = (e.clientY - b.top) * H / b.height, q = null, bd = 144;
      S.points.forEach(function (p) { var d = Math.pow(x(p[0]) - px, 2) + Math.pow(y(p[1]) - py, 2); if (d < bd) { bd = d; q = p; } });
      if (q) { show({kind: 'cell', cell_id: q[2]}); if (window.UMAP && UMAP.focusCell) UMAP.focusCell(q[2]); }
    });
    h.appendChild(s);
    if (S.pearson_r !== null) h.appendChild(mk('p', 'read', 'معامل الارتباط ' + ltr('r = ' + signed(S.pearson_r, 2)) + ' على كل الخلايا (' + f(S.n_cells, 0) + '). هاد ارتباط، ما بيثبت إن النبات هو السبب.'));
  }

  function ranking() {
    var hpi = ST.rank !== 'lst', h = el('udRankBody'); h.textContent = '';
    if (!RANK) return;
    var rows = RANK.ranked, mx = Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([0.001])), lst = ST.rank === 'lst', lo = 36, hi = 52;
    var t = mk('table', 'ud-rank'), hd = mk('tr');
    ['', '#', 'المنطقة', ST.rank === 'lst' ? 'متوسط الحرارة' : ST.rank === 'hpi' ? 'متوسط HPI' : 'أولوية مرتفعة أو حرجة', 'كم²', 'التغطية'].forEach(function (x) { var c = mk('th', null, x); c.scope = 'col'; hd.appendChild(c); }); t.appendChild(hd);
    var sel = ST.compare ? ST.compare.map(function (x) { return x.place_key; }) : [ST.scope.place_key];
    rows.forEach(function (r, i) {
      var q = mk('tr'), on = sel.indexOf(r.key) >= 0; if (on) q.className = 'on';
      var ck = mk('input'); ck.type = 'checkbox'; ck.checked = !!ST.compare && on; ck.value = r.key;
      ck.setAttribute('aria-label', 'أضف ' + r.name_ar + ' للمقارنة'); ck.onchange = picked;
      var c0 = mk('td'); c0.appendChild(ck); q.appendChild(c0); q.appendChild(mk('td', null, i + 1));
      var n = mk('td'), b = mk('button', 'ud-link', r.name_ar); b.type = 'button';
      b.onclick = function () { show({kind: 'place', place_key: r.key}); if (window.UMAP && UMAP.showPlaces) UMAP.showPlaces([r.key]); }; n.appendChild(b); q.appendChild(n);
      var v = mk('td', 'ud-val'), bb = mk('span', lst ? 'trk' : 'fil'), dd = mk('i');      // a temperature has no meaningful zero: a dot on a scale, not a bar
      if (lst) dd.style.insetInlineStart = Math.max(0, Math.min(100, 100 * (r.value - lo) / (hi - lo))) + '%'; else dd.style.width = (100 * r.value / mx) + '%';
      bb.appendChild(dd); v.appendChild(bb);
      v.appendChild(mk('bdi', null, f(r.value, 1) + (ST.rank === 'lst' ? '°' : ST.rank === 'hpi' ? '' : '%'))); q.appendChild(v);
      q.appendChild(mk('td', null, f(r.area_km2, 1))); q.appendChild(mk('td', (r.coverage_pct !== null && r.coverage_pct < 50) ? 'low' : '', r.coverage_pct === null ? '—' : f(r.coverage_pct, 0) + '%')); t.appendChild(q);
    });
    h.appendChild(t); picked();
    var low = rows.filter(function (r) { return r.coverage_pct !== null && r.coverage_pct < 50; }).length;
    if (low) h.appendChild(mk('p', 'read', f(low, 0) + ' من المناطق أقل من نصف مساحتها داخل الدراسة، فمتوسطها بيمثّل الجزء المغطّى بس.'));
    if (RANK.excluded_small && RANK.excluded_small.length) h.appendChild(mk('p', 'read', 'ما دخل بالترتيب ' + RANK.excluded_small.length + ' وحدات مساحتها داخل الدراسة أقل من ' + RANK.min_area_km2 + ' كم².'));
  }
  function picked() {                  // 2-4 ticked rows can be compared
    var k = Array.prototype.map.call(el('udRankBody').querySelectorAll('input:checked'), function (x) { return x.value; }), b = el('udGo');
    b.disabled = k.length < 2 || k.length > 4;
    b.textContent = k.length > 4 ? 'أربع مناطق كحد أقصى' : 'قارن المختار' + (k.length ? ' (' + k.length + ')' : '');
    b.onclick = function () {
      show(null, {compare: k.map(function (x) { return {kind: 'place', place_key: x}; })}).then(function () { el('udCmp').scrollIntoView({behavior: 'smooth', block: 'center'}); });
      if (window.UMAP && UMAP.showPlaces) UMAP.showPlaces(k);
    };
  }
  function loadRank() {
    var want = ST.level + '|' + ST.rank;
    el('udLevel').value = ST.level; el('udRankBy').value = ST.rank;
    fetch('/api/analytics/ranking?level=' + ST.level + '&metric=' + ST.rank).then(function (r) { return r.json(); }).then(function (j) {
      if (want !== ST.level + '|' + ST.rank || j.status !== 'OK') return; RANK = j; ranking();
    }).catch(function () { el('udRankBody').textContent = 'تعذّر تحميل الترتيب.'; });
  }

  function compareChart() {            // min - mean - max per area on one shared axis
    var items = CMP ? CMP.items : (CUR.scope.kind === 'city' || CUR.scope.kind === 'cell') ? null : [CUR, CITY];
    var sec = el('udCmp'); sec.hidden = !items; if (!items) return;
    var h = chart('udCmp', CMP ? 'مقارنة المناطق المختارة' : 'المنطقة مقارنة بكل عمّان', 'الخط من أقل لأعلى حرارة، والنقطة هي المتوسط', srcLine('lst'));
    var rh = 34, l = 118, r = 14, H = 20 + items.length * rh + 22, x = function (v) { return l + (W - l - r) * (v - 35) / 19; };
    var s = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'مقارنة الحرارة بين المناطق'}), i;
    for (i = 35; i <= 54; i += 5) { s.appendChild(sv('line', {x1: x(i), x2: x(i), y1: 10, y2: H - 22, class: 'g'})); s.appendChild(sv('text', {x: x(i), y: H - 7, class: 'tk m'}, i + '°')); }
    items.forEach(function (it, k) {
      var y = 26 + k * rh, c = it.cards, nm = it.scope.label_ar;
      s.appendChild(sv('text', {x: l - 10, y: y + 4, class: 'lb e'}, nm.length > 17 ? nm.slice(0, 16) + '…' : nm));
      s.appendChild(sv('line', {x1: x(c.min_lst_c), x2: x(c.max_lst_c), y1: y, y2: y, class: 'rng'}));
      s.appendChild(sv('circle', {cx: x(c.mean_lst_c), cy: y, r: 6, class: it === CITY ? 'dotc' : 'dot'}));
      s.appendChild(sv('text', {x: x(c.mean_lst_c), y: y - 10, class: 'lb m'}, f(c.mean_lst_c, 1) + '°'));
      var hit = sv('rect', {x: 0, y: y - 16, width: W, height: rh, class: 'hit'});
      hover(hit, [nm, 'المتوسط ' + ltr(f(c.mean_lst_c, 2)) + '°م', 'من ' + ltr(f(c.min_lst_c, 1)) + ' إلى ' + ltr(f(c.max_lst_c, 1)) + '°م', 'أولوية مرتفعة أو حرجة: ' + (c.high_priority_pct === null ? 'غير متوفر' : ltr(f(c.high_priority_pct, 1) + '%'))]); s.appendChild(hit);
    });
    h.appendChild(s);
    if (CMP && items.length === 2) {
      var a = items[0], b = items[1], d = a.cards.mean_lst_c - b.cards.mean_lst_c, hot = d >= 0 ? a : b, cold = d >= 0 ? b : a;
      h.appendChild(mk('p', 'read', Math.abs(d) < 0.005 ? 'متوسط الحرارة متساوي.' : '«' + hot.scope.label_ar + '» أسخن من «' + cold.scope.label_ar + '» بـ ' + ltr(f(Math.abs(d), 2)) + '°م بالمتوسط.'));
    }
    table(h, ['المنطقة', 'المتوسط °م', 'الأقل', 'الأعلى', 'أولوية مرتفعة أو حرجة', 'كم²', 'التغطية'], items.map(function (it) {
      var c = it.cards; return [it.scope.label_ar, f(c.mean_lst_c, 2), f(c.min_lst_c, 1), f(c.max_lst_c, 1), c.high_priority_pct === null ? 'غير متوفر' : f(c.high_priority_pct, 1) + '%', f(c.valid_area_km2, 2), it.coverage ? f(it.coverage.data_coverage_pct, 1) + '%' : '100%'];
    }));
  }

  /* ------------------------------------------------------------------ before / after */
  var TYPE_AR = {trees: 'زيادة التشجير', 'cool-roofs': 'أسطح عاكسة', pavement: 'أرصفة فاتحة'};
  function scenarioBox() {
    var h = el('udScnBody'); h.textContent = '';
    if (!SCN) { h.appendChild(mk('p', 'empty', 'اختار نوع التدخّل وقيمته، وبعدين «احسب». النتيجة بتنحسب للمنطقة الظاهرة باللوحة.')); return; }
    if (SCN.loading) { h.appendChild(mk('p', 'empty', 'جارِ حساب السيناريو…')); return; }
    if (SCN.status !== 'OK') { h.appendChild(mk('p', 'empty', SCN.reason_ar || 'ما قدرت أحسب هاد السيناريو.')); return; }
    var r = SCN.result;
    h.appendChild(mk('p', 'ttl', TYPE_AR[SCN.type] + ' ' + ltr('+' + f(SCN.pp, SCN.pp % 1 ? 1 : 0)) + ' نقاط مئوية — ' + SCN.scope.label_ar));
    if (!(r.area_modified_km2 > 0)) { h.appendChild(mk('p', 'empty', 'ما في مساحة مؤهّلة لهاد التدخّل هون، فما في تغيير.')); return; }
    var rows = [['الجزء اللي تعدّل', r.mean_predicted_baseline_lst_c, r.mean_simulated_lst_c, r.mean_simulated_change_over_treated_c, r.area_modified_km2],
      ['كل المنطقة المغطّاة', r.mean_predicted_baseline_over_area_c, r.mean_predicted_baseline_over_area_c + r.mean_simulated_change_over_area_c, r.mean_simulated_change_over_area_c, r.area_valid_km2]];
    var v = []; rows.forEach(function (q) { v.push(q[1], q[2]); });
    var a = Math.min.apply(null, v), b = Math.max.apply(null, v), pad = Math.max(0.15, (b - a) * .25); a -= pad; b += pad;
    var l = 118, rr = 16, H = 122, x = function (z) { return l + (W - l - rr) * (z - a) / (b - a); }, s = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'قبل وبعد التدخّل'}), st = (b - a) > 2 ? 1 : (b - a) > 0.8 ? 0.5 : 0.2, i;
    for (i = Math.ceil(a / st) * st; i <= b; i += st) { s.appendChild(sv('line', {x1: x(i), x2: x(i), y1: 8, y2: H - 22, class: 'g'})); s.appendChild(sv('text', {x: x(i), y: H - 7, class: 'tk m'}, i.toFixed(1) + '°')); }
    rows.forEach(function (q, k) {
      var y = 34 + k * 42; s.appendChild(sv('text', {x: l - 10, y: y + 4, class: 'lb e'}, q[0]));
      s.appendChild(sv('line', {x1: x(q[1]), x2: x(q[2]), y1: y, y2: y, class: 'dmb'}));
      s.appendChild(sv('circle', {cx: x(q[1]), cy: y, r: 6, class: 'bf'})); s.appendChild(sv('circle', {cx: x(q[2]), cy: y, r: 6, class: 'dot'}));
      s.appendChild(sv('text', {x: (x(q[1]) + x(q[2])) / 2, y: y - 12, class: 'lb m'}, signed(q[3], Math.abs(q[3]) < 0.1 ? 3 : 2) + '°'));
      var hit = sv('rect', {x: 0, y: y - 20, width: W, height: 40, class: 'hit'});
      hover(hit, [q[0] + ' (' + ltr(f(q[4], 2)) + ' كم²)', 'قبل: ' + ltr(f(q[1], 2)) + '°م', 'بعد: ' + ltr(f(q[2], 2)) + '°م', 'الفرق: ' + ltr(signed(q[3], 3)) + '°م']); s.appendChild(hit);
    });
    h.appendChild(s); legendRow(h, [['قبل (أساس النموذج)', 'var(--ud-ref2)'], ['بعد (محاكاة)', 'var(--ud-1)']]);
    var g = mk('div', 'ud-mini');
    [['المساحة اللي تعدّلت', f(r.area_modified_km2, 2) + ' كم²', ltr(f(r.modified_area_pct, 1) + '%') + ' من مساحة المنطقة'],
     ['أكبر تبريد', r.max_cooling_c < 0 ? signed(r.max_cooling_c, 2) + '°م' : 'ما في', 'بخلية واحدة'],
     ['أكبر زيادة حرارة', r.max_warming_c > 0 ? signed(r.max_warming_c, 2) + '°م' : 'ما في', r.area_warming_km2 > 0 ? 'النموذج توقّع زيادة على ' + ltr(f(r.area_warming_km2, 2)) + ' كم²' : '']].forEach(function (z) {
      var c = mk('div'); c.appendChild(mk('span', null, z[0])); c.appendChild(mk('bdi', null, z[1])); if (z[2]) c.appendChild(mk('small', null, z[2])); g.appendChild(c); });
    h.appendChild(g);
    h.appendChild(mk('p', 'read', 'محاكاة من نموذج إحصائي، مش قياس ولا وعد بنتيجة. الفرق = المحاكاة ناقص أساس النموذج.' + (SCN.type === 'pavement' ? ' سيناريو الأرصفة استكشافي.' : '')));
    var bt = mk('button', 'ud-btn', 'اعرضه على الخريطة الرئيسية'); bt.type = 'button';
    bt.onclick = function () { if (window.UMAP && UMAP.scenario) { UMAP.scenario({type: SCN.type, pp: SCN.pp, place: SCN.scope.place_key || SCN.scope.area_id || null}); el('lmapPanel').scrollIntoView({behavior: 'smooth'}); } };
    h.appendChild(bt);
  }
  function runScenario(type, pp, quiet) {
    var my = seq; pp = Number(pp); el('udType').value = type; el('udPP').value = pp;
    ST.scenario = {type: type, pp: pp}; SCN = {loading: true}; scenarioBox();
    return Promise.all([post('/api/analytics/scenario', {scope: ST.scope, type: type, pp: pp}),
      fetch('/api/analytics/scenario_cells?type=' + encodeURIComponent(type) + '&pp=' + pp).then(function (r) { return r.json(); })])
      .then(function (z) {
        if (my !== seq) return; SCN = z[0]; if (!SCN.status) SCN = {status: 'ERROR'};
        if (SCN.status !== 'OK') ST.scenario = null;
        SCNCELLS = null;
        if (z[1].status === 'OK' && SCN.status === 'OK') {
          var m = 0; for (var k in z[1].cells) m = Math.max(m, Math.abs(z[1].cells[k]));
          SCNCELLS = {cells: z[1].cells, span: Math.max(0.5, Math.min(1.5, m))};
        }
        el('udMetric').querySelector('[value=delta]').disabled = !SCNCELLS;
        scenarioBox(); if (!quiet || ST.metric === 'delta') setMetric(SCNCELLS ? 'delta' : 'lst'); save();
      }).catch(function () { if (my === seq) { SCN = {status: 'ERROR', reason_ar: 'تعذّر الاتصال بالخادم.'}; ST.scenario = null; scenarioBox(); } });
  }
  function dropScenario() {
    ST.scenario = null; SCN = null; SCNCELLS = null; el('udMetric').querySelector('[value=delta]').disabled = true;
    if (ST.metric === 'delta') setMetric('lst'); scenarioBox();
  }

  /* ------------------------------------------------------------------ imagery line for a cell */
  function cellImagery(cid) {
    var h = el('udImg'); h.hidden = true; h.textContent = ''; var my = seq;
    if (!cid) return;
    fetch('/api/cell/identify?cell_id=' + cid).then(function (r) { return r.json(); }).then(function (d) {
      if (my !== seq || d.status !== 'OK') return; h.hidden = false;
      var im = d.imagery || {}, research = BYID.get(cid)[6];
      h.appendChild(mk('b', null, 'صور الخلية: '));
      h.appendChild(document.createTextNode(research ? 'ضمن مجموعة الصور البحثية (500 صورة سنتينل-2).'
        : im.available ? 'مش من مجموعة الصور البحثية، بس صورتها من سنتينل-2 متاحة عند الطلب.'
        : im.available === false ? 'ما في صورة سنتينل-2 إلها عندنا حالياً.' : 'ما قدرت أتحقق من توفّر الصورة حالياً.'));
      if (im.available) {
        var b = mk('button', 'ud-link', 'اعرض الصورة'); b.type = 'button';
        b.onclick = function () { if (window.UMAP && UMAP.toChat) UMAP.toChat('ورجيني صورة الخلية ' + cid); }; h.appendChild(document.createTextNode(' ')); h.appendChild(b);
      }
    }).catch(function () {});
  }

  /* ------------------------------------------------------------------ showing a scope */
  function note(t) { var n = el('udNote'); n.textContent = t || ''; n.hidden = !t; }
  function busy(on) { el('udash').classList.toggle('busy', on); }
  function title() {
    var t, k;
    if (ST.compare) { t = CMP.items.map(function (x) { return x.scope.label_ar; }).join(' و'); k = 'مقارنة'; }
    else { t = CUR.scope.label_ar; k = {city: 'كل المدينة', place: 'منطقة مختارة', area: 'منطقة مرسومة', cell: 'خلية واحدة'}[CUR.scope.kind]; }
    el('udScope').textContent = t; el('udKind').textContent = k;
    el('udCity').hidden = !ST.compare && CUR.scope.kind === 'city';
  }
  function render() { title(); cards(); coverageNote(ST.compare ? null : CUR.coverage); histogram(); tiers(); land(); scatter(); compareChart(); ranking(); scenarioBox(); outline();
    cellImagery(!ST.compare && CUR.scope.kind === 'cell' ? CUR.scope.cell_id : null); }

  function show(scope, extra) {
    if (!MAPD || !CITY) { PENDING = [scope, extra]; return Promise.resolve(); }
    extra = extra || {};
    // a drawn area is kept as its geometry, so a refresh can compute it again
    if (scope && scope.kind === 'place' && String(scope.place_key).indexOf('area:') === 0) scope = {kind: 'area', area_id: scope.place_key};
    if (scope && scope.kind === 'area' && window.UMAP && UMAP.selection && UMAP.selection()) scope = UMAP.selection();
    var my = ++seq; note(''); busy(true);
    var cmp = extra.compare && extra.compare.length >= 2 ? extra.compare.slice(0, 4) : null, prev = ST.scenario;
    var job = cmp ? post('/api/analytics/compare', {scopes: cmp}) : (!scope || scope.kind === 'city') ? Promise.resolve(CITY) : post('/api/analytics/summary', {scope: scope});
    return job.then(function (j) {
      if (my !== seq) return; busy(false);
      if (!j || j.status !== 'OK') { note((j && j.reason_ar) || 'ما قدرت أحسب أرقام هاي المنطقة.'); return; }
      if (cmp) { CMP = j; ST.compare = cmp; ST.scope = {kind: 'city'}; CUR = CITY; }
      else { CMP = null; ST.compare = null; CUR = j; ST.scope = scope || {kind: 'city'}; }
      if (extra.scenario) { render(); return runScenario(extra.scenario.type, extra.scenario.pp, false); }
      if (prev && !cmp) { render(); return runScenario(prev.type, prev.pp, true); }     // same intervention, new area
      if (cmp) dropScenario();
      render(); save();
    }).catch(function (e) { if (my === seq) { busy(false); console.error(e); note('تعذّر الاتصال بالخادم. جرّب مرة تانية.'); } });
  }
  var PENDING = null;

  /* ------------------------------------------------------------------ the page skeleton */
  function skeleton(root) {
    root.innerHTML =
      '<div class="ud-head"><div><h2>لوحة التحليل الحراري لمدينة عمّان</h2><small lang="en" dir="ltr">Urban Heat Analytics Dashboard</small></div>'
      + '<div class="ud-scope"><span id="udKind"></span><b id="udScope">جارِ التحميل…</b><button type="button" id="udCity" class="ud-btn" hidden>عرض مدينة عمّان كاملة</button></div></div>'
      + '<p id="udNote" class="ud-note" role="status" hidden></p><p id="udCov" class="ud-cov" hidden></p>'
      + '<div class="ud-main"><div class="ud-mapbox" id="udMapBox"><div class="ud-tools">'
      + '<label>الطبقة <select id="udMetric"><option value="lst">حرارة سطح الأرض</option><option value="tier">فئة الأولوية</option><option value="ndvi">مؤشر النبات</option><option value="built">نسبة البناء</option><option value="delta" disabled>فرق السيناريو</option></select></label>'
      + '<label><input type="checkbox" id="udImgs"> مواقع الصور البحثية (500)</label>'
      + '<label id="udSatBox" hidden><input type="checkbox" id="udSat"> صور جوية</label>'
      + '<button type="button" class="ud-btn ghost" id="udFull">ملء الشاشة</button></div>'
      + '<div id="udMap" aria-label="خريطة التحليل الحراري"></div><div id="udLegend" class="ud-legend"></div></div>'
      + '<div class="ud-side"><div id="udCards" class="ud-cards"></div><p id="udImg" class="ud-img" hidden></p></div></div>'
      + '<div class="ud-charts"><section id="udHist"></section><section id="udTiers"></section><section id="udScat"></section>'
      + '<section id="udCmp" hidden></section><section id="udLand"></section>'
      + '<section id="udScn"><h4>قبل وبعد التدخّل</h4><form id="udForm" class="ud-form"><label>التدخّل <select id="udType"><option value="trees">زيادة التشجير</option><option value="cool-roofs">أسطح عاكسة</option><option value="pavement">أرصفة فاتحة (استكشافي)</option></select></label>'
      + '<label>نقاط مئوية <input id="udPP" type="number" min="0.5" max="100" step="0.5" value="3" inputmode="decimal"></label><button class="ud-btn" type="submit">احسب</button></form><div id="udScnBody"></div></section>'
      + '<section id="udRank" class="wide"><div class="ud-rh"><h4>ترتيب المناطق</h4><label>المستوى <select id="udLevel"><option value="liwa">ألوية</option><option value="qada_nahiya">أقضية</option><option value="municipality">بلديات</option></select></label>'
      + '<label>حسب <select id="udRankBy"><option value="lst">متوسط الحرارة</option><option value="hpi">متوسط HPI</option><option value="high_priority_pct">نسبة الأولوية المرتفعة</option></select></label><button type="button" class="ud-btn ghost" id="udGo" disabled>قارن المختار</button></div><div id="udRankBody"></div></section></div>';
  }
  var LIM = {trees: 100, 'cool-roofs': 85, pavement: 40}, DEF = {trees: 3, 'cool-roofs': 20, pavement: 20};

  function boot() {
    var root = el('udash'); if (!root || !L_) return;
    CELLS = (typeof DATA !== 'undefined') ? DATA : null; if (!CELLS) return;
    BYID = new Map(CELLS.map(function (p) { return [p[0], p]; })); measureSteps(); skeleton(root); bootMap();
    el('udMetric').onchange = function () { setMetric(this.value); };
    el('udSat').onchange = function () { aerial(this.checked); };
    el('udImgs').onchange = function () { ST.imgs = this.checked; images(); save(); };
    el('udCity').onclick = function () { dropScenario(); show({kind: 'city'}); if (window.UMAP && UMAP.wholeCity) UMAP.wholeCity(); };
    el('udLevel').onchange = function () { ST.level = this.value; loadRank(); save(); };
    el('udRankBy').onchange = function () { ST.rank = this.value; loadRank(); save(); };
    el('udType').onchange = function () { el('udPP').max = LIM[this.value]; el('udPP').value = DEF[this.value]; };
    el('udForm').onsubmit = function (e) { e.preventDefault(); if (ST.compare) { note('السيناريو بينحسب لمنطقة وحدة. اختار منطقة من الترتيب أو ارجع لكل المدينة.'); return; } runScenario(el('udType').value, el('udPP').value, false); };
    el('udFull').onclick = function () {
      var b = el('udMapBox'); if (document.fullscreenElement) { document.exitFullscreen(); return; }
      if (b.classList.contains('full')) { b.classList.remove('full'); return; }
      (b.requestFullscreen ? b.requestFullscreen() : Promise.reject()).catch(function () { b.classList.add('full'); });
    };
    document.addEventListener('fullscreenchange', function () { el('udFull').textContent = document.fullscreenElement ? 'إغلاق ملء الشاشة' : 'ملء الشاشة'; });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') el('udMapBox').classList.remove('full'); });
    busy(true);
    var saved = window.USESSION && USESSION.dash && USESSION.dash();
    post('/api/analytics/summary', {scope: {kind: 'city'}}).then(function (j) {
      if (!j || j.status !== 'OK') throw new Error('no city summary');
      CITY = CUR = j; busy(false); legend();
      if (saved && saved.sat) { ST.sat = true; aerial(true); }
      if (saved) { ST.level = saved.level || ST.level; ST.rank = saved.rank || ST.rank; if (saved.imgs) { ST.imgs = true; el('udImgs').checked = true; images(); } }
      loadRank();
      var p = PENDING; PENDING = null;
      if (p) return show(p[0], p[1]);
      if (saved && (saved.compare || (saved.scope && saved.scope.kind !== 'city') || saved.scenario))
        return show(saved.scope, {compare: saved.compare, scenario: saved.scenario}).then(function () { if (saved.metric) setMetric(saved.metric); });
      if (saved && saved.metric && saved.metric !== 'delta') setMetric(saved.metric);
      render();
    }).catch(function (e) { busy(false); console.error(e); el('udScope').textContent = 'اللوحة مش متاحة حالياً'; note('تعذّر تحميل أرقام اللوحة. تأكّد إن الخدمة شغّالة وحدّث الصفحة.'); });
    fetch('/api/analytics/grid').then(function (r) { return r.json(); }).then(function (g) {
      g.at = new Map(g.id.map(function (c, i) { return [c, i]; })); GRID = g; if (LAYER) LAYER.redraw();
      if (CUR && CUR.scope.kind === 'cell') cards();
    }).catch(function () {});
  }

  window.UDASH = {boot: boot, show: show, metric: setMetric,
    city: function () { if (CITY) { dropScenario(); show({kind: 'city'}); } },
    state: function () { return {scope: ST.scope, compare: ST.compare, scenario: ST.scenario, metric: ST.metric, level: ST.level, rank: ST.rank, imgs: ST.imgs, sat: !!ST.sat}; },
    map: function () { return MAPD; }, current: function () { return {cur: CUR, cmp: CMP, scn: SCN}; }};
})();
