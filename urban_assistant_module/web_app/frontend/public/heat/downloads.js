(()=>{
function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);const status=document.getElementById('downloadStatus');if(status)status.textContent=HeatExperience.t('downloadStarted');}
function csvCell(v){if(v==null)return '""';let s=String(v);if(typeof v==='string'&&/^[\s]*[=+\-@]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}
/* Every numeric column here is the raw value already carried on the merged
   feature/meta objects (full backend precision, e.g. lst_before/lst_after at
   6 dp) -- never a display-rounded string. Scenario-level fields
   (requested/applied increase, selected/eligible/modified counts) are
   repeated per row, matching the existing scenario_name/intervention/
   application_extent convention, since a flat CSV has no separate header
   section. applied_increment_pp/mean_applied_increment_pp_modified replace
   the prior delta_tree_pp_actual/mean_actual_delta_tree_pp_modified names
   for cool-roof exports (COOLROOF_SCHEMA_VERSION=2 -- those names were a
   misleading reuse of tree-specific wording for a roof scenario); greening
   exports are unaffected (the merged property is normalised to the same
   applied_increment_pp name on both, see scenario-core.js mergeRun).
   The full prose disclaimer text (scenario_meta.disclaimer,
   population_summary.disclaimer/population_source) is DELIBERATELY NOT a
   column here -- repeating a multi-sentence paragraph on every one of up to
   41,524 rows made the file harder to read without adding information. That
   text is still exported in full, once, by HeatDownloads.plan() below
   (amman-heat-scenario.json, downloaded via the same "export" action on the
   results page) -- see exportHint/downloadStarted in dist/experience.js for
   the on-page text pointing users there. */
function appliedPPMeta(m){return m.mean_applied_increment_pp_modified??m.mean_actual_delta_tree_pp_modified;}
function csv(result){
 const m=result.scenario_meta||{};
 const ps=result.population_summary||null;
 const isCoolroof=result.scenario.type==='cool-roofs';
 const isCustom=result.scenario.type==='custom';
 const isPavement=result.scenario.type==='pavement';
 // `eligible` here is ACTIVE-only for a custom run (see scenario-core.js
 // mergeRun) -- "eligible for a component this run actually requested at a
 // nonzero increment" -- and POTENTIAL (the only meaning that applies) for
 // trees/cool-roofs. For the full potential/structural split by component,
 // see customCellCols' eligible_tree/eligible_roof/eligible_union below.
 const baseCols=['cell_id','lst_before','lst_after','lst_change','area_km2','in_scope','ndvi','eligible','modified','applied_increment_pp','support_class'];
 const coolroofCellCols=['data_coverage_status','estimated_roof_fraction','used_fallback','applied_albedo_change'];
 // EXPLORATORY reflective-pavement per-cell columns -- same shape as cool-roof's
 // (same albedo-change mechanism) but with pavement's own field names and no
 // `used_fallback` (no partial-coverage/fallback concept for this layer).
 const pavementCellCols=['data_coverage_status','estimated_pavement_fraction','applied_albedo_change'];
 // Custom (combined) per-cell columns -- roof provenance fields reuse the same
 // meaning as coolroofCellCols above (roof_-prefixed since a custom row can also
 // carry tree-component data), plus the two independent modified flags -- never
 // discarded when combining interventions. eligible_tree/eligible_roof/eligible_union
 // are POTENTIAL eligibility (structural, independent of whether that component was
 // actually requested at a nonzero increment in THIS run) -- see the base `eligible`
 // column's own distinct, ACTIVE-only meaning documented at baseCols above.
 const customCellCols=['eligible_tree','eligible_roof','eligible_union','modified_tree','modified_roof','delta_tree_pp_actual','applied_reflectance_pp_actual','roof_data_coverage_status','estimated_roof_fraction','roof_used_fallback','applied_albedo_change'];
 // Per-cell population fields (units + provenance documented in the report/settings JSON export and in
 // DATA_SOURCES.md section 8): resident_population_est is a COUNT of people (not a density);
 // population_settled_pixel_coverage_fraction is a dimensionless [0,1] share of the cell classified as
 // settled by the source model (WorldPop BSGM) -- 0 means "classified unsettled", not "missing data".
 // Both are null (not 0) for every row when the population layer itself was not available for this run.
 const populationCellCols=['resident_population_est','population_settled_pixel_coverage_fraction'];
 const scenarioCols=['scenario_name','intervention','application_extent','requested_increment_pp','mean_applied_increment_pp_modified','n_selected_cells','n_eligible_cells','n_modified_cells','n_capacity_limited_cells','n_low_support_modified','n_very_low_support_modified','n_warming_modified'];
 const coolroofMetaCols=['treated_fraction_pct','data_mode','prioritize_hottest_20pct','n_data_available_cells','n_positive_roof_area_cells','estimated_roof_area_km2_modified','assumed_treated_roof_area_km2_modified','n_modified_cells_using_fallback','application_input_max_reflectance_pp'];
 // EXPLORATORY reflective-pavement scenario-level columns -- no data_mode/
 // n_data_available_cells/n_positive_roof_area_cells/n_modified_cells_using_fallback
 // (no partial-coverage concept for this layer; see backend/engine.py).
 const pavementMetaCols=['treated_fraction_pct','prioritize_hottest_20pct','estimated_pavement_area_km2_modified','assumed_treated_pavement_area_km2_modified','application_input_max_reflectance_pp','exploratory'];
 // Custom (combined) scenario-level columns -- two independent requested/applied/
 // eligible/modified/capacity figures (tree, roof) plus the union total, NEVER
 // collapsed into the single-component scenarioCols names above (which do not
 // apply to a two-component run).
 const customScenarioCols=['scenario_name','intervention','application_extent','n_selected_cells',
  'requested_tree_increase_pp','requested_roof_reflectance_pp','mean_actual_delta_tree_pp_modified','mean_applied_increment_pp_modified_roof',
  'n_eligible_cells_tree','n_eligible_cells_roof','n_modified_cells_tree','n_modified_cells_roof','n_modified_cells_both','n_modified_cells',
  'n_capacity_limited_cells_tree','n_capacity_limited_cells_roof','n_capped_by_application_limit_cells_roof',
  'treated_fraction_pct','data_mode','prioritize_hottest_20pct','n_modified_cells_using_fallback_roof',
  'estimated_roof_area_km2_modified','assumed_treated_roof_area_km2_modified',
  'n_low_support_modified','n_very_low_support_modified','n_warming_modified'];
 // Population SUMMARY (aggregate, scenario-run-level) columns -- repeated per row, same convention as
 // scenarioCols, so a flat CSV carries the full context without a separate header section. Present
 // (as explicit empty/blank values, with an explanatory flag) even when ps is null/unavailable, so the
 // column set itself is stable across exports and a missing layer is never confused with a zero value.
 // Prose fields (disclaimer, population_source) are excluded -- see the module comment above.
 const populationSummaryCols=['population_data_year','resident_population_est_selected','resident_population_est_modified_cells',
  'resident_population_in_cooling_cells','resident_population_in_warming_cells',
  'population_weighted_mean_delta_lst_c_selected_extent','population_weighted_mean_delta_lst_c_modified_cells',
  'baseline_hot_threshold_c','resident_population_est_selected_at_or_above_hot_threshold','population_available'];
 const cols=[...baseCols,...(isCoolroof?coolroofCellCols:[]),...(isPavement?pavementCellCols:[]),...(isCustom?customCellCols:[]),...populationCellCols,
  ...(isCustom?[]:scenarioCols),...(isCustom?customScenarioCols:[]),...(isCoolroof?coolroofMetaCols:[]),...(isPavement?pavementMetaCols:[]),...populationSummaryCols];
 const popSummaryRow=ps&&ps.available
  ?[ps.population_data_year,ps.resident_population_est_selected,ps.resident_population_est_modified_cells,
    ps.resident_population_in_cooling_cells,ps.resident_population_in_warming_cells,
    ps.population_weighted_mean_delta_lst_c_selected_extent,ps.population_weighted_mean_delta_lst_c_modified_cells,
    ps.baseline_hot_threshold_c,ps.resident_population_est_selected_at_or_above_hot_threshold,true]
  :['','','','','','','','','',false];
 const rows=result.features.map(f=>{
  const p=f.properties;
  const base=[p.cell_id,p.lst_before,p.lst_after,p.lst_change,p.area_km2,p.in_scope,p.ndvi,p.eligible,p.modified,p.applied_increment_pp,p.support_class];
  const cr=isCoolroof?[p.data_coverage_status,p.estimated_roof_fraction,p.used_fallback,p.applied_albedo_change]:[];
  const pv=isPavement?[p.data_coverage_status,p.estimated_pavement_fraction,p.applied_albedo_change]:[];
  const cu=isCustom?[p.eligible_tree,p.eligible_roof,p.eligible_union,p.modified_tree,p.modified_roof,p.delta_tree_pp_actual,p.applied_reflectance_pp_actual,p.roof_data_coverage_status,p.estimated_roof_fraction,p.roof_used_fallback,p.applied_albedo_change]:[];
  const popCell=[p.resident_population_est??'',p.settled_pixel_coverage_fraction??''];
  const scen=isCustom?[result.scenario.name,result.scenario.type,result.scenario.scope,m.n_selected_cells,
    m.requested_tree_increase_pp,m.requested_roof_reflectance_pp,m.mean_actual_delta_tree_pp_modified,m.mean_applied_increment_pp_modified_roof,
    m.n_eligible_cells_tree,m.n_eligible_cells_roof,m.n_modified_cells_tree,m.n_modified_cells_roof,m.n_modified_cells_both,m.n_modified_cells,
    m.n_capacity_limited_cells_tree,m.n_capacity_limited_cells_roof,m.n_capped_by_application_limit_cells_roof,
    m.treated_fraction_pct,m.data_mode,m.prioritize_hottest_20pct,m.n_modified_cells_using_fallback_roof,
    m.estimated_roof_area_km2_modified,m.assumed_treated_roof_area_km2_modified,
    m.n_low_support_modified,m.n_very_low_support_modified,m.n_warming_modified]
   :[result.scenario.name,result.scenario.type,result.scenario.scope,m.requested_increment_pp,appliedPPMeta(m),m.n_selected_cells,m.n_eligible_cells,m.n_modified_cells,m.n_capacity_limited_cells,m.n_low_support_modified,m.n_very_low_support_modified,m.n_warming_modified];
  const crm=isCoolroof?[m.treated_fraction_pct,m.data_mode,m.prioritize_hottest_20pct,m.n_data_available_cells,m.n_positive_roof_area_cells,m.estimated_roof_area_km2_modified,m.assumed_treated_roof_area_km2_modified,m.n_modified_cells_using_fallback,m.application_input_max_reflectance_pp]:[];
  const pvm=isPavement?[m.treated_fraction_pct,m.prioritize_hottest_20pct,m.estimated_pavement_area_km2_modified,m.assumed_treated_pavement_area_km2_modified,m.application_input_max_reflectance_pp,m.exploratory]:[];
  return [...base,...cr,...pv,...cu,...popCell,...scen,...crm,...pvm,...popSummaryRow].map(csvCell).join(',');
 });
 return '\uFEFF'+cols.join(',')+'\r\n'+rows.join('\r\n');
}
window.HeatDownloads={download,csv,
 /* Settings/report JSON. `lastRun` is the COMPLETED run object (scenario_meta +
    suggestions + population_summary, as saved by HeatRunStore) -- never the live
    draft or a freshly-refetched value, so an export always matches exactly what
    the results page displayed when the user clicked download. */
 plan(plan,lastRun){download(JSON.stringify(lastRun?{schema:'amman-heat-scenario/v2',...plan,last_run:{...lastRun,population_summary:lastRun.population_summary??null}}:{schema:'amman-heat-scenario/v2',...plan},null,2),'amman-heat-scenario.json','application/json;charset=utf-8');}};
})();