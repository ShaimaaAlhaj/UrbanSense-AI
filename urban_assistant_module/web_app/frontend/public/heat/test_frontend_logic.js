/* Node-runnable regression tests for the PURE frontend logic in
   dist/scenario-core.js and dist/downloads.js -- the layer where this
   session's reported defects actually lived (data loss in mergeRun, the
   union-instead-of-active eligibility bug, component-activation stripping,
   and "intervention applied" shown for a run that modified nothing).

   These are deliberately NOT browser tests: every function under test here
   is pure (no DOM, no network, no page state), which is exactly why they can
   be run deterministically in CI. Real browser behaviour (rendering, form
   validation, map interaction) is covered separately by the manual browser
   pass documented in the delivery report -- neither replaces the other.

   Run with:  node dist/test_frontend_logic.js
*/
'use strict';
const fs = require('fs');
const path = require('path');

// --- Minimal browser-shaped globals the two modules close over -------------
global.window = {};
global.document = { getElementById: () => null, createElement: () => ({ click() {}, remove() {} }) };
global.URL = { createObjectURL: () => '', revokeObjectURL: () => {} };
global.Blob = function () {};
// scenario-core uses L only inside center()/included(); the tests that touch
// `included` supply scope:'all', which short-circuits before L is read.
global.L = { latLng: (a, b) => ({ a, b }), latLngBounds: () => ({ contains: () => true }) };

const dist = __dirname;
eval(fs.readFileSync(path.join(dist, 'scenario-core.js'), 'utf8'));
eval(fs.readFileSync(path.join(dist, 'downloads.js'), 'utf8'));
const SC = window.HeatScenarioCore;
const DL = window.HeatDownloads;

let pass = 0, fail = 0;
function check(name, actual, expected) {
  const a = JSON.stringify(actual), e = JSON.stringify(expected);
  if (a === e) { pass++; console.log(`[PASS] ${name}`); }
  else { fail++; console.log(`[FAIL] ${name}\n       got      ${a}\n       expected ${e}`); }
}
function ok(name, cond, detail) {
  if (cond) { pass++; console.log(`[PASS] ${name}`); }
  else { fail++; console.log(`[FAIL] ${name}${detail ? '\n       ' + detail : ''}`); }
}
function section(t) { console.log(`\n--- ${t} ---`); }

// ===========================================================================
section('runOutcome: five distinct outcomes, never a bare applied/not-applied');
// Regression for: "A roof request with 0% treatment does not display
// 'intervention applied'", plus the surrounding zero-control / no-eligible /
// no-change cases the brief requires be told apart.
const outcomeCases = [
  ['custom zero/zero is a control run', { requested_tree_increase_pp: 0, requested_roof_reflectance_pp: 0 }, { type: 'custom' }, 'zero_control'],
  ['custom roof 20pp at 0% treated is NOT applied', { requested_tree_increase_pp: 0, requested_roof_reflectance_pp: 20, treated_fraction_pct: 0, n_eligible_cells_roof: 31986, n_modified_cells: 0 }, { type: 'custom' }, 'zero_treated'],
  ['combined: roof at 0% treated but tree active -> still applied', { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 20, treated_fraction_pct: 0, n_eligible_cells_tree: 2289, n_eligible_cells_roof: 31986, n_modified_cells: 2289, mean_delta_lst_c_modified_cells: -0.57 }, { type: 'custom' }, 'applied'],
  ['custom tree-only with zero ACTIVE eligibility', { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 0, n_eligible_cells_tree: 0, n_eligible_cells_roof: 31986, n_modified_cells: 0 }, { type: 'custom' }, 'no_eligible'],
  ['custom tree-only applied', { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 0, n_eligible_cells_tree: 2289, n_eligible_cells_roof: 31986, n_modified_cells: 2289, mean_delta_lst_c_modified_cells: -0.572 }, { type: 'custom' }, 'applied'],
  ['eligible cells exist but none modified', { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 0, n_eligible_cells_tree: 2289, n_modified_cells: 0 }, { type: 'custom' }, 'no_change'],
  ['modified but model predicted exactly zero change', { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 0, n_eligible_cells_tree: 2289, n_modified_cells: 10, mean_delta_lst_c_modified_cells: 0 }, { type: 'custom' }, 'no_change'],
  ['trees zero control', { requested_increment_pp: 0 }, { type: 'trees' }, 'zero_control'],
  ['trees applied', { requested_increment_pp: 6, n_eligible_cells: 2289, n_modified_cells: 2289, mean_delta_lst_c_modified_cells: -0.57 }, { type: 'trees' }, 'applied'],
  ['trees no eligible', { requested_increment_pp: 6, n_eligible_cells: 0, n_modified_cells: 0 }, { type: 'trees' }, 'no_eligible'],
  ['standalone cool-roof at 0% treated is NOT applied', { requested_increment_pp: 20, treated_fraction_pct: 0, n_eligible_cells: 31986, n_modified_cells: 0 }, { type: 'cool-roofs' }, 'zero_treated'],
  ['standalone cool-roof applied', { requested_increment_pp: 20, treated_fraction_pct: 100, n_eligible_cells: 31986, n_modified_cells: 31986, mean_delta_lst_c_modified_cells: -0.3 }, { type: 'cool-roofs' }, 'applied'],
  ['pavement zero control', { requested_increment_pp: 0 }, { type: 'pavement' }, 'zero_control'],
  ['pavement at 0% treated is NOT applied (same rule as cool-roofs)', { requested_increment_pp: 20, treated_fraction_pct: 0, n_eligible_cells: 4430, n_modified_cells: 0 }, { type: 'pavement' }, 'zero_treated'],
  ['pavement applied', { requested_increment_pp: 20, treated_fraction_pct: 100, n_eligible_cells: 4430, n_modified_cells: 4430, mean_delta_lst_c_modified_cells: -0.08 }, { type: 'pavement' }, 'applied'],
];
for (const [name, meta, plan, expected] of outcomeCases) check(name, SC.runOutcome(meta, plan), expected);

