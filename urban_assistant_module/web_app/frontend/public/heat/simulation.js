(()=>{
const E=HeatExperience,SC=HeatScenarioCore,$=id=>document.getElementById(id),plan=E.draft();if(!plan||!E.type(plan.type)){location.replace('index.html');return;}
if(plan.scope!=='area'){plan.scope='all';plan.bounds=null;}

let baseline=null,layer=null;
let confirmedRectLayer=null,pendingRectLayer=null,cornerMarker=null,searchMarker=null;
let drawState='idle';
let pendingCorner1=null,pendingBoundsArr=null,pendingStats=null,confirmedStats=null;
let busy=false,selected=null,mode='baseline',status='',runErrorDetail='';
const cache={};let scale=[0,1];let opacityFactor=.88;
let searchBusy=false,lastSearchAt=0,searchToken=0,searchController=null,searchSelectedResult=null;
const searchCache=new Map();
let cellIndex=null,baselineLatRange=null,baselineLonRange=null;
let mapHighlight=null;
let citywideEligibleIds=null,citywideEligiblePromise=null;
let eligToken=0;

/* ---- Run state, kept strictly separate -----------------------------------
   plan            the EDITABLE DRAFT. Bound to the UI (scope/area/search).
   pendingToken    bumped on every request sent (run or extent change); a
                    response is only ever committed if its own token still
                    matches when it arrives, so a superseded request can
                    never overwrite newer state ("last write wins" by
                    identity, not by arrival order).
   completedRun    the last run whose response was validated and committed:
                    {run_id, createdAt, plan (frozen snapshot), scenario_meta,
                    suggestions, features (raw backend features)}. Only ever
                    replaced after a full success; a failed request leaves it
                    untouched.
   completedRunStale  true once `plan` has diverged from completedRun.plan
                    (e.g. the user went back and changed the increment) --
                    the result is kept and still viewable, but is never
                    presented as if it answers the CURRENT draft.
   result          derived, display-ready merge of completedRun against
                    baseline -- recomputed via the pure mergeRun(), never
                    hand-assembled from a mutable plan reference. null
                    whenever completedRun is null or stale (the live map
                    only ever shows a result that truly matches the current
                    draft). */
let pendingToken=0;
let completedRun=null,completedRunStale=false,result=null;

const map=L.map('map',{zoomControl:false,preferCanvas:true,attributionControl:false}).setView([31.95,35.91],12);L.control.zoom({position:'topright'}).addTo(map);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors'}).addTo(map);setTimeout(()=>map.invalidateSize(),0);window.addEventListener('resize',()=>map.invalidateSize());

const searchIcon=L.divIcon({className:'search-marker-icon',html:'<svg viewBox="0 0 24 32" width="26" height="34"><path d="M12 1C6 1 1.5 5.6 1.5 11.3 1.5 18.8 12 30 12 30s10.5-11.2 10.5-18.7C22.5 5.6 18 1 12 1Z" fill="#b45a1f" stroke="#fff" stroke-width="1.6"/><circle cx="12" cy="11.5" r="4" fill="#fff"/></svg>',iconSize:[26,34],iconAnchor:[13,32],popupAnchor:[0,-30]});

function center(f){return SC.center(f);}

/* Single inclusion rule, reused by the live preview, the confirmed summary, the map dimming and the scenario merge. */
function cellsInBounds(boundsArr){if(!baseline||!boundsArr)return [];const b=L.latLngBounds(boundsArr);return baseline.features.filter(f=>Number.isFinite(f.properties.lst_before)&&b.contains(center(f)));}
function statsFor(boundsArr){const cells=cellsInBounds(boundsArr);return {count:cells.length,area:cells.reduce((s,f)=>s+f.properties.area_km2,0)};}

function available(){return !!cache[plan.type]||!!HeatConfig.scenarioUrls[plan.type]||!!HeatConfig.modelEndpoint&&(!Array.isArray(HeatConfig.modelScenarioIds)||HeatConfig.modelScenarioIds.includes(plan.type));}
function readiness(){return !baseline?'needsData':!available()?'needsModel':plan.scope==='area'&&!plan.bounds?'needArea':'ready';}

/* Clears ALL run state (draft is untouched) and supersedes any in-flight
   request tied to the old extent/selection -- the one safe reset point
   shared by scope changes, redraws, and the Reset button.
   Bumping pendingToken alone is not enough: it stops a stale response from
   being COMMITTED, but unless something also releases `busy`, nothing ever
   will -- the superseded request's own `finally` correctly refuses to touch
   busy once it sees its token is no longer current (so it can never clobber
   a NEWER request's busy state), which means invalidation itself must be
   the one to release it, exactly as if the pending request had been
   cancelled. A later, still-active request (if any) always re-sets
   busy=true itself when it starts, so this can never leave a genuinely
   in-flight newer request looking idle. */
function invalidateResults(){window.HeatInlineComparison?.close();pendingToken++;busy=false;completedRun=null;completedRunStale=false;result=null;sessionStorage.removeItem('heat-active-run-id');mode='baseline';selected=null;status='';mapHighlight=null;updateHighlightBanner();}
function commitExtentChange(){E.save(plan);invalidateResults();paint();update();fetchEligibility();}

/* Point-in-polygon coverage test, exact (not a distance heuristic). A bucket
   grid is only a prefilter so each search result checks a handful of
   candidate cells, not all 41,524. */
const BUCKET=.004;
function bucketIndex(v){return Math.floor(v/BUCKET);}
function bucketKey(by,bx){return by+','+bx;}
function geometryBBox(geometry){let minLat=Infinity,maxLat=-Infinity,minLon=Infinity,maxLon=-Infinity;const walk=c=>{if(typeof c[0]==='number'){const [lon,lat]=c;if(lon<minLon)minLon=lon;if(lon>maxLon)maxLon=lon;if(lat<minLat)minLat=lat;if(lat>maxLat)maxLat=lat;}else c.forEach(walk);};walk(geometry.coordinates);return {minLat,maxLat,minLon,maxLon};}
function buildCellIndex(){cellIndex=new Map();let minLat=Infinity,maxLat=-Infinity,minLon=Infinity,maxLon=-Infinity;for(const f of baseline.features){if(!Number.isFinite(f.properties.lst_before))continue;const bb=geometryBBox(f.geometry);minLat=Math.min(minLat,bb.minLat);maxLat=Math.max(maxLat,bb.maxLat);minLon=Math.min(minLon,bb.minLon);maxLon=Math.max(maxLon,bb.maxLon);const by0=bucketIndex(bb.minLat),by1=bucketIndex(bb.maxLat),bx0=bucketIndex(bb.minLon),bx1=bucketIndex(bb.maxLon);for(let by=by0;by<=by1;by++)for(let bx=bx0;bx<=bx1;bx++){const k=bucketKey(by,bx);let arr=cellIndex.get(k);if(!arr){arr=[];cellIndex.set(k,arr);}arr.push(f);}}baselineLatRange=[minLat,maxLat];baselineLonRange=[minLon,maxLon];}
/* Any cell whose bounding box could contain (lat,lon) was registered into the
   single bucket that point falls in (by construction of buildCellIndex), so
   one bucket lookup is sufficient -- no neighbour buckets needed for containment. */
function candidateCellsNear(lat,lon){if(!cellIndex)return [];return cellIndex.get(bucketKey(bucketIndex(lat),bucketIndex(lon)))||[];}
/* Standard even-odd ray-casting (Franklin's PNPOLY). Deterministic for every
   input, including points exactly on an edge or vertex. */
function pointInRing(lat,lon,ring){let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const xi=ring[i][0],yi=ring[i][1],xj=ring[j][0],yj=ring[j][1];if(((yi>lat)!==(yj>lat))&&(lon<(xj-xi)*(lat-yi)/(yj-yi)+xi))inside=!inside;}return inside;}
function pointInPolygonCoords(lat,lon,coords){if(!pointInRing(lat,lon,coords[0]))return false;for(let h=1;h<coords.length;h++)if(pointInRing(lat,lon,coords[h]))return false;return true;}
function pointInFeatureGeometry(lat,lon,geometry){if(geometry.type==='Polygon')return pointInPolygonCoords(lat,lon,geometry.coordinates);if(geometry.type==='MultiPolygon')return geometry.coordinates.some(poly=>pointInPolygonCoords(lat,lon,poly));return false;}
function classifyCoverage(lat,lon){if(!baseline||!cellIndex)return 'unknown';const candidates=candidateCellsNear(lat,lon);for(const f of candidates)if(pointInFeatureGeometry(lat,lon,f.geometry))return 'covered';return 'nodata';}

function removeConfirmedRect(){if(confirmedRectLayer){map.removeLayer(confirmedRectLayer);confirmedRectLayer=null;}}
function removePendingRect(){if(pendingRectLayer){map.removeLayer(pendingRectLayer);pendingRectLayer=null;}}
function removeCornerMarker(){if(cornerMarker){map.removeLayer(cornerMarker);cornerMarker=null;}}
function showConfirmedRect(){removeConfirmedRect();if(plan.bounds)confirmedRectLayer=L.rectangle(plan.bounds,{color:'#087d75',weight:2,fillOpacity:.04,dashArray:'6 4',interactive:false}).addTo(map);}
function showPendingRect(){removePendingRect();if(pendingBoundsArr)pendingRectLayer=L.rectangle(pendingBoundsArr,{color:'#c97a2b',weight:2,fillOpacity:.08,dashArray:'3 5',interactive:false}).addTo(map);}

function setScope(newScope){if(newScope===plan.scope)return;if(drawState!=='idle')cancelDrawing(false);if(newScope==='all'){plan.scope='all';plan.bounds=null;confirmedStats=null;removeConfirmedRect();}else{plan.scope='area';}commitExtentChange();}

function startDrawing(){if(!baseline||busy)return;if(plan.scope!=='area'){plan.scope='area';}drawState='corner1';pendingCorner1=null;pendingBoundsArr=null;pendingStats=null;removePendingRect();removeCornerMarker();E.save(plan);update();}
function placeCorner(latlng){if(drawState==='corner1'){pendingCorner1=latlng;cornerMarker=L.circleMarker(latlng,{radius:5,color:'#c97a2b',weight:2,fillColor:'#f3b065',fillOpacity:1,interactive:false}).addTo(map);drawState='corner2';update();return;}if(drawState==='corner2'){const b=L.latLngBounds(pendingCorner1,latlng);if(b.getSouth()===b.getNorth()||b.getEast()===b.getWest())return;pendingBoundsArr=[[b.getSouth(),b.getWest()],[b.getNorth(),b.getEast()]];pendingStats=statsFor(pendingBoundsArr);drawState='preview';showPendingRect();removeCornerMarker();update();}}
function confirmPending(){if(drawState!=='preview'||!pendingStats||pendingStats.count===0||busy)return;plan.bounds=pendingBoundsArr;confirmedStats=pendingStats;drawState='idle';pendingCorner1=null;pendingBoundsArr=null;pendingStats=null;removePendingRect();showConfirmedRect();commitExtentChange();}
function redrawPending(){pendingCorner1=null;pendingBoundsArr=null;pendingStats=null;removePendingRect();removeCornerMarker();drawState='corner1';update();}
function cancelDrawing(callUpdate=true){pendingCorner1=null;pendingBoundsArr=null;pendingStats=null;removePendingRect();removeCornerMarker();drawState='idle';if(callUpdate)update();}
function clearConfirmedArea(){if(!plan.bounds)return;plan.bounds=null;confirmedStats=null;removeConfirmedRect();commitExtentChange();}
function editSelectedArea(){if(plan.scope!=='area')setScope('area');startDrawing();$('areaControls').scrollIntoView({behavior:'smooth',block:'nearest'});}

const TYPE_LABELS={university:{ar:'جامعة',en:'University'},college:{ar:'كلية',en:'College'},school:{ar:'مدرسة',en:'School'},hospital:{ar:'مستشفى',en:'Hospital'},clinic:{ar:'عيادة',en:'Clinic'},mosque:{ar:'مسجد',en:'Mosque'},place_of_worship:{ar:'دار عبادة',en:'Place of worship'},park:{ar:'حديقة عامة',en:'Park'},garden:{ar:'حديقة',en:'Garden'},suburb:{ar:'حي',en:'Suburb'},neighbourhood:{ar:'حي',en:'Neighbourhood'},quarter:{ar:'حي',en:'Quarter'},city:{ar:'مدينة',en:'City'},town:{ar:'بلدة',en:'Town'},village:{ar:'قرية',en:'Village'},road:{ar:'شارع',en:'Road'},residential:{ar:'منطقة سكنية',en:'Residential area'},commercial:{ar:'منطقة تجارية',en:'Commercial area'},building:{ar:'مبنى',en:'Building'},hotel:{ar:'فندق',en:'Hotel'},mall:{ar:'مركز تسوق',en:'Mall'},stadium:{ar:'ملعب',en:'Stadium'},administrative:{ar:'منطقة إدارية',en:'Administrative area'}};
function humanize(s){return (s||'').replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase());}
function resultName(r){return r.name||(r.display_name||'').split(',')[0].trim();}
function resultTypeLabel(r){const key=r.type||r.addresstype||r.class;if(key&&TYPE_LABELS[key])return TYPE_LABELS[key][E.lang];return key?humanize(key):'';}
function resultSecondaryLine(r){const name=resultName(r),sep=E.lang==='ar'?'، ':', ';const a=r.address;if(!a)return (r.display_name||'').split(',').slice(1,3).join(sep).trim();const parts=[a.suburb,a.neighbourhood,a.quarter,a.city,a.town,a.village,a.state].filter(Boolean).filter(v=>v!==name);return [...new Set(parts)].slice(0,2).join(sep);}

