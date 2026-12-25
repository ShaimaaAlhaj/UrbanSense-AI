/* Dedicated results page. Shows exactly ONE completed-run record, loaded
   from the local run store by id -- it never re-POSTs /api/scenario on
   load, refresh, or navigation back from the map. The only time this page
   sends a scenario request is an explicit "apply alternative" action, which
   is itself guarded the same way a fresh run is (immutable snapshot,
   token-guarded commit, validated response, failure leaves the prior
   completed run untouched). */
(()=>{
const E=HeatExperience,SC=HeatScenarioCore,$=id=>document.getElementById(id);
const draftPlan=E.draft(); // used ONLY to detect "settings changed since this run" -- never to run anything here

let baseline=null,completedRun=null,displayResult=null,busy=false,pendingToken=0;
let citywideEligibleIds=null,citywideEligibleCacheKey=null,citywideEligiblePromise=null,citywideEligiblePromiseKey=null;
let scale=[0,1];

function colorScale(){let lo=Infinity,hi=-Infinity;for(const f of baseline.features){const v=f.properties.lst_before;if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}}if(displayResult)for(const f of displayResult.features){const v=f.properties.lst_after;if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}}scale=[Math.floor(lo/5)*5,Math.ceil(hi/5)*5];if(scale[0]===scale[1])scale[1]+=5;}

/* FIXED 2026-10-25: this used to send only {type, scope:'all'}, silently
   omitting cool-roof data_mode/prioritize_hottest_20pct -- so the citywide
   "eligible cells" highlight/count could disagree with what the actual
   completed run used (dist/simulation.js's own equivalent, eligibilityBody(),
   already carried these; this file had an older, un-synced copy). Reads from
   completedRun.plan -- the IMMUTABLE settings of the confirmed, completed run
   -- never a live/draft value, since this page never re-runs anything itself. */
function eligibilityBody(extra){
 const type=completedRun?.plan?.type||'trees';
 const body={type,...extra};
 if(type==='cool-roofs'||type==='custom'){
  body.data_mode=completedRun?.plan?.parameters?.data_mode||'standard';
  body.prioritize_hottest_20pct=!!completedRun?.plan?.parameters?.prioritize_hottest_20pct;
 }
 return body;
}
/* Cache key covers EVERY eligibility-affecting setting plus the backend's own
   model/data version fingerprint -- so "apply alternative and rerun" (which
   can change completedRun, in principle including its model_version) or any
   future change to which params affect eligibility correctly invalidates the
   cache instead of silently reusing a stale Set computed under a different
   configuration. Component activation (tree/roof enabled) is included
   explicitly for "custom", even though applyAlternative() never changes
   plan.type away from trees/cool-roofs' single-pp suggestions today (custom
   has no suggestions engine, see scenario_meta.suggestions_available) -- so
   this key can never silently go stale if that changes later. */
function eligibilityCacheKey(){
 const type=completedRun?.plan?.type||'trees';
 const usesCoolroofParams=type==='cool-roofs'||type==='custom';
 const dataMode=usesCoolroofParams?(completedRun?.plan?.parameters?.data_mode||'standard'):'';
 const prioritizeHot=usesCoolroofParams?!!completedRun?.plan?.parameters?.prioritize_hottest_20pct:false;
 const activeTree=type==='custom'?Number(completedRun?.plan?.parameters?.tree_increase_pp)>0:false;
 const activeRoof=type==='custom'?Number(completedRun?.plan?.parameters?.roof_reflectance_pp)>0:false;
 const modelVersion=completedRun?.scenario_meta?.model_version||'';
 return `${type}|${dataMode}|${prioritizeHot}|${activeTree}|${activeRoof}|${modelVersion}`;
}
async function ensureCitywideEligibleIds(){
 const key=eligibilityCacheKey();
 if(citywideEligibleIds&&citywideEligibleCacheKey===key)return citywideEligibleIds;
 if(citywideEligiblePromise&&citywideEligiblePromiseKey===key)return citywideEligiblePromise;
 citywideEligiblePromiseKey=key;
 citywideEligiblePromise=fetch('/api/eligibility',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(eligibilityBody({scope:'all'}))})
  .then(r=>{if(!r.ok)throw Error('Eligibility HTTP '+r.status);return r.json();})
  .then(data=>{
   // "custom" has no single eligible set (greening and cool-roofs are
   // independently eligible). Highlighting must reflect only the
   // component(s) ACTUALLY used by this completed run (requested pp > 0) --
   // never the union when, say, only tree was requested, since no
   // roof-only-eligible cell could have been modified by that run. See
   // simulation.js's ensureCitywideEligibleIds for the pre-run equivalent.
   const type=completedRun?.plan?.type||'trees';
   let ids;
   if(type==='custom'){
    const activeTree=Number(completedRun?.plan?.parameters?.tree_increase_pp)>0;
    const activeRoof=Number(completedRun?.plan?.parameters?.roof_reflectance_pp)>0;
    ids=activeTree&&activeRoof?(data.eligible_cell_ids_union||[])
      :activeTree?(data.eligible_cell_ids_tree||[])
      :activeRoof?(data.eligible_cell_ids_roof||[])
      :[];
   }else ids=data.eligible_cell_ids||[];
   citywideEligibleIds=new Set(ids.map(String));
   citywideEligibleCacheKey=key;
   return citywideEligibleIds;
  })
  .finally(()=>{citywideEligiblePromise=null;citywideEligiblePromiseKey=null;});
 return citywideEligiblePromise;
}