// ===========================================================================
section('buildCustomRequestParameters: wire payload matches the API contract');
// The backend REJECTS unknown params (backend/app.py ALLOWED_SCENARIO_PARAMS),
// so enable_tree/enable_roof must never reach it; a disabled component must
// always go out as exactly 0, never as a stale typed-in value.
const ALLOWED = ['tree_increase_pp', 'roof_reflectance_pp', 'treated_fraction_pct', 'data_mode', 'prioritize_hottest_20pct'];
{
  const out = SC.buildCustomRequestParameters({ enable_tree: true, tree_increase_pp: 6, enable_roof: false, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'exploratory', prioritize_hottest_20pct: true });
  ok('tree-only: no enable_* flags on the wire', !('enable_tree' in out) && !('enable_roof' in out));
  check('tree-only: disabled roof zeroed, stale treated_fraction omitted', out, { tree_increase_pp: 6, roof_reflectance_pp: 0, data_mode: 'exploratory', prioritize_hottest_20pct: false });
  ok('tree-only: every key is backend-allowed', Object.keys(out).every(k => ALLOWED.includes(k)), Object.keys(out).join(','));
}
{
  const out = SC.buildCustomRequestParameters({ enable_tree: false, tree_increase_pp: 6, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'standard', prioritize_hottest_20pct: true });
  check('roof-only: disabled tree zeroed, roof settings preserved', out, { tree_increase_pp: 0, roof_reflectance_pp: 20, data_mode: 'standard', prioritize_hottest_20pct: true, treated_fraction_pct: 100 });
}
{
  const out = SC.buildCustomRequestParameters({ enable_tree: false, enable_roof: false, tree_increase_pp: 6, roof_reflectance_pp: 20, treated_fraction_pct: 100, prioritize_hottest_20pct: true });
  check('both disabled: a clean zero/zero control request', out, { tree_increase_pp: 0, roof_reflectance_pp: 0, data_mode: 'standard', prioritize_hottest_20pct: false });
}

// ===========================================================================
section('validateCustomParamsClient: mirrors the backend, catches blanks');
check('no component enabled', SC.validateCustomParamsClient({ enable_tree: false, enable_roof: false }).map(p => p.code), ['needsOneComponent']);
check('tree enabled but value blank', SC.validateCustomParamsClient({ enable_tree: true, tree_increase_pp: '' }).map(p => p.field), ['tree_increase_pp']);
check('roof enabled, treated_fraction blank is rejected (no silent default)', SC.validateCustomParamsClient({ enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: '' }).map(p => p.field), ['treated_fraction_pct']);
check('roof enabled with explicit 0% treated is VALID (intentional zero)', SC.validateCustomParamsClient({ enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 0 }), []);
check('tree out of range', SC.validateCustomParamsClient({ enable_tree: true, tree_increase_pp: 150 }).map(p => p.code), ['range']);
check('fully valid combined config', SC.validateCustomParamsClient({ enable_tree: true, tree_increase_pp: 6, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 100 }), []);