function renderResults(results,myToken){if(myToken!==searchToken)return;if(!results.length){$('searchStatus').textContent=E.t('searchNoResults');$('searchResults').hidden=true;return;}$('searchStatus').textContent='';$('searchResults').hidden=false;const items=results.map(r=>{const lat=parseFloat(r.lat),lon=parseFloat(r.lon);return {...r,_coverage:Number.isFinite(lat)&&Number.isFinite(lon)?classifyCoverage(lat,lon):'unknown'};});$('searchResults').innerHTML=items.map((r,i)=>{const name=resultName(r),typeLabel=resultTypeLabel(r),secondary=resultSecondaryLine(r);return `<li><button type="button" class="search-result-card" data-idx="${i}"><span class="src-name">${E.esc(name)}</span>${typeLabel?`<span class="src-type">${E.esc(typeLabel)}</span>`:''}${secondary?`<span class="src-secondary">${E.esc(secondary)}</span>`:''}<span class="src-coverage coverage-${r._coverage}"><i></i>${E.esc(E.t('coverage_'+r._coverage))}</span></button></li>`;}).join('');$('searchResults')._results=items;}

/* Removes the marker/card from a previously selected search result. Never
   touches plan.bounds/plan.scope/result -- search state only. */
function clearSelectedLocation(){if(searchMarker){map.removeLayer(searchMarker);searchMarker=null;}searchSelectedResult=null;$('searchSelected').hidden=true;}
function resetSearchBusyState(){searchBusy=false;const btn=$('searchForm').querySelector('button[type=submit]');if(btn)btn.disabled=false;}
function cancelActiveSearch(){if(searchController){searchController.abort();searchController=null;}searchToken++;resetSearchBusyState();}