function fmtPct(v){return Number.isFinite(v)?E.number(v,1)+'%':'—';}
function fmtPP(v){return Number.isFinite(v)?E.number(v,Number.isInteger(v)?0:4).replace(/(\.\d*?[1-9])0+$|\.0+$/,'$1'):'—';}
function fmtCount(v){return Number.isFinite(v)?E.number(v,0):'—';}
function fmtTemp(v){return Number.isFinite(v)?E.deltaLST(v)+' °C':'—';}

function renderSummary(){
 const plan=completedRun.plan,m=completedRun.scenario_meta,isCustom=plan.type==='custom';
 $('comparisonExtent').textContent=E.t(plan.scope==='area'?'extentArea':'extentAll');
 $('scenarioDisclaimer').textContent=E.t('scenarioDisclaimer_'+SC.labelSuffixForType(plan.type));
 $('chipRequested').textContent=isCustom
  ?`${E.t('treeShort')} +${fmtPP(m.requested_tree_increase_pp)} · ${E.t('roofShort')} +${fmtPP(m.requested_roof_reflectance_pp)} ${E.t('ppUnit')}`
  :`${fmtPP(m.requested_increment_pp)} ${E.t('ppUnit')}`;
 const plain=$('plainResultText');
 if(m.n_modified_cells===0)plain.textContent=E.lang==='ar'?'لم تتغير مدخلات أي خلية في هذا التشغيل؛ النتيجة الحرارية هي خط الأساس نفسه.':'No cells were modified in this run; the temperature result is the unchanged baseline.';
 else{const d=m.mean_delta_lst_c_modified_cells;plain.textContent=E.lang==='ar'?`تم تعديل ${fmtCount(m.n_modified_cells)} من ${fmtCount(m.n_selected_cells)} خلية. متوسط حرارة السطح داخل الخلايا المعدلة ${d<0?'انخفض':'ارتفع'} بمقدار ${fmtTemp(Math.abs(d))} حسب النموذج. النتائج تخص ${plan.scope==='area'?'المستطيل المؤكد':'كامل منطقة الدراسة'}، وليست عددًا من الأشجار المزروعة.`:`Modified ${fmtCount(m.n_modified_cells)} of ${fmtCount(m.n_selected_cells)} cells. Their mean surface temperature is predicted to ${d<0?'decrease':'increase'} by ${fmtTemp(Math.abs(d))}. Results cover ${plan.scope==='area'?'the confirmed rectangle':'the entire study area'}, not a count of planted trees.`;}
 // ONE shared classifier (scenario-core.js runOutcome) decides which of the
 // five distinct outcomes this run had -- never a bare "applied/not applied"
 // boolean, and never "applied" unless cells were actually modified AND the
 // prediction changed. See its docstring for why zero-control / zero-treated
 // / no-eligible / no-change are kept apart.
 const chip=$('chipApplied'),chipText=$('chipAppliedText');
 chip.classList.remove('chip-applied','chip-not-applied');
 const outcome=SC.runOutcome(m,plan);
 chipText.textContent=E.t('outcome_'+outcome);
 chip.classList.add(outcome==='applied'?'chip-applied':'chip-not-applied');
 const why=$('outcomeExplain');
 if(why){const key='outcomeExplain_'+outcome;const text=E.t(key);why.textContent=text===key?'':text;why.hidden=!why.textContent;}
}

function renderPrimary(){
 const cells=displayResult.features.map(f=>f.properties).filter(p=>Number.isFinite(p.lst_before)&&p.in_scope&&Number.isFinite(p.lst_after));
 const a=cells.reduce((s,p)=>s+p.area_km2,0),mean=k=>a?cells.reduce((s,p)=>s+p[k]*p.area_km2,0)/a:NaN;
 $('meanBefore').textContent=E.number(mean('lst_before'));
 $('meanAfter').textContent=E.number(mean('lst_after'));
 $('meanChange').textContent=fmtTemp(mean('lst_change'));
 $('affectedArea').textContent=E.number(cells.filter(p=>Math.abs(p.lst_change)>1e-6).reduce((s,p)=>s+p.area_km2,0),2);
 $('resultsMeta').textContent=`${E.number(cells.length,0)} ${E.t('matched')}`;
 const m=completedRun.scenario_meta;
 /* The ONE primary temperature-change metric: named direction, not a bare
    signed number. Every other temperature figure on this page (meanChange
    above, the detail/compare tables, the cell inspector, exports) keeps the
    signed deltaLST form on purpose. */
 $('meanChangeModified').textContent=m.n_modified_cells?E.deltaHeadline(m.mean_delta_lst_c_modified_cells):'—';
 $('statModifiedArea').textContent=`${E.number(m.modified_area_km2,2)} ${E.t('km')}`;
}