// ===========================================================================
section('isSamePlanForRun: custom compares BOTH components, not just tree');
// Regression: paramKeyForType('custom') falls back to 'tree_increase_pp', so
// the generic path silently ignored every roof setting -- a draft that only
// changed the roof side was wrongly treated as "the same run".
{
  const runTreeOnly = { type: 'custom', scope: 'all', bounds: null, parameters: { tree_increase_pp: 6, roof_reflectance_pp: 0, data_mode: 'standard', prioritize_hottest_20pct: false } };
  ok('enabling the roof component is detected as a change',
    !SC.isSamePlanForRun(runTreeOnly, { type: 'custom', scope: 'all', bounds: null, parameters: { enable_tree: true, tree_increase_pp: 6, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'standard' } }));
  ok('a stale value left in a DISABLED field is not a change',
    SC.isSamePlanForRun(runTreeOnly, { type: 'custom', scope: 'all', bounds: null, parameters: { enable_tree: true, tree_increase_pp: 6, enable_roof: false, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'standard' } }));
  const runRoof = { type: 'custom', scope: 'all', bounds: null, parameters: { tree_increase_pp: 0, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'standard', prioritize_hottest_20pct: false } };
  ok('changing only treated_fraction_pct is detected',
    !SC.isSamePlanForRun(runRoof, { type: 'custom', scope: 'all', bounds: null, parameters: { enable_tree: false, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 50, data_mode: 'standard' } }));
  ok('changing only data_mode is detected',
    !SC.isSamePlanForRun(runRoof, { type: 'custom', scope: 'all', bounds: null, parameters: { enable_tree: false, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'exploratory' } }));
  ok('changing only heat-priority is detected',
    !SC.isSamePlanForRun(runRoof, { type: 'custom', scope: 'all', bounds: null, parameters: { enable_tree: false, enable_roof: true, roof_reflectance_pp: 20, treated_fraction_pct: 100, data_mode: 'standard', prioritize_hottest_20pct: true } }));
}

// ===========================================================================
section('isSamePlanForRun / responseMatchesRequest: pavement (no data_mode)');
{
  const runPavement = { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 20, treated_fraction_pct: 100, prioritize_hottest_20pct: false } };
  ok('identical pavement draft is the same run',
    SC.isSamePlanForRun(runPavement, { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 20, treated_fraction_pct: 100, prioritize_hottest_20pct: false } }));
  ok('changing the increment is detected',
    !SC.isSamePlanForRun(runPavement, { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 30, treated_fraction_pct: 100, prioritize_hottest_20pct: false } }));
  ok('changing only treated_fraction_pct is detected (same rule as cool-roofs)',
    !SC.isSamePlanForRun(runPavement, { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 20, treated_fraction_pct: 50, prioritize_hottest_20pct: false } }));
  ok('changing only heat-priority is detected',
    !SC.isSamePlanForRun(runPavement, { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 20, treated_fraction_pct: 100, prioritize_hottest_20pct: true } }));

  const pavementMeta = { intervention: 'reflective-pavement', n_selected_cells: 41524, requested_increment_pp: 20, treated_fraction_pct: 100, prioritize_hottest_20pct: false };
  ok('responseMatchesRequest accepts a matching pavement response',
    SC.responseMatchesRequest(pavementMeta, runPavement, 41524));
  ok('responseMatchesRequest rejects a response for a different treated_fraction_pct',
    !SC.responseMatchesRequest({ ...pavementMeta, treated_fraction_pct: 50 }, runPavement, 41524));
  ok('responseMatchesRequest never looks for data_mode on a pavement response',
    SC.responseMatchesRequest({ ...pavementMeta }, runPavement, 41524));
}