function selectResult(r){const lat=parseFloat(r.lat),lon=parseFloat(r.lon);if(!Number.isFinite(lat)||!Number.isFinite(lon)){$('searchStatus').textContent=E.t('searchInvalidResult');return;}clearSelectedLocation();searchMarker=L.marker([lat,lon],{icon:searchIcon}).addTo(map);const name=resultName(r);searchMarker.bindPopup(`<strong>${E.esc(name)}</strong><br><em>${E.esc(E.t('searchedLocation'))}</em>`);searchSelectedResult={name,lat,lon,coverage:r._coverage};const bb=Array.isArray(r.boundingbox)?r.boundingbox.map(Number):null;if(bb&&bb.length===4&&bb.every(Number.isFinite)&&(bb[1]-bb[0]>.0003||bb[3]-bb[2]>.0003)){map.fitBounds([[bb[0],bb[2]],[bb[1],bb[3]]],{padding:[40,40]});}else{map.setView([lat,lon],15);}$('searchResults').hidden=true;$('searchStatus').textContent='';$('searchSelected').hidden=false;$('searchSelectedName').textContent=name;$('searchSelectedCoverage').textContent=E.t('coverage_'+r._coverage);$('searchSelectedCoverage').className='search-selected-coverage coverage-'+r._coverage;$('clearSearch').hidden=false;}

async function runSearch(q){q=(q||'').trim();searchToken++;const myToken=searchToken;$('searchResults').hidden=true;$('searchResults').innerHTML='';$('searchResults')._results=null;if(!q){$('searchStatus').textContent=E.t('searchEmpty');$('clearSearch').hidden=!searchSelectedResult&&!$('locationSearch').value;return;}
 clearSelectedLocation();
 $('clearSearch').hidden=false;
 const cacheKey=E.lang+'|'+q.toLowerCase();
 if(searchCache.has(cacheKey)){renderResults(searchCache.get(cacheKey),myToken);return;}
 if(searchController)searchController.abort();
 const controller=new AbortController();searchController=controller;
 searchBusy=true;const btn=$('searchForm').querySelector('button[type=submit]');btn.disabled=true;
 const timeoutId=setTimeout(()=>controller.abort(),8000);
 const finishRequest=()=>{clearTimeout(timeoutId);if(searchController===controller){searchController=null;resetSearchBusyState();}};
 try{const wait=Math.max(0,lastSearchAt+1100-Date.now());if(wait>0){$('searchStatus').textContent=E.t('searchCooldown');await new Promise(res=>setTimeout(res,wait));}if(myToken!==searchToken)return;$('searchStatus').textContent=E.t('searchSearching');lastSearchAt=Date.now();const vb=baselineLonRange?`&viewbox=${baselineLonRange[0]},${baselineLatRange[1]},${baselineLonRange[1]},${baselineLatRange[0]}&bounded=0`:'';const url='https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=6&countrycodes=jo&q='+encodeURIComponent(q)+'&accept-language='+E.lang+vb;const r=await fetch(url,{headers:{Accept:'application/json'},signal:controller.signal});if(myToken!==searchToken)return;if(!r.ok)throw Error('HTTP '+r.status);const data=await r.json();if(!Array.isArray(data))throw Error('Unexpected response');searchCache.set(cacheKey,data);renderResults(data,myToken);}catch(e){if(myToken!==searchToken)return;if(e.name==='AbortError')$('searchStatus').textContent=E.t('searchTimeout');else{console.error('Location search failed',e);$('searchStatus').textContent=E.t('searchError');}$('searchResults').hidden=true;}finally{finishRequest();}}