function renderDetail(){
 const m=completedRun.scenario_meta,isCustom=completedRun.plan.type==='custom';
 $('greeningDetailCard').hidden=isCustom;
 $('customDetailCard').hidden=!isCustom;
 if(isCustom){renderCustomDetail(m);return;}
 $('statEligibleLabel').textContent=E.t('statEligibleLabel_'+SC.labelSuffixForType(completedRun.plan.type));
 $('statSelected').textContent=fmtCount(m.n_selected_cells);
 $('statEligible').textContent=fmtCount(m.n_eligible_cells);
 $('statModified').textContent=fmtCount(m.n_modified_cells);
 $('statRequested').textContent=`${fmtPP(m.requested_increment_pp)} ${E.t('ppUnit')}`;
 $('statActual').textContent=m.n_modified_cells?`${fmtPP(appliedPP(m))} ${E.t('ppUnit')}`:'—';
 $('noEligibleNotice').hidden=m.n_eligible_cells!==0;
 if(m.n_eligible_cells===0)$('noEligibleNotice').textContent=E.t('noEligibleCells_'+SC.labelSuffixForType(completedRun.plan.type));
 $('capacityNotice').hidden=!m.n_capacity_limited_cells;
 if(m.n_capacity_limited_cells)$('capacityNotice').textContent=E.t('capacityLimitedNotice').replace('{n}',fmtCount(m.n_capacity_limited_cells));
 renderCoolroofCoverage(m,completedRun.plan.type);
 renderPavementCoverage(m,completedRun.plan.type);
}

/* EXPLORATORY reflective-pavement run detail: always-visible exploratory
   reminder (never just in help text that is easy to miss), treated-share/
   heat-priority summary, and the estimated vs assumed-treated pavement AREA
   -- same transparency convention as cool roofs' own area breakdown, using
   pavement's own field names (estimated_pavement_area_km2_modified, no
   data_mode/fallback concept -- see backend/engine.py). No-op for every
   other type (elements stay hidden). */
function renderPavementCoverage(m,type){
 const expl=$('pavementExploratoryNotice'),notice=$('pavementCoverageNotice'),grid=$('pavementAreaGrid');
 if(type!=='pavement'){expl.hidden=true;notice.hidden=true;grid.hidden=true;return;}
 expl.hidden=false;
 expl.textContent=E.t('pavementExploratoryNoticeText');
 const hotLabel=m.prioritize_hottest_20pct?E.t('yes'):E.t('no');
 notice.hidden=false;
 notice.textContent=E.t('pavementCoverageNoticeText').replace('{treated}',fmtPct(m.treated_fraction_pct)).replace('{hot}',hotLabel);
 grid.hidden=!m.n_modified_cells;
 if(m.n_modified_cells){
  $('pavementEstimatedArea').textContent=`${E.number(m.estimated_pavement_area_km2_modified,4)} ${E.t('km')}`;
  $('pavementTreatedArea').textContent=`${E.number(m.assumed_treated_pavement_area_km2_modified,4)} ${E.t('km')}`;
  // Count cells, within the selected extent, that GHS-BUILT-C never classified at all --
  // distinct from a classified zero-pavement cell (see 'pavement_unavailable' in
  // dist/inline-comparison.js, which uses the identical in_scope+data_coverage_status
  // filter to show these same cells on the map).
  const nUnavailable=displayResult.features.filter(f=>f.properties.in_scope&&f.properties.data_coverage_status&&f.properties.data_coverage_status!=='classified').length;
  $('pavementUnavailableCount').textContent=fmtCount(nUnavailable);
 }
}

/* Combined ("custom") scenario detail: both components' requested/applied
   values, independently-reported eligible/modified counts (tree, roof,
   both, union -- never summed without removing the overlap, matching
   backend/engine.py's custom_eligibility_breakdown), capacity limits per
   component, and roof data-coverage/fallback provenance -- the SAME
   transparency the standalone cool-roof card gives, not discarded just
   because this run also has a tree component. */