// ===========================================================================
section('mergeRun: per-cell custom data survives the merge (reported defect)');
// Reported: "For cell 295131 in a combined run the backend returns
// delta_tree_pp_actual = 6; mergeRun loses that named property, leaving the
// CSV field blank. The merged custom results set eligible=false for every
// cell, including modified cells."
{
  const baseline = { type: 'FeatureCollection', features: [
    { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[35.9, 31.8], [35.91, 31.8], [35.91, 31.81], [35.9, 31.81], [35.9, 31.8]]] },
      properties: { cell_id: '295131', lst_before: 47.463691, area_km2: 0.01 } },
    { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[35.9, 31.8], [35.91, 31.8], [35.91, 31.81], [35.9, 31.81], [35.9, 31.8]]] },
      properties: { cell_id: '295128', lst_before: 46.5, area_km2: 0.01 } },
  ] };
  // Exactly the shape backend/engine.py's _build_features_custom returns.
  const raw = [
    { properties: { cell_id: '295131', lst_after: 47.314582, modified: true, modified_tree: true, modified_roof: false,
      eligible_tree: true, eligible_roof: true, eligible_union: true, delta_tree_pp_actual: 6, applied_reflectance_pp_actual: 0,
      support_class: 'well_supported', roof_data_coverage_status: 'has_buildings', estimated_roof_fraction: 0.011281,
      roof_used_fallback: false, applied_albedo_change: 0, resident_population_est: 51.68, settled_pixel_coverage_fraction: 1 } },
    { properties: { cell_id: '295128', lst_after: 46.5, modified: false, modified_tree: false, modified_roof: false,
      eligible_tree: false, eligible_roof: true, eligible_union: true, delta_tree_pp_actual: 0, applied_reflectance_pp_actual: 0,
      support_class: 'unmodified', roof_data_coverage_status: 'has_buildings', estimated_roof_fraction: 0.334953,
      roof_used_fallback: false, applied_albedo_change: 0, resident_population_est: 39.76, settled_pixel_coverage_fraction: 0.969 } },
  ];
  const treeOnlyPlan = { type: 'custom', scope: 'all', bounds: null, parameters: { tree_increase_pp: 6, roof_reflectance_pp: 0 } };
  const merged = SC.mergeRun(baseline, treeOnlyPlan, raw);
  const byId = Object.fromEntries(merged.features.map(f => [f.properties.cell_id, f.properties]));

  check('cell 295131 keeps its actual tree increment', byId['295131'].delta_tree_pp_actual, 6);
  ok('cell 295131 (modified) is NOT eligible=false', byId['295131'].eligible === true);
  ok('a modified cell always reads eligible=true', merged.features.every(f => !f.properties.modified || f.properties.eligible));
  check('potential eligibility preserved verbatim for 295131', [byId['295131'].eligible_tree, byId['295131'].eligible_roof, byId['295131'].eligible_union], [true, true, true]);

  // The headline active-vs-potential distinction, on the exact reported cell.
  check('cell 295128 potential roof eligibility is preserved', byId['295128'].eligible_roof, true);
  ok('cell 295128 is NOT active-eligible for a tree-only run', byId['295128'].eligible === false);

  // Roof provenance must not be discarded just because this run combined interventions.
  check('roof provenance survives', [byId['295128'].roof_data_coverage_status, byId['295128'].estimated_roof_fraction, byId['295128'].roof_used_fallback],
    ['has_buildings', 0.334953, false]);
  check('population fields survive', [byId['295131'].resident_population_est, byId['295131'].settled_pixel_coverage_fraction], [51.68, 1]);
  ok('ambiguous single-number generic field is null (not a misleading 0) for custom', byId['295131'].applied_increment_pp === null);

  // With the roof component active instead, 295128 becomes active-eligible.
  const roofOnlyPlan = { type: 'custom', scope: 'all', bounds: null, parameters: { tree_increase_pp: 0, roof_reflectance_pp: 20 } };
  const mergedRoof = SC.mergeRun(baseline, roofOnlyPlan, raw);
  const roofById = Object.fromEntries(mergedRoof.features.map(f => [f.properties.cell_id, f.properties]));
  ok('cell 295128 IS active-eligible once the roof component is enabled', roofById['295128'].eligible === true);

  // A single-component run keeps the old, unambiguous generic semantics.
  const treesRaw = [{ properties: { cell_id: '295131', lst_after: 47.3, eligible: true, modified: true, delta_tree_pp_actual: 6, support_class: 'well_supported' } },
                    { properties: { cell_id: '295128', lst_after: 46.5, eligible: false, modified: false, delta_tree_pp_actual: 0, support_class: 'unmodified' } }];
  const mergedTrees = SC.mergeRun(baseline, { type: 'trees', scope: 'all', bounds: null, parameters: { tree_increase_pp: 6 } }, treesRaw);
  const t = Object.fromEntries(mergedTrees.features.map(f => [f.properties.cell_id, f.properties]));
  check('standalone greening still normalises to applied_increment_pp', t['295131'].applied_increment_pp, 6);
  ok('standalone greening keeps the backend eligible flag', t['295131'].eligible === true && t['295128'].eligible === false);
}

