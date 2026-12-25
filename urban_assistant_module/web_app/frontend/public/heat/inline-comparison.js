/* One on-demand viewer, moved next to the activating control. It never edits
   plan, selection, predictors or results. Both maps share camera and scale. */
(()=>{
 let host=null,maps=[],activeButton=null,generation=0;
 const E=window.HeatExperience;
 const close=()=>{generation++;for(const m of maps)m.remove();maps=[];if(activeButton){activeButton.setAttribute('aria-expanded','false');activeButton.classList.remove('active');}activeButton=null;host?.remove();host=null;};
 function t(k){return E.t(k);}
 function interpolate(v,lo,hi){const stops=[[246,232,177],[237,197,122],[223,152,94],[198,107,72],[149,62,56]];const x=Math.max(0,Math.min(4,(v-lo)/(hi-lo||1)*4)),i=Math.min(3,Math.floor(x)),a=x-i;return `rgb(${stops[i].map((n,j)=>Math.round(n+(stops[i+1][j]-n)*a)).join(',')})`;}
 function deltaColor(v,max){if(!Number.isFinite(v))return '#cbd5c8';const a=Math.min(1,Math.abs(v)/(max||1)),end=v<0?[35,113,151]:[185,79,44];return `rgb(${end.map(n=>Math.round(246+(n-246)*a)).join(',')})`;}
 function popup(f){const p=f.properties,ar=E.lang==='ar';const before=E.number(p.lst_before,3),after=Number.isFinite(p.lst_after)?E.number(p.lst_after,3):'—';return `<strong>${ar?'خلية':'Cell'} ${E.esc(p.cell_id)}</strong><br>${E.esc(t('inlineBefore'))}: ${before} °C<br>${E.esc(t('inlineAfter'))}: ${after} °C<br>${ar?'التغيّر':'Change'}: ${E.deltaLST(p.lst_change)} °C`;}
 async function open(kind,button){
  if(host&&activeButton===button){close();return;}
  close();const token=generation;activeButton=button;
  button?.setAttribute('aria-expanded','true');button?.setAttribute('aria-controls','inlineComparison');button?.classList.add('active');
  const KIND_LABEL={modified:'Modified',warming:'Warming',low_support:'Support',eligible:'Eligible',pavement_detected:'PavementDetected',pavement_unavailable:'PavementUnavailable'};
  host=document.createElement('section');host.id='inlineComparison';host.className='inline-comparison';host.setAttribute('aria-label',t('inline'+KIND_LABEL[kind]));host.setAttribute('aria-busy','true');
  const mount=button?.closest('.primary-metrics,.detail-grid,.suggestion-card,#epNoEligible')||button;
  if(!mount){close();return;}mount.insertAdjacentElement('afterend',host);
  // A metric-grid child spans the full row, so maps appear immediately below
  // the selected card without becoming a narrow third-column map.
  const title=t('inline'+KIND_LABEL[kind]);
  host.innerHTML=`<header><div><h4>${E.esc(title)}</h4><p class="inline-count" role="status"></p></div><button type="button" class="text-button inline-close">${E.esc(t('inlineClose'))} ×</button></header><p class="inline-context"></p><div class="inline-map-grid"></div><p class="inline-map-legend"></p><div class="inline-tools"></div><div class="inline-samples"></div><p class="field-note">${E.esc(t('inlineHelp'))}</p>`;
  const container=host,scope=window.HeatUI.getComparisonSnapshot();container.querySelector('.inline-close').onclick=close;
  let eligible=null;
  if(kind==='eligible'){
   try{eligible=await window.HeatUI.getEligibleIds();}catch(e){if(token!==generation)return;container.querySelector('.inline-count').textContent=t('inlineError');container.setAttribute('aria-busy','false');return;}
   if(token!==generation)return;
  }
  const source=kind==='eligible'?scope.baseline:scope.result;
  if(!source){container.querySelector('.inline-count').textContent=t('inlineEmpty');container.setAttribute('aria-busy','false');return;}
  const selectedOnly=kind!=='eligible';
  // pavement_detected/pavement_unavailable show the INPUT layer (pavement_fraction/
  // data_coverage_status, present on every selected cell regardless of whether it was
  // actually modified this run) -- distinct from 'modified', which shows the OUTCOME.
  // Only meaningful for the pavement scenario; the buttons that trigger these two
  // kinds only exist inside results.html's pavement-only #pavementAreaGrid block.
  const cells=source.features.filter(f=>{const p=f.properties;if(selectedOnly&&!p.in_scope)return false;
   if(kind==='eligible')return eligible.has(String(p.cell_id));
   if(kind==='modified')return !!p.modified;
   if(kind==='warming')return p.modified&&p.lst_change>1e-6;
   // FIX (2026-11-01 audit): 'classified' is required for 'pavement_detected', not just a
   // positive fraction. 987 citywide cells carry pavement_fraction>0 despite being flagged
   // outside_settlement_zone (see scripts/build_pavement_fraction.py's note) -- counting
   // those as "detected" without checking status made this kind overlap with
   // 'pavement_unavailable' (not mutually exclusive, as a correct 3-way partition must be).
   // backend/engine.py's own eligibility (_pavement_resolve_eligibility's `positive_pavement`)
   // already ANDs with `classified`; this fix makes the UI match that same, correct definition.
   if(kind==='pavement_detected')return p.data_coverage_status==='classified'&&Number(p.estimated_pavement_fraction)>0;
   if(kind==='pavement_unavailable')return !!p.data_coverage_status&&p.data_coverage_status!=='classified';
   return p.modified&&(p.support_class==='low_support'||p.support_class==='very_low_support');});
  container.querySelector('.inline-count').textContent=`${E.number(cells.length,0)} ${t('inlineCells')}`;
  const ar=E.lang==='ar';
  container.querySelector('.inline-context').textContent=kind==='eligible'?t('inlineEligibleHint'):(scope.plan.scope==='area'?(ar?'هذه الخلايا ضمن المستطيل المؤكّد.':'These cells lie inside the confirmed rectangle.'):(ar?'هذه خلايا من كامل منطقة الدراسة، وليست الموقع المحدَّد الذي بحثت عنه.':'These cells come from the entire study area, not the specific location you searched for.'));
  if(!cells.length){container.querySelector('.inline-map-grid').textContent=t('inlineEmpty');container.setAttribute('aria-busy','false');container.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'nearest'});return;}
  const grid=container.querySelector('.inline-map-grid');
  const count=kind==='eligible'?1:2;let deltaView=false;const layers=[];
  // Computed once, off-map, from the raw coordinates -- used to give every
  // pane's map a real view (center/zoom) BEFORE any layer is added.
  const sharedBounds=L.geoJSON({type:'FeatureCollection',features:cells}).getBounds();
  for(let i=0;i<count;i++){
   const pane=document.createElement('div');pane.className='inline-map-pane';pane.innerHTML=`<h5>${E.esc(t(i===0?'inlineBefore':'inlineAfter'))}</h5><div class="inline-map-canvas" role="region" aria-label="${E.esc(t(i===0?'inlineBefore':'inlineAfter'))}"></div>`;grid.appendChild(pane);
   const canvasEl=pane.lastElementChild;
   /* DOM insertion alone does not force a layout pass, so without this read
      Leaflet can initialise against a still-unmeasured (0x0) container. */
   void canvasEl.offsetWidth;
   const m=L.map(canvasEl,{preferCanvas:true,scrollWheelZoom:false,attributionControl:true,zoomControl:true,maxZoom:19});
   /* A map with no initial center/zoom stays "unloaded": addLayer() silently
      QUEUES every layer until the map's first setView/fitBounds fires the
      'load' event, at which point Leaflet replays every queued addLayer
      synchronously -- including the geoJSON layer -- before this map's size
      has necessarily finished settling, throwing inside its internal
      clip-bounds math ("Cannot read properties of undefined (reading
      'min')"). Giving the map a view FIRST, before any layer is added,
      avoids the queued-replay path entirely. */
   m.fitBounds(sharedBounds,{padding:[20,20],animate:false,maxZoom:17});
   m.invalidateSize();
   L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>'}).addTo(m);
   const lo=scope.scale[0],hi=scope.scale[1],maxDelta=Math.max(.001,...cells.map(f=>Math.abs(f.properties.lst_change||0)));
   const style=f=>({fillColor:i===1&&deltaView?deltaColor(f.properties.lst_change,maxDelta):interpolate(f.properties[i===0?'lst_before':'lst_after'],lo,hi),fillOpacity:.82,color:kind==='warming'?'#913f29':kind==='low_support'?'#694594':'#245d63',weight:.35});
   const layer=L.geoJSON({type:'FeatureCollection',features:cells},{style,onEachFeature:(f,l)=>l.bindPopup(()=>popup(f))}).addTo(m);
   if(scope.plan.scope==='area'&&scope.plan.bounds)L.rectangle(scope.plan.bounds,{color:'#245d63',dashArray:'6 5',fill:false,weight:2,interactive:false}).addTo(m);
   layers.push(layer);maps.push(m);
   if(i===1){const toggle=document.createElement('button');toggle.type='button';toggle.className='download-button';toggle.textContent=t('inlineDelta');toggle.setAttribute('aria-pressed','false');toggle.onclick=()=>{deltaView=!deltaView;toggle.setAttribute('aria-pressed',String(deltaView));pane.querySelector('h5').textContent=deltaView?(ar?'التغيّر المتوقع في حرارة السطح':'Predicted LST change'):t('inlineAfter');layer.setStyle(style);legend();};container.querySelector('.inline-tools').appendChild(toggle);}
  }
  let syncing=false;
  maps.forEach((m,i)=>m.on('move',()=>{if(syncing)return;syncing=true;maps.forEach((other,j)=>{if(j!==i)other.setView(m.getCenter(),m.getZoom(),{animate:false});});syncing=false;}));
  function legend(){const lo=scope.scale[0],hi=scope.scale[1],maxDelta=Math.max(.001,...cells.map(f=>Math.abs(f.properties.lst_change||0)));container.querySelector('.inline-map-legend').textContent=deltaView?`${ar?'يمينًا: الأزرق انخفاض، والبرتقالي ارتفاع':'Right panel: blue = decrease; orange = increase'} · ${E.deltaLST(-maxDelta)} … ${E.deltaLST(maxDelta)} °C · ${ar?'يسارًا: حرارة السطح الأساسية':'Left: baseline LST'}`:`${ar?'مقياس حرارة السطح المشترك':'Shared LST scale'}: ${E.number(lo,0)} – ${E.number(hi,0)} °C · ${ar?'فاتح = أبرد، داكن = أسخن':'light = cooler; dark = warmer'}`;}
  legend();
  const fit=document.createElement('button');fit.type='button';fit.className='download-button';fit.textContent=t('inlineFit');fit.onclick=()=>maps[0].fitBounds(layers[0].getBounds(),{padding:[20,20],maxZoom:17});container.querySelector('.inline-tools').appendChild(fit);
  if(kind!=='eligible'){
   const sample=cells.slice().sort((a,b)=>Math.abs(b.properties.lst_change)-Math.abs(a.properties.lst_change)).slice(0,4),box=container.querySelector('.inline-samples');
   const heading=document.createElement('p');heading.textContent=t('inlineSamples');box.appendChild(heading);
   for(const f of sample){const p=f.properties,b=document.createElement('button');b.type='button';b.className='sample-cell';b.innerHTML=`<b>${E.esc(p.cell_id)}</b><span dir="ltr">${E.number(p.lst_before,3)} → ${E.number(p.lst_after,3)} °C</span><span>${E.esc(E.deltaLST(p.lst_change))} °C</span>`;b.onclick=()=>{const bounds=L.geoJSON(f).getBounds();maps[0].fitBounds(bounds,{padding:[45,45],maxZoom:17});};box.appendChild(b);}
  }
  container.setAttribute('aria-busy','false');container.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'nearest'});
  requestAnimationFrame(()=>{if(token===generation)maps.forEach(m=>m.invalidateSize());});
 }
 window.HeatInlineComparison={open,close,closeWithin:el=>{if(host&&el.contains(host))close();}};
})();