function renderCustomDetail(m){
 $('customTreeRequested').textContent=m.requested_tree_increase_pp>0
  ?`${E.t('treeShort')}: +${fmtPP(m.requested_tree_increase_pp)} ${E.t('ppUnit')} (${E.t('customApplied')}: +${fmtPP(m.mean_actual_delta_tree_pp_modified)})`
  :E.t('customComponentDisabled');
 $('customRoofRequested').textContent=m.requested_roof_reflectance_pp>0
  ?`${E.t('roofShort')}: +${fmtPP(m.requested_roof_reflectance_pp)} (${E.t('customApplied')}: +${fmtPP(m.mean_applied_increment_pp_modified_roof)})`
  :E.t('customComponentDisabled');
 $('customStatSelected').textContent=fmtCount(m.n_selected_cells);
 $('customStatModifiedUnion').textContent=fmtCount(m.n_modified_cells);
 $('customStatEligibleTree').textContent=fmtCount(m.n_eligible_cells_tree);
 $('customStatEligibleRoof').textContent=fmtCount(m.n_eligible_cells_roof);
 $('customStatModifiedTree').textContent=fmtCount(m.n_modified_cells_tree);
 $('customStatModifiedRoof').textContent=fmtCount(m.n_modified_cells_roof);
 $('customStatModifiedBoth').textContent=fmtCount(m.n_modified_cells_both);
 const actualParts=[];
 if(m.requested_tree_increase_pp>0)actualParts.push(`${E.t('treeShort')} +${fmtPP(m.mean_actual_delta_tree_pp_modified)}`);
 if(m.requested_roof_reflectance_pp>0)actualParts.push(`${E.t('roofShort')} +${fmtPP(m.mean_applied_increment_pp_modified_roof)}`);
 $('customStatActual').textContent=actualParts.length?actualParts.join(' · '):'—';

 const noEligible=m.n_eligible_cells_tree===0&&m.n_eligible_cells_roof===0;
 $('customNoEligibleNotice').hidden=!noEligible;
 if(noEligible)$('customNoEligibleNotice').textContent=E.t('noEligibleCells_custom');

 const capParts=[];
 if(m.n_capacity_limited_cells_tree)capParts.push(E.t('capacityLimitedNotice').replace('{n}',fmtCount(m.n_capacity_limited_cells_tree))+` (${E.t('treeShort')})`);
 if(m.n_capacity_limited_cells_roof)capParts.push(E.t('capacityLimitedNotice').replace('{n}',fmtCount(m.n_capacity_limited_cells_roof))+` (${E.t('roofShort')})`);
 $('customCapacityNotice').hidden=!capParts.length;
 if(capParts.length)$('customCapacityNotice').textContent=capParts.join(' · ');

 // Roof data-coverage/fallback provenance -- shown only if the roof component is active.
 const roofActive=m.requested_roof_reflectance_pp>0;
 $('customRoofCoverageNotice').hidden=!roofActive;
 if(roofActive){
  const modeLabel=m.data_mode==='exploratory'?E.t('dataMode_exploratory'):E.t('dataMode_standard');
  const hotLabel=m.prioritize_hottest_20pct?E.t('yes'):E.t('no');
  $('customRoofCoverageNotice').textContent=E.t('customRoofCoverageNoticeText')
   .replace('{mode}',modeLabel).replace('{treated}',fmtPct(m.treated_fraction_pct)).replace('{hot}',hotLabel);
 }
 const usedFallback=m.n_modified_cells_using_fallback_roof||0;
 $('customRoofFallbackNotice').hidden=!usedFallback;
 if(usedFallback)$('customRoofFallbackNotice').textContent=E.t('coolroofFallbackNoticeText').replace('{n}',fmtCount(usedFallback)).replace('{total}',fmtCount(m.n_modified_cells_roof));
}

/* Section 7 requirement: source coverage and fallback usage for a cool-roof
   run must be visible IN THE DASHBOARD, not only in the API response. Shows
   data_mode/treated_fraction/heat-priority, how many modified cells used
   the literature fallback vs measured data, and the estimated vs
   assumed-treated roof AREA -- explicitly distinct from the grid-cell
   "modified area" already shown above (never implying the full cell was
   roof, let alone treated roof). No-op for greening (elements stay hidden). */
function renderCoolroofCoverage(m,type){
 const notice=$('coolroofCoverageNotice'),fb=$('coolroofFallbackNotice'),grid=$('coolroofAreaGrid');
 if(type!=='cool-roofs'){notice.hidden=true;fb.hidden=true;grid.hidden=true;return;}
 const modeLabel=m.data_mode==='exploratory'?E.t('dataMode_exploratory'):E.t('dataMode_standard');
 const hotLabel=m.prioritize_hottest_20pct?E.t('yes'):E.t('no');
 notice.hidden=false;
 notice.textContent=E.t('coolroofCoverageNoticeText')
  .replace('{mode}',modeLabel).replace('{treated}',fmtPct(m.treated_fraction_pct)).replace('{hot}',hotLabel)
  .replace('{dataAvail}',fmtCount(m.n_data_available_cells)).replace('{positiveRoof}',fmtCount(m.n_positive_roof_area_cells));
 const usedFallback=m.n_modified_cells_using_fallback||0;
 fb.hidden=!usedFallback;
 if(usedFallback)fb.textContent=E.t('coolroofFallbackNoticeText').replace('{n}',fmtCount(usedFallback)).replace('{total}',fmtCount(m.n_modified_cells));
 grid.hidden=!m.n_modified_cells;
 if(m.n_modified_cells){
  $('coolroofEstimatedRoofAreaLabel').textContent=E.t('coolroofEstimatedRoofAreaLabel');
  $('coolroofTreatedRoofAreaLabel').textContent=E.t('coolroofTreatedRoofAreaLabel');
  $('coolroofEstimatedRoofArea').textContent=`${E.number(m.estimated_roof_area_km2_modified,4)} ${E.t('km')}`;
  $('coolroofTreatedRoofArea').textContent=`${E.number(m.assumed_treated_roof_area_km2_modified,4)} ${E.t('km')}`;
 }
}