// ===========================================================================
section('mergeRun: pavement per-cell fields are mapped to their OWN names, not cool-roof\'s');
// Pavement shares the `data_coverage_status` key with cool-roofs but names its
// area field differently (estimated_pavement_fraction, not estimated_roof_fraction)
// and has no used_fallback concept at all -- confirms mergeRun distinguishes the
// two by the presence of estimated_pavement_fraction rather than conflating them.
{
  const baseline = { type: 'FeatureCollection', features: [
    { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[35.9, 31.8], [35.91, 31.8], [35.91, 31.81], [35.9, 31.81], [35.9, 31.8]]] },
      properties: { cell_id: '1', lst_before: 45, area_km2: 0.01 } },
  ] };
  const raw = [{ properties: { cell_id: '1', lst_after: 44.8, eligible: true, modified: true, applied_increment_pp: 20,
    support_class: 'well_supported', data_coverage_status: 'classified', estimated_pavement_fraction: 0.136, applied_albedo_change: 0.028 } }];
  const plan = { type: 'pavement', scope: 'all', bounds: null, parameters: { pavement_reflectance_pp: 20, treated_fraction_pct: 100 } };
  const merged = SC.mergeRun(baseline, plan, raw);
  const p = merged.features[0].properties;
  check('estimated_pavement_fraction is mapped (not estimated_roof_fraction)', p.estimated_pavement_fraction, 0.136);
  ok('estimated_roof_fraction is never fabricated for a pavement cell', !('estimated_roof_fraction' in p) || p.estimated_roof_fraction === undefined);
  ok('used_fallback is never fabricated for a pavement cell (no such concept)', !('used_fallback' in p) || p.used_fallback === undefined);
  check('data_coverage_status survives', p.data_coverage_status, 'classified');
  check('applied_albedo_change survives', p.applied_albedo_change, 0.028);
  check('generic applied_increment_pp still normalises for pavement', p.applied_increment_pp, 20);
}

// ===========================================================================
section('CSV export: pavement columns use pavement field names, no cool-roof leakage');
{
  const feature = { properties: { cell_id: '1', lst_before: 45, lst_after: 44.8, lst_change: -0.2, area_km2: 0.01, in_scope: true,
    ndvi: 0.1, eligible: true, modified: true, applied_increment_pp: 20, support_class: 'well_supported',
    data_coverage_status: 'classified', estimated_pavement_fraction: 0.136, applied_albedo_change: 0.028 } };
  const meta = { requested_increment_pp: 20, mean_applied_increment_pp_modified: 20, n_selected_cells: 41524,
    n_eligible_cells: 4430, n_modified_cells: 4430, n_capacity_limited_cells: 0, n_low_support_modified: 10,
    n_very_low_support_modified: 1, n_warming_modified: 0, treated_fraction_pct: 100, prioritize_hottest_20pct: false,
    estimated_pavement_area_km2_modified: 1.2, assumed_treated_pavement_area_km2_modified: 1.2,
    application_input_max_reflectance_pp: 40, exploratory: true };
  const { header, rows } = csvOf({ scenario: { name: 'n', type: 'pavement', scope: 'all' }, scenario_meta: meta, population_summary: null, features: [feature] });
  ok('header and row have identical column counts', header.length === Object.keys(rows[0]).length, `${header.length} vs ${Object.keys(rows[0]).length}`);
  check('estimated_pavement_fraction column exported', rows[0].estimated_pavement_fraction, '0.136');
  ok('estimated_roof_fraction/used_fallback columns are NOT present for a pavement export',
    !header.includes('estimated_roof_fraction') && !header.includes('used_fallback'));
  check('exploratory flag exported', rows[0].exploratory, 'true');
  check('pavement area columns exported', [rows[0].estimated_pavement_area_km2_modified, rows[0].assumed_treated_pavement_area_km2_modified], ['1.2', '1.2']);
}