function colorScale(){let lo=Infinity,hi=-Infinity;for(const f of baseline.features){const v=f.properties.lst_before;if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}}if(result)for(const f of result.features){const v=f.properties.lst_after;if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}}scale=[Math.floor(lo/5)*5,Math.ceil(hi/5)*5];if(scale[0]===scale[1])scale[1]+=5;}
const RAMP=['#f6e8b1','#edc57a','#df985e','#c66b48','#953e38'];
function colorFor(v){return Number.isFinite(v)?RAMP[Math.max(0,Math.min(4,Math.floor((v-scale[0])/(scale[1]-scale[0])*5)))]:'#cbd5c8';}
function inScopeFeature(f){if(result)return f.properties.in_scope;if(plan.scope!=='area'||!plan.bounds)return true;return L.latLngBounds(plan.bounds).contains(center(f));}
/* Map-linked highlight: a thicker accent stroke on cells matching the active
   card/button the user clicked (currently only "eligible", since the
   modified/warming/low-support breakdown now lives on results.html),
   never relying on fill colour alone to carry that meaning. */
function matchesHighlight(p){if(!mapHighlight)return false;if(mapHighlight==='eligible')return citywideEligibleIds&&citywideEligibleIds.has(p.cell_id);return false;}
function styleFor(f){const hl=matchesHighlight(f.properties);return {fillColor:colorFor(f.properties[mode==='baseline'?'lst_before':'lst_after']),fillOpacity:inScopeFeature(f)?opacityFactor:opacityFactor*.25,color:hl?'#6a2fb0':'#fff',weight:hl?2.5:.5};}
function paint(){if(!baseline)return;colorScale();if(layer)map.removeLayer(layer);layer=L.geoJSON(result||baseline,{style:styleFor,onEachFeature:(f,l)=>l.on('click',()=>{if(drawState!=='idle')return;selected=f.properties.cell_id;inspect();})}).addTo(map);$('emptyMap').hidden=true;$('legend').hidden=false;$('legendTicks').innerHTML=Array.from({length:5},(_,i)=>`<span>${E.number(scale[0]+i*(scale[1]-scale[0])/4)}</span>`).join('');if(confirmedRectLayer)confirmedRectLayer.bringToFront();if(pendingRectLayer)pendingRectLayer.bringToFront();}
function restyleOpacity(){if(layer)layer.setStyle(styleFor);}

function updateHighlightBanner(){const el=$('highlightBanner');if(!el)return;el.hidden=!mapHighlight;if(mapHighlight)el.textContent=E.t('highlight_'+mapHighlight);document.querySelectorAll('.map-link-btn[data-highlight]').forEach(b=>b.classList.toggle('active',b.dataset.highlight===mapHighlight));}
function setHighlight(m,anchor){mapHighlight=m;updateHighlightBanner();restyleOpacity();window.HeatInlineComparison.open(m,anchor||$('epShowEligible'));}
function fitCitywideEligible(){if(!baseline||!citywideEligibleIds||!citywideEligibleIds.size)return;const feats=baseline.features.filter(f=>citywideEligibleIds.has(f.properties.cell_id));if(!feats.length)return;const group=L.geoJSON({type:'FeatureCollection',features:feats});map.fitBounds(group.getBounds(),{padding:[30,30]});}
/* Cached per page load, which is safe because plan.type cannot change
   without a full navigation back through index.html (a fresh module
   instance, fresh cache) -- so one cache entry always corresponds to the
   one intervention type this page session is actually running. */
/* Cool-roof eligibility depends on data_mode/prioritize_hottest_20pct, not
   just type/scope/bounds -- every /api/eligibility call must carry the
   CURRENT draft's choice for these, or the pre-run preview could show a
   count that does not match what a run would actually use. */
function eligibilityBody(extra){
 const body={type:plan.type,...extra};
 if(plan.type==='cool-roofs'||plan.type==='custom'){body.data_mode=plan.parameters?.data_mode||'standard';body.prioritize_hottest_20pct=!!plan.parameters?.prioritize_hottest_20pct;}
 else if(plan.type==='pavement'){body.prioritize_hottest_20pct=!!plan.parameters?.prioritize_hottest_20pct;}
 return body;
}
/* Within one page load, plan.type/plan.parameters.enable_tree/enable_roof never change
   (this page has no UI to edit them -- only setup.js does), so a single cached Set
   computed once is safe without a cache key: the inputs it was computed from cannot
   drift out from under it later in this same session, unlike results.js's equivalent
   (see its own comment), which must handle a completedRun that CAN change via
   apply-alternative. */
async function ensureCitywideEligibleIds(){if(citywideEligibleIds)return citywideEligibleIds;if(!citywideEligiblePromise){citywideEligiblePromise=fetch('/api/eligibility',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(eligibilityBody({scope:'all'}))}).then(r=>{if(!r.ok)throw Error('Eligibility HTTP '+r.status);return r.json();}).then(data=>{
  // "custom" has no single eligible set (tree/roof are independently eligible).
  // Highlighting must reflect only the component(s) actually enabled in the
  // draft -- never silently fall back to the union, which would highlight
  // cells that are irrelevant to (and in a tree-only run, never modifiable by)
  // what the user has actually configured. See fetchEligibility() below for
  // the same active-only principle applied to the pre-run count panel.
  let ids;
  if(plan.type==='custom'){
   const enableTree=!!plan.parameters?.enable_tree,enableRoof=!!plan.parameters?.enable_roof;
   ids=enableTree&&enableRoof?(data.eligible_cell_ids_union||[])
     :enableTree?(data.eligible_cell_ids_tree||[])
     :enableRoof?(data.eligible_cell_ids_roof||[])
     :[];
  }else ids=data.eligible_cell_ids||[];
  citywideEligibleIds=new Set(ids.map(String));return citywideEligibleIds;}).finally(()=>{citywideEligiblePromise=null;});}return citywideEligiblePromise;}

/* ---- Pre-run eligibility preview: selected/eligible counts and WHY cells
   are excluded, using the backend's authoritative mask, before any XGBoost
   run. Hidden once a result exists (the results dashboard's own
   selected->eligible->modified chain supersedes it with real applied numbers). */