function renderReliability(){
 const m=completedRun.scenario_meta;
 $('statSupport').textContent=E.lang==='ar'?`${fmtCount(m.n_low_support_modified)} ضعيفة · ${fmtCount(m.n_very_low_support_modified)} ضعيفة جدًا (${m.n_modified_cells?fmtPct(100*(m.n_low_support_modified+m.n_very_low_support_modified)/m.n_modified_cells):'—'})`:`${fmtCount(m.n_low_support_modified)} low · ${fmtCount(m.n_very_low_support_modified)} very low (${m.n_modified_cells?fmtPct(100*(m.n_low_support_modified+m.n_very_low_support_modified)/m.n_modified_cells):'—'})`;
 $('statWarming').textContent=fmtCount(m.n_warming_modified);
 {const suffixed='policyTier_'+m.policy_tier+'_'+SC.labelSuffixForType(completedRun.plan.type);$('policyNotice').textContent=words_has(suffixed)?E.t(suffixed):E.t('policyTier_'+m.policy_tier);}
 $('reliabilityCautions').innerHTML='';
}

/* Population is a SEPARATE residential exposure-context layer -- it never
   feeds the scenario's physical eligibility/applicability, and this card
   never implies a measured heat-exposure or health outcome (see the
   disclaimer text, always shown, never hidden behind a details toggle).
   Hidden entirely (not shown as zeros) when the backend's population layer
   was not built -- see backend/engine.py POPULATION EXPOSURE LAYER /
   DATA_SOURCES.md section 8.

   FIXED 2026-10-28: this card used to re-fetch the baseline-hot-threshold
   figure from /api/population on every page load (see INTEGRATION.md's
   dated phase history) -- a second, separate network call for a value that
   should have been part of the one immutable run snapshot, meaning it (a)
   required the backend to be reachable just to VIEW an already-completed
   run, (b) could not be exported, and (c) was never guaranteed to still
   describe the same run after a saved-run schema change. The backend's
   population_summary (engine.py's _population_scenario_summary,
   population-v3) now computes and SAVES the hot-threshold figures at run
   time, so this card renders entirely from the saved snapshot, offline-safe,
   with nothing refetched. */
function renderPopulation(){
 const card=$('populationCard'),p=completedRun.population_summary;
 if(!p||!p.available){card.hidden=true;return;}
 card.hidden=false;
 $('populationSelected').textContent=fmtCount(p.resident_population_est_selected);
 // baseline_hot_threshold_c/resident_population_est_selected_at_or_above_hot_threshold
 // are present on every run saved from 2026-10-28 onward (population-v3); an
 // older saved run predating that field is handled explicitly (em dash), not
 // silently shown as zero -- see the version-incompatibility banner in
 // boot(), which already flags such runs on load via engine_methodology_version.
 $('populationHot').textContent=Number.isFinite(p.resident_population_est_selected_at_or_above_hot_threshold)
  ?`${fmtCount(p.resident_population_est_selected_at_or_above_hot_threshold)} (${E.number(p.baseline_hot_threshold_c,1)}°C+)`:'—';
 $('populationCooling').textContent=fmtCount(p.resident_population_in_cooling_cells);
 $('populationWarming').textContent=fmtCount(p.resident_population_in_warming_cells);
 $('populationWeightedMean').textContent=p.n_modified_cells?fmtTemp(p.population_weighted_mean_delta_lst_c_modified_cells):'—';
 // Area-weighted settled-land share, computed server-side -- NOT a "data coverage" figure (every
 // cell has a valid, loader-validated classification either way; see populationCoverageNote).
 $('populationCoverage').textContent=p.pct_selected_area_settled!==null&&p.pct_selected_area_settled!==undefined
  ?`${fmtPct(p.pct_selected_area_settled)} (${fmtCount(p.n_selected_cells_with_any_settled_area)}/${fmtCount(p.n_selected_cells)} ${E.lang==='ar'?'خلية':'cells'})`:'—';
 $('populationNote').textContent=(E.lang==='ar'
  ?`بيانات السكان لعام ${p.population_data_year} (ويرلدبوب)، لا تطابق زمنيًا فترة حرارة السطح 2021–2025.`
  :`Population data year ${p.population_data_year} (WorldPop); does not temporally match the 2021-2025 LST baseline.`)
  +' '+E.t('populationCoverageNote');
}

function words_has(key){return E.t(key)!==key;}
/* Reads the "mean actually-applied increment" regardless of which backend
   field name reported it -- greening's mean_actual_delta_tree_pp_modified
   is an accurately-named tree-specific field (kept as-is), cool-roofs
   reports mean_applied_increment_pp_modified (COOLROOF_SCHEMA_VERSION=2).
   Exactly one of the two is ever present on a given scenario_meta/evidence
   object. */