// ===========================================================================
section('CSV export: header/row alignment and the reported cell value');
function csvOf(result) {
  const text = DL.csv(result);
  const lines = text.replace(/^﻿/, '').split('\r\n');
  const header = lines[0].split(',').map(h => h.replace(/^"|"$/g, ''));
  const rows = lines.slice(1).map(l => {
    const cells = l.split(',').map(c => c.replace(/^"|"$/g, ''));
    return Object.fromEntries(header.map((h, i) => [h, cells[i]]));
  });
  return { header, rows, rawLines: lines };
}
{
  const popSummary = { available: true, population_data_year: 2020, resident_population_est_selected: 3464798,
    resident_population_est_modified_cells: 174914, resident_population_in_cooling_cells: 164940,
    resident_population_in_warming_cells: 9974, population_weighted_mean_delta_lst_c_selected_extent: -0.021687,
    population_weighted_mean_delta_lst_c_modified_cells: -0.429589, baseline_hot_threshold_c: 47.151,
    resident_population_est_selected_at_or_above_hot_threshold: 406191, disclaimer: 'long prose...' };
  const feature = { properties: { cell_id: '295131', lst_before: 47.463691, lst_after: 47.314582, lst_change: -0.149109,
    area_km2: 0.01, in_scope: true, ndvi: 0.2, eligible: true, modified: true, applied_increment_pp: null,
    support_class: 'well_supported', eligible_tree: true, eligible_roof: true, eligible_union: true,
    modified_tree: true, modified_roof: false, delta_tree_pp_actual: 6, applied_reflectance_pp_actual: 0,
    roof_data_coverage_status: 'has_buildings', estimated_roof_fraction: 0.011281, roof_used_fallback: false,
    applied_albedo_change: 0, resident_population_est: 51.68, settled_pixel_coverage_fraction: 1 } };
  const meta = { requested_tree_increase_pp: 6, requested_roof_reflectance_pp: 0, n_selected_cells: 41524,
    n_eligible_cells_tree: 2289, n_eligible_cells_roof: 31986, n_modified_cells_tree: 2289, n_modified_cells_roof: 0,
    n_modified_cells_both: 0, n_modified_cells: 2289, mean_actual_delta_tree_pp_modified: 5.9998,
    treated_fraction_pct: 0, data_mode: 'standard', prioritize_hottest_20pct: false,
    n_capacity_limited_cells_tree: 1, n_capacity_limited_cells_roof: 0, n_capped_by_application_limit_cells_roof: 0,
    n_modified_cells_using_fallback_roof: 0, estimated_roof_area_km2_modified: 0, assumed_treated_roof_area_km2_modified: 0,
    n_low_support_modified: 49, n_very_low_support_modified: 6, n_warming_modified: 64, disclaimer: 'long prose...' };
  const { header, rows } = csvOf({ scenario: { name: 'n', type: 'custom', scope: 'all' }, scenario_meta: meta, population_summary: popSummary, features: [feature] });

  ok('header and row have identical column counts', header.length === Object.keys(rows[0]).length, `${header.length} vs ${Object.keys(rows[0]).length}`);
  check('exported cell 295131 carries its real tree increment', rows[0].delta_tree_pp_actual, '6');
  check('exported eligibility columns are present and true', [rows[0].eligible_tree, rows[0].eligible_roof, rows[0].eligible_union], ['true', 'true', 'true']);
  ok('eligible is not false for a modified cell', rows[0].eligible === 'true');
  check('roof provenance exported', rows[0].roof_data_coverage_status, 'has_buildings');
  check('saved hot-threshold population exported', rows[0].resident_population_est_selected_at_or_above_hot_threshold, '406191');
  ok('long prose disclaimer is NOT repeated as a per-row column', !header.includes('disclaimer') && !header.includes('population_disclaimer'));
  ok('population availability is explicit', header.includes('population_available') && rows[0].population_available === 'true');
}
{
  // Unavailable population must stay distinguishable from "zero residents".
  const feature = { properties: { cell_id: '1', lst_before: 30, lst_after: 29, lst_change: -1, area_km2: 0.01, in_scope: true,
    eligible: true, modified: true, applied_increment_pp: 6, support_class: 'well_supported' } };
  const { header, rows } = csvOf({ scenario: { name: 'n', type: 'trees', scope: 'all' }, scenario_meta: { requested_increment_pp: 6 }, population_summary: null, features: [feature] });
  ok('header/row aligned with population unavailable', header.length === Object.keys(rows[0]).length);
  check('population_available is false, not a zero count', rows[0].population_available, 'false');
  check('unavailable population columns are blank, never 0', rows[0].resident_population_est_selected, '');
}

// ===========================================================================
console.log(`\n${pass}/${pass + fail} frontend-logic checks passed`);
process.exit(fail ? 1 : 0);