function fmtPP(v){return Number.isFinite(v)?E.number(v,Number.isInteger(v)?0:4).replace(/(\.\d*?[1-9])0+$|\.0+$/,'$1'):'—';}
function fmtCount(v){return Number.isFinite(v)?E.number(v,0):'—';}
function fmtTemp(v){return Number.isFinite(v)?E.deltaLST(v)+' °C':'—';}

async function fetchEligibility(){
 const box=$('eligibilityPreview');if(!box)return;
 const hasExtent=plan.scope==='all'||(plan.scope==='area'&&plan.bounds);
 if(!baseline||!hasExtent||completedRun){box.hidden=true;return;}
 box.hidden=false;
 $('epEligibleLabel').textContent=E.t('epEligibleLabel_'+SC.labelSuffixForType(plan.type));
 const myToken=++eligToken;
 $('epStatus').textContent=E.t('epChecking');$('epSelected').textContent='—';$('epEligible').textContent='—';$('epNoEligible').hidden=true;
 try{
  const r=await fetch('/api/eligibility',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(eligibilityBody({scope:plan.scope,bounds:plan.bounds}))});
  if(myToken!==eligToken)return;
  if(!r.ok){$('epStatus').textContent=E.t('error');return;}
  const data=await r.json();
  if(myToken!==eligToken)return;
  $('epStatus').textContent='';
  $('epSelected').textContent=fmtCount(data.n_selected_cells);
  if(plan.type==='custom'){
   // Combined scenario: the PRIMARY count must reflect only the component(s)
   // the user actually enabled -- a tree-only draft must never show the
   // tree+roof union as "the" eligible count, since a run submitted right
   // now could never modify a cell that is roof-eligible-only (reproduces
   // and fixes the reported bug: a tree-only request previewed as if one
   // roof-only-eligible cell were relevant, then the real run modified zero
   // cells). Potential eligibility for a component the user has NOT enabled
   // is still shown, but as clearly separate, visually de-emphasised rows
   // (see the *-potential-only classes toggled below), never folded into
   // the primary number.
   const enableTree=!!plan.parameters?.enable_tree,enableRoof=!!plan.parameters?.enable_roof;
   const activeEligible=(enableTree?data.n_eligible_cells_tree:0)+(enableRoof?data.n_eligible_cells_roof:0)-(enableTree&&enableRoof?data.n_eligible_cells_both:0);
   $('epEligibleLabel').textContent=E.t('epEligibleLabel_custom_active');
   $('epEligible').textContent=fmtCount(activeEligible);
   $('epEligibleTreeRow').hidden=false;$('epEligibleTree').textContent=fmtCount(data.n_eligible_cells_tree);
   $('epEligibleTreeRow').classList.toggle('potential-only',!enableTree);
   $('epEligibleRoofRow').hidden=false;$('epEligibleRoof').textContent=fmtCount(data.n_eligible_cells_roof);
   $('epEligibleRoofRow').classList.toggle('potential-only',!enableRoof);
   // "Both" (the overlap) is only a meaningful figure when BOTH components
   // are actually active -- otherwise it is not part of what this run would
   // do, so it is hidden entirely rather than shown as another potential-only row.
   $('epEligibleBothRow').hidden=!(enableTree&&enableRoof);
   if(enableTree&&enableRoof)$('epEligibleBoth').textContent=fmtCount(data.n_eligible_cells_both);
   const noneActive=!enableTree&&!enableRoof;
   const noneEligible=noneActive||activeEligible===0;
   $('epNoEligible').hidden=!noneEligible;
   if(noneActive){
    $('epNoEligibleText').textContent=E.t('epNoComponentActive');
   }else if(noneEligible){
    const reasonsTree=data.exclusion_reasons_tree||{},reasonsRoof=data.exclusion_reasons_roof||{};
    const topOf=r=>Object.entries(r).filter(([k])=>k!=='eligible').sort((a,b)=>b[1]-a[1])[0]||[null,0];
    const [tReason,tCount]=topOf(reasonsTree),[rReason,rCount]=topOf(reasonsRoof);
    $('epNoEligibleText').textContent=(enableTree&&enableRoof?E.t('epNoEligibleText_custom'):enableTree?E.t('epNoEligibleText_trees'):E.t('epNoEligibleText_coolroofs'))
     .replace('{treeReason}',tReason?E.t('exclusionReason_'+tReason):'—').replace('{treeCount}',fmtCount(tCount))
     .replace('{roofReason}',rReason?E.t('exclusionReason_'+rReason):'—').replace('{roofCount}',fmtCount(rCount))
     .replace('{reason}',(enableTree?tReason:rReason)?E.t('exclusionReason_'+(enableTree?tReason:rReason)):'—').replace('{count}',fmtCount(enableTree?tCount:rCount));
   }
  }else{
   $('epEligibleTreeRow').hidden=true;$('epEligibleRoofRow').hidden=true;$('epEligibleBothRow').hidden=true;
   $('epEligible').textContent=fmtCount(data.n_eligible_cells);
   if(data.n_eligible_cells===0){
    const reasons=data.exclusion_reasons||{};
    const excludable=Object.entries(reasons).filter(([k])=>k!=='eligible').sort((a,b)=>b[1]-a[1]);
    const [topReason,topCount]=excludable[0]||[null,0];
    $('epNoEligible').hidden=false;
    $('epNoEligibleText').textContent=E.t('epNoEligibleText_'+SC.labelSuffixForType(plan.type)).replace('{reason}',topReason?E.t('exclusionReason_'+topReason):'—').replace('{count}',fmtCount(topCount));
   }else{
    $('epNoEligible').hidden=true;
   }
  }
 }catch(e){
  if(myToken!==eligToken)return;
  console.error('Eligibility check failed',e);
  $('epStatus').textContent=E.t('error');
 }
}

/* ---- Results dashboard: sections A-E ---- */
/* Visibility is a pure, cheap function of current state, re-evaluated on
   every update() -- unlike the data inside it, which only (re)fetches at the
   specific extent-change trigger points in fetchEligibility(). This is what
   keeps the panel correctly hidden the instant a result exists, without
   needing a network round-trip just to toggle visibility. */
function updateEligibilityVisibility(){const box=$('eligibilityPreview');if(!box)return;const hasExtent=plan.scope==='all'||(plan.scope==='area'&&plan.bounds);box.hidden=!!completedRun||!hasExtent;}