function appliedPP(obj){return obj?.mean_applied_increment_pp_modified??obj?.mean_actual_delta_tree_pp_modified;}
function appliedPPEvidence(e){return e?.mean_applied??e?.mean_actual;}
function recPlaceholders(code,e){e=e||{};switch(code){
 case 'no_eligible_cells':return {count:fmtCount(e.top_reason_count),selected:fmtCount(e.n_selected),reason:e.top_reason?E.t('exclusionReason_'+e.top_reason):'—'};
 case 'zero_increment':return {};
 case 'few_eligible_cells':return {pct:fmtPct(e.pct_eligible),eligible:fmtCount(e.n_eligible),selected:fmtCount(e.n_selected),meanSelected:fmtTemp(e.mean_change_selected),meanModified:fmtTemp(e.mean_change_modified)};
 case 'capacity_limited':return {capped:fmtCount(e.n_capacity_limited),modified:fmtCount(e.n_modified),requested:fmtPP(e.requested),actual:fmtPP(appliedPPEvidence(e)),alt:fmtPP(e.safe_alt_pp)};
 case 'low_support_share':return {pct:fmtPct(e.pct),low:fmtCount(e.n_low),vlow:fmtCount(e.n_very_low),alt:fmtPP(e.reduced_alt_pp),altPct:fmtPct(e.alternative_low_support_pct)};
 case 'warming_detected':return {n:fmtCount(e.n_warming),modified:fmtCount(e.n_modified)};
 case 'nonmonotonic_detected':return {n:fmtCount(e.n_cells),current:fmtPP(e.current_pp),alt:fmtPP(e.alt_pp),higher:fmtPP(e.higher_pp??Math.max(e.current_pp,e.alt_pp)),lower:fmtPP(e.lower_pp??Math.min(e.current_pp,e.alt_pp))};
 case 'exploratory_value':return {requested:fmtPP(e.requested),range:fmtPP(e.interp_range)};
 case 'diluted_average':return {meanSelected:fmtTemp(e.mean_selected),meanModified:fmtTemp(e.mean_modified),modified:fmtCount(e.n_modified),selected:fmtCount(e.n_selected)};
 case 'no_concerns':return {modified:fmtCount(e.n_modified)};
 default:return {};
}}
function fillTemplate(str,vals){return (str||'').replace(/\{(\w+)\}/g,(m,k)=>vals[k]??m);}

function renderSuggestions(){
 const box=$('suggestionCards');window.HeatInlineComparison?.closeWithin(box);box.innerHTML='';
 if(!completedRun.suggestions)return;
 const {recommendations,alternatives}=completedRun.suggestions;
 const priority={no_eligible_cells:0,zero_increment:0,low_support_share:1,warming_detected:2,nonmonotonic_detected:3,few_eligible_cells:4,diluted_average:4,capacity_limited:5,exploratory_value:1,no_concerns:6};
 const ordered=[...recommendations].sort((a,b)=>(priority[a.code]??5)-(priority[b.code]??5));
 const cards=ordered.map(r=>{
  const vals=recPlaceholders(r.code,r.evidence);
  const finding=fillTemplate(E.t('rec_'+r.code+'_finding'),vals);
  const evidenceKey='rec_'+r.code+'_evidence';
  let evidence=words_has(evidenceKey)?fillTemplate(E.t(evidenceKey),vals):'';if(r.code==='low_support_share')evidence+=' '+(r.evidence.reduced_alt_pp!=null?fillTemplate(E.t('rec_low_support_better'),vals):E.t('noAlternative'));
  let actionsHtml='';
  if(r.action==='edit_area')actionsHtml=`<button type="button" data-rec-action="edit_area">${E.esc(E.t('actionEditArea'))}</button>`;
  else if(r.action==='inspect_modified')actionsHtml=`<button type="button" data-rec-action="inspect_modified">${E.esc(E.t('actionInspectModified'))}</button>`;
  else if(r.action==='inspect_warming')actionsHtml=`<button type="button" data-rec-action="inspect_warming">${E.esc(E.t('actionInspectWarming'))}</button>`;
  else if(r.action==='compare_alternative'&&r.alt_rule){
   const alt=(alternatives||[]).find(a=>r.alt_id?a.alternative_id===r.alt_id:a.rule===r.alt_rule&&(!Number.isFinite(r.evidence?.alt_pp)||a.requested_increment_pp===r.evidence.alt_pp));
   if(alt)actionsHtml=`<button type="button" data-rec-action="compare" data-alt-id="${E.esc(alt.alternative_id)}">${E.esc(E.t('actionCompareAlternative').replace('{pp}',fmtPP(alt.requested_increment_pp)))}</button>`;
  }
  return `<div class="suggestion-card sev-${E.esc(r.severity)}"><p class="suggestion-finding">${E.esc(finding)}</p>${evidence?`<p class="suggestion-evidence">${E.esc(evidence)}</p>`:''}${actionsHtml?`<div class="suggestion-actions">${actionsHtml}</div>`:''}</div>`;
 });
 box.innerHTML=cards[0]||'';if(cards.length>1)box.insertAdjacentHTML('beforeend',`<details class="other-findings"><summary>${E.esc(E.t('moreFindings'))} (${cards.length-1})</summary>${cards.slice(1).join('')}</details>`);
}

function openCompare(alt){
 const m=completedRun.scenario_meta;
 $('compareRuleText').textContent=words_has('compareRule_'+alt.rule)?E.t('compareRule_'+alt.rule):'';
 const lowPct=o=>o&&o.n_modified_cells?fmtPct(100*(o.n_low_support_modified+o.n_very_low_support_modified)/o.n_modified_cells):'—';
 const rows=[
  [E.t('compareRowRequested'),`${fmtPP(m.requested_increment_pp)} ${E.t('ppUnit')}`,`${fmtPP(alt.requested_increment_pp)} ${E.t('ppUnit')}`],
  [E.t('compareRowActual'),m.n_modified_cells?`${fmtPP(appliedPP(m))} ${E.t('ppUnit')}`:'—',alt.n_modified_cells?`${fmtPP(appliedPP(alt))} ${E.t('ppUnit')}`:'—'],
  [E.t('compareRowMeanModified'),m.n_modified_cells?fmtTemp(m.mean_delta_lst_c_modified_cells):'—',alt.n_modified_cells?fmtTemp(alt.mean_delta_lst_c_modified_cells):'—'],
  [E.t('compareRowWarming'),fmtCount(m.n_warming_modified),fmtCount(alt.n_warming_modified)],
  [E.t('compareRowLowSupport'),lowPct(m),lowPct(alt)],
  [E.t('compareRowCapacity'),fmtCount(m.n_capacity_limited_cells),fmtCount(alt.n_capacity_limited_cells)],
 ];
 $('compareBody').innerHTML=`<table class="compare-table"><thead><tr><th></th><th>${E.esc(E.t('compareColCurrent'))}</th><th>${E.esc(E.t('compareColAlternative'))}</th></tr></thead><tbody>${rows.map(([label,a,b])=>`<tr><td>${E.esc(label)}</td><td><strong>${E.esc(a)}</strong></td><td><strong>${E.esc(b)}</strong></td></tr>`).join('')}</tbody></table>`;
 $('applyStatus').textContent='';
 $('applyAlternative').dataset.pp=alt.requested_increment_pp;
 $('applyAlternative').disabled=busy;
 $('compareDialog').showModal();
}

function renderAll(){renderSummary();renderPrimary();renderDetail();renderReliability();renderSuggestions();renderPopulation();}

function updateStaleBanner(){
 const stale=!!(draftPlan&&completedRun&&!SC.isSamePlanForRun(completedRun.plan,draftPlan));
 $('staleRunBanner').hidden=!stale;
 if(stale)$('staleRunBanner').textContent=E.t('staleRunNotice').replace('{pp}',fmtPP(completedRun.plan?.parameters?.[SC.paramKeyForType(completedRun.plan?.type)]));
}

/* Single place that shows any of the "can't just show results" states:
   nothing has ever been run, the stored run no longer resolves locally, it
   was computed by an earlier model/data version, or an unexpected (likely
   transient) error occurred while reading/merging it. `mode:'nav'` sends
   the action button to the map; `mode:'retry'` re-attempts boot(). */
function showStatus(titleKey,textKey,mode){
 $('resultsLoading').hidden=true;$('resultsGrid').hidden=true;$('staleRunBanner').hidden=true;$('versionUnverifiedBanner').hidden=true;
 $('resultsError').hidden=false;
 $('resultsErrorTitle').textContent=titleKey?E.t(titleKey):'';
 $('resultsErrorText').textContent=textKey?E.t(textKey):'';
 const btn=$('resultsErrorAction');
 btn.textContent=E.t(mode==='retry'?'retry':'goRunScenario');
 btn.onclick=mode==='retry'?boot:()=>{location.href='simulate.html';};
}

async function boot(){
 $('resultsLoading').hidden=false;$('resultsError').hidden=true;$('resultsGrid').hidden=true;$('staleRunBanner').hidden=true;$('versionUnverifiedBanner').hidden=true;
 completedRun=null;displayResult=null;
 const runId=sessionStorage.getItem('heat-active-run-id');
 if(!runId){showStatus('runMissingTitle','runMissingText','nav');return;}
 let run;
 try{
  run=await HeatRunStore.getRun(runId);
 }catch(e){
  console.error('Could not read the saved run',e);
  showStatus(null,null,'retry');$('resultsErrorText').textContent=E.t('resultsLoadError');
  return;
 }
 if(!run){sessionStorage.removeItem('heat-active-run-id');showStatus('runUnavailableTitle','runUnavailableText','nav');return;}
 const versionCheck=await SC.checkVersionCompatibility(run);
 if(versionCheck==='incompatible'){
  sessionStorage.removeItem('heat-active-run-id');
  showStatus('runIncompatibleTitle','runIncompatibleText','nav');
  return;
 }
 $('versionUnverifiedBanner').hidden=versionCheck!=='unverified';
 if(versionCheck==='unverified')$('versionUnverifiedBanner').textContent=E.t('versionUnverifiedNote');
 try{
  baseline=SC.validate(await HeatAdapter.baseline());
  displayResult=SC.mergeRun(baseline,run.plan,run.features);
 }catch(e){
  console.error('Results load failed',e);
  showStatus(null,null,'retry');$('resultsErrorText').textContent=(e&&e.message)?e.message:E.t('error');
  return;
 }
 completedRun=run;
 colorScale();
 $('scenarioTitle').textContent=run.plan.name;
 renderAll();
 updateStaleBanner();
 $('resultsLoading').hidden=true;$('resultsGrid').hidden=false;
 $('exportCsv').disabled=false;$('export').disabled=false;$('exportHint').textContent=E.t('exportReady');
 ensureCitywideEligibleIds().catch(e=>console.warn(e.message));
}

/* Applying an alternative is its own guarded request, exactly like a fresh
   run on the map page: an immutable snapshot built from the CURRENTLY
   active completed run (never the possibly-stale page-load draft), a
   token that supersedes any earlier pending apply, and a response that is
   only committed after it is confirmed to answer this exact request. A
   failure leaves `completedRun` -- and therefore every display and every
   export -- exactly as it was. */