/* Compact post-run summary only -- full dashboard (detail chain, reliability,
   suggestions, alternative comparison) lives on results.html, which loads
   the SAME completedRun record from the local run store, never re-running
   the model. When completedRun no longer matches the live draft, a distinct
   "earlier configuration" view replaces the normal summary entirely, rather
   than silently presenting stale numbers as current. */
function renderRunSummary(){
 const has=!!completedRun;
 $('comparisonResults').hidden=!has;
 $('resultsPending').hidden=has;
 if(!has)return;
 $('freshRunView').hidden=completedRunStale;
 $('staleRunView').hidden=!completedRunStale;
 const isCustom=completedRun.plan?.type==='custom';
 if(completedRunStale){
  const ppText=isCustom
   ?`${fmtPP(completedRun.plan?.parameters?.tree_increase_pp)}/${fmtPP(completedRun.plan?.parameters?.roof_reflectance_pp)}`
   :fmtPP(completedRun.plan?.parameters?.[SC.paramKeyForType(completedRun.plan?.type)]);
  $('staleRunNoticeText').textContent=E.t('staleRunNotice').replace('{pp}',ppText);
  return;
 }
 const m=completedRun.scenario_meta;
 $('comparisonExtent').textContent=E.t(completedRun.plan.scope==='area'?'extentArea':'extentAll');
 const cells=(result?.features||[]).map(f=>f.properties).filter(p=>p.in_scope&&Number.isFinite(p.lst_change));
 $('resultsMeta').textContent=`${E.number(cells.length,0)} ${E.t('matched')}`;
 $('chipRequested').textContent=isCustom
  ?`${E.t('treeShort')} +${fmtPP(m.requested_tree_increase_pp)} · ${E.t('roofShort')} +${fmtPP(m.requested_roof_reflectance_pp)} ${E.t('ppUnit')}`
  :`${fmtPP(m.requested_increment_pp)} ${E.t('ppUnit')}`;
 const plain=$('plainResultText');
 if(m.n_modified_cells===0)plain.textContent=E.lang==='ar'?'لم تتغير مدخلات أي خلية في هذا التشغيل؛ النتيجة الحرارية هي خط الأساس نفسه.':'No cells were modified in this run; the temperature result is the unchanged baseline.';
 else{const d=m.mean_delta_lst_c_modified_cells;plain.textContent=E.lang==='ar'?`تم تعديل ${fmtCount(m.n_modified_cells)} من ${fmtCount(m.n_selected_cells)} خلية. متوسط حرارة السطح داخل الخلايا المعدلة ${d<0?'انخفض':'ارتفع'} بمقدار ${fmtTemp(Math.abs(d))} حسب النموذج.`:`Modified ${fmtCount(m.n_modified_cells)} of ${fmtCount(m.n_selected_cells)} cells. Their mean surface temperature is predicted to ${d<0?'decrease':'increase'} by ${fmtTemp(Math.abs(d))}.`;}
 // Same shared classifier as the results dashboard (scenario-core.js
 // runOutcome) so the two pages can never disagree about whether the
 // intervention was actually applied -- see its docstring.
 const chip=$('chipApplied'),chipText=$('chipAppliedText');
 chip.classList.remove('chip-applied','chip-not-applied');
 const outcome=SC.runOutcome(m,completedRun.plan);
 chipText.textContent=E.t('outcome_'+outcome);
 chip.classList.add(outcome==='applied'?'chip-applied':'chip-not-applied');
 $('meanChangeModified').textContent=m.n_modified_cells?E.deltaHeadline(m.mean_delta_lst_c_modified_cells):'—';
}

function reset(){invalidateResults();paint();update();fetchEligibility();}

function fmtStats(s){return E.t('drawPreviewSummary').replace('{count}',E.number(s.count,0)).replace('{area}',E.number(s.area,2));}
function updateDrawUI(){document.querySelectorAll('input[name=pageScope]').forEach(r=>{r.checked=r.value===plan.scope;});const inArea=plan.scope==='area';$('areaControls').hidden=!inArea;if(!inArea){$('drawingBanner').hidden=true;return;}
 const drawing=drawState!=='idle';
 $('drawArea').hidden=drawing;$('drawArea').disabled=!baseline||busy;$('drawArea').textContent=plan.bounds?E.t('redrawAreaButton'):E.t('draw');
 $('clearArea').hidden=drawing||!plan.bounds;$('clearArea').disabled=busy;
 $('drawPreviewPanel').hidden=!drawing;$('drawingBanner').hidden=!drawing;
 if(drawing){let text='',confirmEnabled=false;
  if(drawState==='corner1')text=E.t('drawCorner1');
  else if(drawState==='corner2')text=E.t('drawCorner2');
  else if(drawState==='preview'){if(!pendingStats||pendingStats.count===0){text=E.t('drawZeroCells');}else{text=fmtStats(pendingStats);confirmEnabled=true;}}
  $('drawPreviewText').textContent=text;$('drawingBanner').textContent=text;$('confirmArea').disabled=!confirmEnabled||busy;
 }
 $('areaSummary').hidden=drawing;
 if(!drawing){
  if(plan.bounds){const s=confirmedStats||statsFor(plan.bounds);confirmedStats=s;$('areaSummary').innerHTML=`<strong>${E.esc(E.t('areaConfirmedTitle'))}</strong><p>${E.esc(fmtStats(s))}</p>`;$('areaSummary').className='area-summary ready';}
  else{$('areaSummary').innerHTML=`<p>${E.esc(E.t('selectAreaToContinue'))}</p>`;$('areaSummary').className='area-summary pending';}
 }
 $('fitSelection').hidden=!plan.bounds;$('fitSelection').disabled=!plan.bounds;
}