async function applyAlternative(altPp){
 if(busy){$('applyStatus').textContent=E.t('runPendingBusy');return;}
 const base=completedRun;
 const requestSnapshot={...SC.snapshotPlan(base.plan),parameters:{...base.plan.parameters,[SC.paramKeyForType(base.plan.type)]:altPp}};
 const myToken=++pendingToken;
 busy=true;$('applyAlternative').disabled=true;$('applyStatus').textContent=E.t('applyingAlternative');
 try{
  const data=await HeatAdapter.scenario(requestSnapshot.type,requestSnapshot);
  if(myToken!==pendingToken){console.warn('Apply-alternative response ignored: superseded by a newer request.');return;}
  const expected=SC.expectedSelection(baseline,requestSnapshot);
  if(!SC.responseMatchesRequest(data.scenario_meta,requestSnapshot,expected.count))throw Error(E.t('error'));
  const validated=SC.validate(data,true);
  SC.validateResponseSelection(validated.features,expected);
  /* Build the full candidate (run + merged display data) in locals first;
     only commit atomically once mergeRun has also succeeded, so a response
     that merges against the wrong cells can never leave completedRun and
     the on-screen/exported data disagreeing with each other. */
  const candidateRun={run_id:SC.genRunId(),createdAt:Date.now(),plan:requestSnapshot,scenario_meta:data.scenario_meta,suggestions:data.suggestions,population_summary:data.population_summary,features:validated.features};
  const candidateDisplay=SC.mergeRun(baseline,candidateRun.plan,candidateRun.features);
  completedRun=candidateRun;displayResult=candidateDisplay;
  colorScale();
  sessionStorage.setItem('heat-active-run-id',candidateRun.run_id);
  $('compareDialog').close();
  $('scenarioTitle').textContent=candidateRun.plan.name;
  renderAll();
  updateStaleBanner();
  $('downloadStatus').textContent='';
  try{await HeatRunStore.saveRun(candidateRun);}catch(e){console.error('Persisting run failed',e);$('downloadStatus').textContent=E.t('persistFailed');}
 }catch(e){
  if(myToken!==pendingToken)return;
  console.error('Apply alternative failed',e);
  $('applyStatus').textContent=E.t('applyFailedKeep').replace('{pp}',fmtPP(altPp)).replace('{current}',fmtPP(base.scenario_meta.requested_increment_pp));
 }finally{
  if(myToken===pendingToken){busy=false;$('applyAlternative').disabled=false;}
 }
}

$('exportCsv').onclick=()=>{if(!completedRun)return;HeatDownloads.download(HeatDownloads.csv({features:displayResult.features,scenario:completedRun.plan,scenario_meta:completedRun.scenario_meta,population_summary:completedRun.population_summary}),'amman-heat-results.csv','text/csv;charset=utf-8');};
$('export').onclick=()=>{if(!completedRun)return;HeatDownloads.download(JSON.stringify({type:'FeatureCollection',scenario:completedRun.plan,scenario_meta:completedRun.scenario_meta,suggestions:completedRun.suggestions,population_summary:completedRun.population_summary,features:displayResult.features}),'amman-heat-results.geojson','application/geo+json');};
$('downloadPlan').onclick=()=>{if(!completedRun)return;HeatDownloads.plan(completedRun.plan,{scenario_meta:completedRun.scenario_meta,suggestions:completedRun.suggestions,population_summary:completedRun.population_summary});};

document.addEventListener('heat-language',()=>{window.HeatInlineComparison?.close();$('compareDialog')?.close();if(completedRun)renderAll();});

$('resultsGrid').addEventListener('click',e=>{
 const hlBtn=e.target.closest('.map-link-btn[data-highlight]');
 if(hlBtn){window.HeatInlineComparison.open(hlBtn.dataset.highlight,hlBtn);return;}
 const btn=e.target.closest('button[data-rec-action]');if(!btn)return;
 const act=btn.dataset.recAction;
 if(act==='edit_area'){sessionStorage.setItem('heat-auto-edit-area','1');location.href='simulate.html';}
 else if(act==='inspect_modified')window.HeatInlineComparison.open('modified',btn);
 else if(act==='inspect_warming')window.HeatInlineComparison.open('warming',btn);
 else if(act==='compare'){const alt=completedRun?.suggestions?.alternatives?.find(a=>a.alternative_id===btn.dataset.altId);if(alt)openCompare(alt);}
});
$('closeCompare').onclick=()=>$('compareDialog').close();
$('cancelCompare').onclick=()=>$('compareDialog').close();
$('applyAlternative').onclick=()=>{const pp=Number($('applyAlternative').dataset.pp);if(!Number.isFinite(pp))return;applyAlternative(pp);};
$('compareDialog').addEventListener('click',e=>{if(e.target===$('compareDialog')){const r=$('compareDialog').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('compareDialog').close();}});

window.HeatUI={getComparisonSnapshot:()=>({baseline,result:displayResult,scale,plan:completedRun?JSON.parse(JSON.stringify(completedRun.plan)):null}),getEligibleIds:ensureCitywideEligibleIds};

boot();
})();