function localizedField(v){return typeof v==='object'&&v?(v[E.lang]||''):(v||'');}
function update(){const state=readiness();$('scenarioTitle').textContent=plan.name;$('reviewType').textContent=E.type(plan.type).name[E.lang];const defs=E.type(plan.type).parameters||[];$('reviewParams').innerHTML=defs.map(d=>`<p class="field-note">${E.esc(d.label?.[E.lang]||d.key)}: <strong>${E.esc(plan.parameters?.[d.key]??'—')} ${E.esc(localizedField(d.unit))}</strong></p>`).join('');$('reviewNotes').textContent=plan.notes||'';$('reviewNotes').hidden=!plan.notes;
 $('treeCoverNote').textContent=E.t('treeCoverNote_'+SC.labelSuffixForType(plan.type));
 updateDrawUI();
 searchPlaceholder();
 $('readinessTitle').textContent=E.t(state);$('readinessText').textContent=E.t(state+'Text');$('run').disabled=busy||state!=='ready'||drawState!=='idle';$('run').querySelector('[data-t]').textContent=E.t(busy?'running':plan.scope==='area'?'scopeAreaRun':'scopeAllRun');$('runExtentNotice').textContent=E.t(plan.scope==='area'?'scopeAreaWarning':'scopeAllWarning');$('runStatus').textContent=status==='error'&&runErrorDetail?runErrorDetail:(status?E.t(status):'');
 $('viewAfter').disabled=busy||!result;$('viewBefore').disabled=busy;['Before','After'].forEach(v=>{const on=mode===(v==='Before'?'baseline':'scenario');$('view'+v).classList.toggle('active',on);$('view'+v).setAttribute('aria-pressed',String(on));});$('viewTitle').textContent=E.t(mode==='baseline'?'baseline':'scenarioResult');
 $('legendNote').textContent=E.t(baseline?'legendReady':'legendWaiting');$('fit').title=E.t('fitStudyArea');$('fit').disabled=!baseline;$('fitSelection').title=E.t('fitSelectionTitle');
 renderRunSummary();inspect();updateHighlightBanner();updateEligibilityVisibility();}

function searchPlaceholder(){$('locationSearch').placeholder=E.t('searchPlaceholder');}

function inspect(){const p=(result||baseline)?.features.find(f=>f.properties.cell_id===selected)?.properties;if(!p){$('cellDetails').textContent=E.t('cellEmpty');return;}const rows=[[E.t('before'),E.number(p.lst_before)+' °C']];if(Number.isFinite(p.observed_lst_c))rows.push([E.t('observedLst'),E.number(p.observed_lst_c)+' °C']);if(result)rows.push([E.t('after'),E.number(p.lst_after)+' °C'],[E.t('change'),E.deltaLST(p.lst_change)+' °C']);if(Number.isFinite(p.ndvi))rows.push([E.t('ndvi'),E.number(p.ndvi,2)]);$('cellDetails').innerHTML=`<strong>${E.esc(p.cell_id)}</strong><dl>${rows.map(([k,v])=>`<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`;}

/* Tries to restore a previously-completed run (set by a prior run on this
   page or carried over from results.html applying an alternative) from the
   local store, WITHOUT re-invoking the model. Three outcomes: nothing to
   restore (no pointer, or it no longer resolves -- left null, silently);
   restored and current (matches the live draft and the running backend's
   model version); restored but stale (kept, flagged, never used to drive
   the live map so an outdated colouring is never shown as if it were
   current). */
async function restoreCompletedRun(){
 completedRun=null;completedRunStale=false;result=null;mode='baseline';
 $('versionUnverifiedBanner').hidden=true;
 const runId=sessionStorage.getItem('heat-active-run-id');
 if(!runId)return;
 try{
  const run=await HeatRunStore.getRun(runId);
  if(!run){sessionStorage.removeItem('heat-active-run-id');return;}
  /* Three distinct outcomes, not two: a CONFIRMED mismatch blocks the run
     (handled below); a check that could not be completed at all (network
     failure, bad response, missing version on either side) must say so
     honestly rather than silently falling back to "treated as compatible",
     which would misrepresent an unverified result as a verified one. */
  const versionCheck=await SC.checkVersionCompatibility(run);
  if(versionCheck==='incompatible'){sessionStorage.removeItem('heat-active-run-id');return;}
  if(versionCheck==='unverified'){$('versionUnverifiedBanner').hidden=false;$('versionUnverifiedBanner').textContent=E.t('versionUnverifiedNote');}
  const stale=!SC.isSamePlanForRun(run.plan,plan);
  /* Same atomic rule as a fresh run: compute the merge (if needed) BEFORE
     committing completedRun/completedRunStale/result/mode together. A run
     record that fails to merge (e.g. corrupted storage) must not end up
     half-adopted -- showing its meta as current while the map/result stay
     null. */
  const candidateResult=stale?null:SC.mergeRun(baseline,run.plan,run.features);
  completedRun=run;completedRunStale=stale;
  if(!stale){result=candidateResult;mode='scenario';}
 }catch(e){
  console.warn('Could not restore the previous run',e);
  sessionStorage.removeItem('heat-active-run-id');
 }
}

async function setBaseline(data){baseline=SC.validate(data);buildCellIndex();
 if(plan.scope==='area'&&plan.bounds){const s=statsFor(plan.bounds);if(s.count===0){plan.bounds=null;confirmedStats=null;status='boundsCleared';E.save(plan);}else{confirmedStats=s;}}
 await restoreCompletedRun();
 paint();map.fitBounds(layer.getBounds(),{padding:[28,28],animate:false});showConfirmedRect();update();fetchEligibility();ensureCitywideEligibleIds().catch(e=>console.warn(e.message));
 if(sessionStorage.getItem('heat-auto-edit-area')){sessionStorage.removeItem('heat-auto-edit-area');editSelectedArea();}}
function setScenario(id,data){if(!E.type(id))throw Error('Unknown intervention');cache[id]=SC.validate(data,true);update();}

document.querySelectorAll('input[name=pageScope]').forEach(r=>r.onchange=()=>setScope(r.value));
$('drawArea').onclick=()=>startDrawing();
$('clearArea').onclick=()=>clearConfirmedArea();
$('confirmArea').onclick=()=>confirmPending();
$('redrawArea').onclick=()=>redrawPending();
$('cancelDraw').onclick=()=>cancelDrawing();
/* A click during the preview stage (after two corners are already placed)
   is treated as "start a new rectangle here" rather than being ignored. */
map.on('click',e=>{if(drawState==='corner1'||drawState==='corner2')placeCorner(e.latlng);else if(drawState==='preview'){redrawPending();placeCorner(e.latlng);}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&drawState!=='idle')cancelDrawing();});

/* The one place a request is sent: builds an IMMUTABLE snapshot of the
   draft BEFORE sending, never reads the live `plan` again until the
   response is validated. A response is only committed if (a) its token is
   still current -- nothing newer has started -- and (b) the backend's own
   echoed requested_increment_pp matches what was asked. Any failure leaves
   completedRun exactly as it was; the draft is never silently left out of
   sync with what is displayed or downloadable. */
async function runScenario(){
 if(busy||readiness()!=='ready'||drawState!=='idle')return;
 window.HeatInlineComparison?.close();
 const requestSnapshot=SC.snapshotPlan(plan);
 // The draft's enable_tree/enable_roof (UI-only, see setup.js) are stripped
 // here, exactly once, at the point a real request is actually built -- the
 // backend would reject them as unknown parameters (backend/app.py
 // ALLOWED_SCENARIO_PARAMS), and a disabled component's stale numeric value
 // must never reach the wire. requestSnapshot becomes BOTH the POST body
 // AND (after a successful response) completedRun.plan below, so
 // mergeRun's activeTree/activeRoof check -- which reads completedRun.plan.
 // parameters.tree_increase_pp/roof_reflectance_pp directly, with no
 // separate flag -- sees exactly what was actually requested.
 if(requestSnapshot.type==='custom')requestSnapshot.parameters=SC.buildCustomRequestParameters(requestSnapshot.parameters);
 const myToken=++pendingToken;
 busy=true;status='running';runErrorDetail='';$('persistWarning').hidden=true;update();
 try{
  const data=cache[requestSnapshot.type]||await HeatAdapter.scenario(requestSnapshot.type,requestSnapshot);
  if(myToken!==pendingToken){console.warn('Scenario response ignored: superseded by a newer request.');return;}
  const expected=SC.expectedSelection(baseline,requestSnapshot);
  if(!SC.responseMatchesRequest(data.scenario_meta,requestSnapshot,expected.count))throw Error(E.t('error'));
  const validated=SC.validate(data,true);
  SC.validateResponseSelection(validated.features,expected);
  /* Build the ENTIRE candidate run, including the merged display data, in
     locals first. Only if mergeRun also succeeds do we touch any shared
     state -- a response that validates structurally but merges against the
     wrong cells (e.g. foreign cell_ids) must never leave completedRun
     pointing at data that was never actually displayed. */
  const candidateRun={run_id:SC.genRunId(),createdAt:Date.now(),plan:requestSnapshot,scenario_meta:data.scenario_meta,suggestions:data.suggestions,population_summary:data.population_summary,features:validated.features};
  const candidateResult=SC.mergeRun(baseline,candidateRun.plan,candidateRun.features);
  completedRun=candidateRun;completedRunStale=false;result=candidateResult;
  mode='scenario';selected=null;mapHighlight=null;status='resultReady';
  sessionStorage.setItem('heat-active-run-id',candidateRun.run_id);
  paint();
  try{await HeatRunStore.saveRun(candidateRun);}catch(e){console.error('Persisting run failed',e);$('persistWarning').hidden=false;$('persistWarning').textContent=E.t('persistFailed');}
 }catch(e){
  if(myToken!==pendingToken)return;
  console.error('Scenario failed',e);status='error';runErrorDetail=e&&e.message?e.message:'';
 }finally{
  if(myToken===pendingToken)busy=false;
  update();
 }
}
$('run').onclick=runScenario;

$('viewBefore').onclick=()=>{mode='baseline';paint();update();};$('viewAfter').onclick=()=>{if(!result)return;mode='scenario';paint();update();};
$('fit').onclick=()=>{if(layer)map.fitBounds(layer.getBounds(),{padding:[28,28]});};
$('fitSelection').onclick=()=>{if(confirmedRectLayer)map.fitBounds(confirmedRectLayer.getBounds(),{padding:[28,28]});};
$('reset').onclick=reset;
$('resetStale').onclick=reset;
$('downloadPlan').onclick=()=>HeatDownloads.plan(plan,completedRun&&!completedRunStale?{scenario_meta:completedRun.scenario_meta,suggestions:completedRun.suggestions,population_summary:completedRun.population_summary}:undefined);

let opacityFrame=null;$('heatOpacity').addEventListener('input',()=>{opacityFactor=Number($('heatOpacity').value)/100;if(opacityFrame)return;opacityFrame=requestAnimationFrame(()=>{opacityFrame=null;restyleOpacity();});});

$('searchForm').onsubmit=e=>{e.preventDefault();runSearch($('locationSearch').value);};
$('searchResults').addEventListener('click',e=>{const btn=e.target.closest('button[data-idx]');if(!btn)return;const r=$('searchResults')._results?.[Number(btn.dataset.idx)];if(r)selectResult(r);});
$('clearSearch').onclick=()=>{cancelActiveSearch();$('locationSearch').value='';$('searchResults').hidden=true;$('searchResults').innerHTML='';$('searchResults')._results=null;$('searchStatus').textContent='';clearSelectedLocation();$('clearSearch').hidden=true;$('locationSearch').focus();};
$('selectAreaHere').onclick=()=>{if(plan.scope!=='area')setScope('area');startDrawing();$('areaControls').scrollIntoView({behavior:'smooth',block:'nearest'});};

$('epShowEligible').onclick=e=>setHighlight('eligible',e.currentTarget);
$('epEditArea').onclick=()=>editSelectedArea();
$('highlightBanner').onclick=()=>{mapHighlight=null;updateHighlightBanner();paint();};

window.HeatUI={setBaseline,setScenario,getMap:()=>map,getPlan:()=>JSON.parse(JSON.stringify(plan)),getComparisonSnapshot:()=>({baseline,result,scale,plan:JSON.parse(JSON.stringify(plan))}),getEligibleIds:ensureCitywideEligibleIds};
document.addEventListener('heat-language',()=>{window.HeatInlineComparison?.close();cancelActiveSearch();$('searchResults').hidden=true;$('searchResults').innerHTML='';$('searchResults')._results=null;if(searchSelectedResult){$('searchSelectedCoverage').textContent=E.t('coverage_'+searchSelectedResult.coverage);if(searchMarker)searchMarker.setPopupContent(`<strong>${E.esc(searchSelectedResult.name)}</strong><br><em>${E.esc(E.t('searchedLocation'))}</em>`);}update();paint();});
update();showConfirmedRect();
if(HeatConfig.baselineUrl){status='loading';update();HeatAdapter.baseline().then(setBaseline).catch(e=>{console.error('Baseline failed',e);status='error';update();});}
})();
