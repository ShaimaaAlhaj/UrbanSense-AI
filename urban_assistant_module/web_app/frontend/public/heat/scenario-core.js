/* Pure, state-free scenario helpers shared by simulation.js and results.js.
   Nothing here reads or writes any page-level mutable variable -- every
   input is an explicit parameter and every output is a new object. This is
   what makes a request's result safe to compute from an immutable snapshot
   taken when the request was SENT, never from whatever the live draft
   happens to be when the response arrives. */
window.HeatScenarioCore = (() => {

 function area(f) {
  let sum = 0;
  const rings = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
  for (const polygon of rings) {
   let parea = 0;
   polygon.forEach((ring, index) => {
    let s = 0;
    for (let i = 0; i < ring.length - 1; i++) {
     let [x1, y1] = ring[i], [x2, y2] = ring[i + 1];
     s += (x2 - x1) * Math.PI / 180 * (2 + Math.sin(y1 * Math.PI / 180) + Math.sin(y2 * Math.PI / 180));
    }
    const a = Math.abs(s) * 6371.0088 ** 2 / 2;
    parea += index === 0 ? a : -a;
   });
   sum += parea;
  }
  return sum;
 }

 /* isScenario=true validates a raw backend scenario payload (lst_after,
    no area_km2 required -- falls back to area(f)); isScenario=false
    validates the baseline GeoJSON (lst_before). */
 function validate(data, isScenario = false) {
  if (data?.type !== 'FeatureCollection' || !Array.isArray(data.features) || !data.features.length)
   throw Error('Expected a nonempty GeoJSON FeatureCollection');
  const seen = new Set();
  const features = data.features.map(f => {
   if (!['Polygon', 'MultiPolygon'].includes(f.geometry?.type)) throw Error('Cells must be Polygon or MultiPolygon');
   const visit = v => {
    if (!Array.isArray(v)) throw Error('Invalid coordinates');
    if (typeof v[0] === 'number') {
     if (v.length < 2 || !Number.isFinite(v[0]) || !Number.isFinite(v[1]) || Math.abs(v[0]) > 180 || Math.abs(v[1]) > 90)
      throw Error('Use WGS84 longitude/latitude coordinates');
    } else v.forEach(visit);
   };
   visit(f.geometry.coordinates);
   const p = { ...f.properties };
   if (p.cell_id === undefined || p.cell_id === null || seen.has(String(p.cell_id))) throw Error('Unique cell_id required');
   p.cell_id = String(p.cell_id);
   seen.add(p.cell_id);
   if (!isScenario) p.lst_before = p.lst_before ?? p.lst_c;
   const k = isScenario ? 'lst_after' : 'lst_before';
   if (p[k] !== null && p[k] !== undefined && typeof p[k] !== 'number') throw Error(`${k} must be a number`);
   p.area_km2 = Number.isFinite(p.area_km2) && p.area_km2 > 0 ? p.area_km2 : area(f);
   if (!Number.isFinite(p.area_km2) || p.area_km2 <= 0) throw Error('Invalid cell area');
   return { ...f, properties: p };
  });
  if (!features.some(f => Number.isFinite(f.properties[isScenario ? 'lst_after' : 'lst_before'])))
   throw Error('No valid temperature values');
  return { type: 'FeatureCollection', features };
 }

 function center(f) {
  const ring = f.geometry.type === 'Polygon' ? f.geometry.coordinates[0] : f.geometry.coordinates[0][0];
  let sx = 0, sy = 0, n = ring.length - 1;
  for (let i = 0; i < n; i++) { sx += ring[i][0]; sy += ring[i][1]; }
  return L.latLng(sy / n, sx / n);
 }

 function included(planSnapshot, f) {
  if (planSnapshot.scope !== 'area') return true;
  if (!planSnapshot.bounds) return false;
  return L.latLngBounds(planSnapshot.bounds).contains(center(f));
 }

 /* Pure merge: baseline (full-city GeoJSON) + a frozen plan snapshot +
    raw per-cell scenario properties (exactly what the backend returned for
    THAT request, selection-only) -> one display-ready FeatureCollection.
    Never reads any outer/global plan -- callable identically right after a
    fresh run or when reloading a previously-completed run from storage. */
 function mergeRun(baseline, planSnapshot, rawFeatures) {
  const incoming = new Map(rawFeatures.map(f => [String(f.properties.cell_id), f.properties]));
  // ACTIVE-only (not potential/structural) component flags for THIS request:
  // "active" means a nonzero increment was actually requested, which is also
  // exactly the backend's own disabled-component contract (there is no
  // separate activation flag server-side -- see backend/app.py
  // ALLOWED_SCENARIO_PARAMS and engine.py _validate_custom_params). Used
  // ONLY below to compute the generic `eligible` field in a way that means
  // "relevant to what this run actually asked for" -- the raw
  // eligible_tree/eligible_roof/eligible_union fields stay
  // potential/structural regardless of activation (see
  // backend/engine.py _build_features_custom's own comment).
  const activeTreePp = Number(planSnapshot.parameters?.tree_increase_pp);
  const activeRoofPp = Number(planSnapshot.parameters?.roof_reflectance_pp);
  const activeTree = planSnapshot.type === 'custom' && activeTreePp > 0;
  const activeRoof = planSnapshot.type === 'custom' && activeRoofPp > 0;
  const features = baseline.features.map(f => {
   const p = { ...f.properties };
   const s = incoming.get(p.cell_id);
   p.in_scope = included(planSnapshot, f);
   p.lst_after = p.in_scope ? (s?.lst_after ?? null) : p.lst_before;
   p.lst_change = Number.isFinite(p.lst_before) && Number.isFinite(p.lst_after) ? p.lst_after - p.lst_before : null;
   p.modified = p.in_scope ? !!s?.modified : false;
   p.support_class = p.in_scope ? (s?.support_class ?? 'unmodified') : 'unmodified';

   if (s && 'modified_tree' in s) {
    // Custom (combined) scenario -- see backend/engine.py's
    // _build_features_custom. Two independent per-component applied-amount
    // fields, PRESERVED VERBATIM under their own backend names (never folded
    // into the single-component generic field below, which silently
    // privileged tree's number even for a roof-only run -- the exact data-
    // loss bug this replaced: delta_tree_pp_actual used to be read only as
    // input to the generic appliedRaw fallback further down and never
    // copied onto the merged feature under its own name, so
    // downloads.js's `p.delta_tree_pp_actual` column read undefined).
    p.modified_tree = p.in_scope ? !!s.modified_tree : false;
    p.modified_roof = p.in_scope ? !!s.modified_roof : false;
    p.delta_tree_pp_actual = p.in_scope && Number.isFinite(s.delta_tree_pp_actual) ? s.delta_tree_pp_actual : 0;
    p.applied_reflectance_pp_actual = p.in_scope && Number.isFinite(s.applied_reflectance_pp_actual) ? s.applied_reflectance_pp_actual : 0;
    p.roof_data_coverage_status = p.in_scope ? (s.roof_data_coverage_status ?? null) : null;
    p.estimated_roof_fraction = p.in_scope && Number.isFinite(s.estimated_roof_fraction) ? s.estimated_roof_fraction : 0;
    p.roof_used_fallback = p.in_scope ? !!s.roof_used_fallback : false;
    p.applied_albedo_change = p.in_scope && Number.isFinite(s.applied_albedo_change) ? s.applied_albedo_change : 0;
    // POTENTIAL per-component eligibility -- structural, activation-
    // independent, preserved verbatim from the backend (see its own field
    // comment in _build_features_custom). Distinct from `eligible` below.
    p.eligible_tree = p.in_scope ? !!s.eligible_tree : false;
    p.eligible_roof = p.in_scope ? !!s.eligible_roof : false;
    p.eligible_union = p.in_scope ? !!s.eligible_union : false;
    // Generic `eligible`: ACTIVE-only -- eligible for a component this run
    // actually requested at a nonzero increment. This is what makes a
    // MODIFIED cell always also read eligible=true here (the exact
    // regression this fixes: the old code read a bare `s.eligible`, a key
    // the combined-scenario response never sends at all, so this was
    // unconditionally false for every custom-run cell, modified or not).
    p.eligible = p.in_scope ? ((activeTree && p.eligible_tree) || (activeRoof && p.eligible_roof)) : false;
    // The single-number generic field below is ambiguous for a two-component
    // run (tree-cover points and reflectance points are different units) --
    // left explicitly null (not 0, which would read as "ran but changed
    // nothing") rather than silently picking one component's number; see
    // delta_tree_pp_actual/applied_reflectance_pp_actual above instead.
    p.applied_increment_pp = null;
   } else {
    // Single-component scenario (trees / cool-roofs): exactly one of these
    // two raw field names is ever present (see backend/engine.py
    // _build_features / _build_features_coolroof), and `eligible` there
    // means exactly "would this cell qualify for this intervention" with no
    // "active" concept to apply (a standalone scenario has only one
    // component, which is active by definition whenever it is run at all).
    p.eligible = p.in_scope ? !!s?.eligible : false;
    // Normalised to ONE property name regardless of which backend field it
    // came from: greening reports delta_tree_pp_actual (an accurate name
    // for a tree-cover scenario); cool-roofs reports applied_increment_pp
    // (see DATA_SOURCES.md / backend/engine.py COOLROOF_SCHEMA_VERSION=2).
    const appliedRaw = s?.applied_increment_pp ?? s?.delta_tree_pp_actual;
    p.applied_increment_pp = p.in_scope && Number.isFinite(appliedRaw) ? appliedRaw : 0;
    // Pavement-only per-cell provenance fields -- checked FIRST and by a
    // field name (estimated_pavement_fraction) unique to this type, since
    // pavement also carries the shared `data_coverage_status` key cool-roofs
    // uses, but names its area field differently and has no `used_fallback`
    // concept at all (see backend/engine.py _build_features_pavement).
    if (s && 'estimated_pavement_fraction' in s) {
     p.data_coverage_status = p.in_scope ? (s.data_coverage_status ?? null) : null;
     p.estimated_pavement_fraction = p.in_scope && Number.isFinite(s.estimated_pavement_fraction) ? s.estimated_pavement_fraction : 0;
     p.applied_albedo_change = p.in_scope && Number.isFinite(s.applied_albedo_change) ? s.applied_albedo_change : 0;
    } else if (s && 'data_coverage_status' in s) {
     // Cool-roof-only per-cell provenance fields (undefined/absent for
     // greening -- never fabricated for an intervention that doesn't report
     // them).
     p.data_coverage_status = p.in_scope ? (s.data_coverage_status ?? null) : null;
     p.estimated_roof_fraction = p.in_scope && Number.isFinite(s.estimated_roof_fraction) ? s.estimated_roof_fraction : 0;
     p.used_fallback = p.in_scope ? !!s.used_fallback : false;
     p.applied_albedo_change = p.in_scope && Number.isFinite(s.applied_albedo_change) ? s.applied_albedo_change : 0;
    }
   }

   // Per-cell population fields (present -- possibly as explicit null, see
   // backend/engine.py's _population_feature_property -- on every scenario
   // type's response: greening, cool-roofs and custom all attach these).
   // Population is a property of the cell, not of the scenario, but the
   // backend only ever returns it for cells inside the run's own selection,
   // so out-of-scope rows get null here too, same convention as the other
   // scenario-dependent fields above -- never fabricated for a cell the
   // backend never described.
   if (s && 'resident_population_est' in s) {
    p.resident_population_est = p.in_scope ? (s.resident_population_est ?? null) : null;
    p.settled_pixel_coverage_fraction = p.in_scope ? (s.settled_pixel_coverage_fraction ?? null) : null;
   }
   return { ...f, properties: p };
  });
  if (!features.some(f => f.properties.in_scope && Number.isFinite(f.properties.lst_change)))
   throw Error('No valid matching cells in extent');
  return { type: 'FeatureCollection', features };
 }

 function snapshotPlan(plan) { return JSON.parse(JSON.stringify(plan)); }

 /* THE single classifier for "what actually happened in this run", shared by
    the map page's compact summary and the results dashboard so the two can
    never disagree. Returns one of five mutually-exclusive codes, deliberately
    NOT a boolean "applied / not applied" -- per the audit brief these are
    genuinely different outcomes that a user needs told apart:

      zero_control    nothing was requested (every active increment is 0) --
                      a legitimate control run, not a failure.
      zero_treated    a roof increment WAS requested, but the share of roof
                      area to treat is 0%, so by definition no roof area
                      receives it. Distinct from zero_control (something WAS
                      asked for) and from no_eligible (cells DO qualify).
      no_eligible     no cell in the selection meets the ACTIVE component(s)'
                      criteria, so there was nothing to modify.
      no_change       cells were eligible and modified, but the model
                      predicted no temperature change at all -- a real model
                      result, not an error or an empty run.
      applied         cells were modified AND the prediction changed.

    Only `applied` may be presented as "the intervention was applied". */
 function runOutcome(scenarioMeta, planSnapshot) {
  const m = scenarioMeta || {};
  const isCustom = planSnapshot?.type === 'custom';
  const treePp = isCustom ? Number(m.requested_tree_increase_pp) : NaN;
  const roofPp = isCustom ? Number(m.requested_roof_reflectance_pp) : Number(m.requested_increment_pp);
  const requestedZero = isCustom ? (treePp === 0 && roofPp === 0) : roofPp === 0;
  if (requestedZero) return 'zero_control';
  // A roof/pavement component asked for a nonzero reflectance increase but
  // 0% of the estimated area treated. Only meaningful where
  // treated_fraction_pct exists at all (cool-roofs, pavement, and
  // custom-with-roof-active).
  const roofActive = isCustom ? roofPp > 0 : (planSnapshot?.type === 'cool-roofs' || planSnapshot?.type === 'pavement');
  if (roofActive && Number(m.treated_fraction_pct) === 0) {
   // For a combined run, only call the WHOLE run "zero treated" if the roof
   // is the only thing that was requested -- otherwise the tree component
   // may still have done real work.
   if (!isCustom || treePp === 0) return 'zero_treated';
  }
  const nEligibleActive = isCustom
   ? (treePp > 0 ? Number(m.n_eligible_cells_tree) || 0 : 0) + (roofPp > 0 ? Number(m.n_eligible_cells_roof) || 0 : 0)
   : Number(m.n_eligible_cells) || 0;
  if (nEligibleActive === 0) return 'no_eligible';
  if (!Number(m.n_modified_cells)) return 'no_change';
  const meanDelta = m.mean_delta_lst_c_modified_cells;
  if (!Number.isFinite(meanDelta) || meanDelta === 0) return 'no_change';
  return 'applied';
 }

 /* The ONE place that turns a custom-scenario DRAFT's parameters (which may
    carry the UI-only enable_tree/enable_roof intent flags, and may carry a
    stale numeric value for a component the user has since disabled -- see
    dist/setup.js, which deliberately keeps both so toggling a component off
    and back on does not lose what the user typed) into the clean, minimal
    object the backend actually accepts (backend/app.py
    ALLOWED_SCENARIO_PARAMS: exactly tree_increase_pp/roof_reflectance_pp/
    treated_fraction_pct/data_mode/prioritize_hottest_20pct, nothing else --
    enable_tree/enable_roof would be REJECTED as unknown parameters if sent).
    "Disabled" always means the wire value is exactly 0, matching the
    backend's own zero-is-disabled contract -- there is no separate
    activation concept on that side. Used for both the real POST
    /api/scenario body AND the snapshot saved as completedRun.plan (the two
    must be identical, since completedRun.plan is later read by mergeRun to
    decide which component is "active" for the ACTIVE-only `eligible` field
    -- see mergeRun's own comment). */
 function buildCustomRequestParameters(parameters) {
  const p = parameters || {};
  const enableTree = !!p.enable_tree;
  const enableRoof = !!p.enable_roof;
  const out = {
   tree_increase_pp: enableTree && Number.isFinite(Number(p.tree_increase_pp)) ? Number(p.tree_increase_pp) : 0,
   roof_reflectance_pp: enableRoof && Number.isFinite(Number(p.roof_reflectance_pp)) ? Number(p.roof_reflectance_pp) : 0,
   data_mode: p.data_mode || 'standard',
   // Heat-priority only ever affects the roof component (see
   // backend/engine.py's classify_policy_coolroof/_coolroof_resolve_eligibility)
   // -- forced false when roof is disabled so a leftover checked box from an
   // earlier configuration can never silently influence anything.
   prioritize_hottest_20pct: enableRoof ? !!p.prioritize_hottest_20pct : false,
  };
  // treated_fraction_pct is only meaningful (and only validated/required by
  // the backend) when roof_reflectance_pp > 0 -- omitted entirely otherwise,
  // rather than sending a stale/irrelevant number.
  if (out.roof_reflectance_pp > 0) out.treated_fraction_pct = Number(p.treated_fraction_pct);
  return out;
 }

 /* Mirrors the backend's own custom-scenario validation (engine.py
    _validate_custom_params / _validate_treated_fraction_pct /
    _validate_increment / _validate_increment_coolroof) so the form can show
    a specific, actionable error BEFORE a round trip -- this is defence in
    depth, not a replacement for the server's own checks (which remain
    authoritative; the server re-validates everything regardless of what the
    client sent). Returns a list of {field, message} problems; empty means
    "no client-detectable problem". `effective` is the output of
    buildCustomRequestParameters (the actual values that would be sent). */
 function validateCustomParamsClient(parameters) {
  const p = parameters || {};
  const enableTree = !!p.enable_tree, enableRoof = !!p.enable_roof;
  const problems = [];
  if (!enableTree && !enableRoof) {
   problems.push({ field: null, code: 'needsOneComponent' });
   return problems;
  }
  if (enableTree) {
   const v = Number(p.tree_increase_pp);
   if (p.tree_increase_pp === '' || p.tree_increase_pp == null || !Number.isFinite(v)) problems.push({ field: 'tree_increase_pp', code: 'required' });
   else if (v < 0 || v > 100) problems.push({ field: 'tree_increase_pp', code: 'range', min: 0, max: 100 });
  }
  if (enableRoof) {
   const v = Number(p.roof_reflectance_pp);
   if (p.roof_reflectance_pp === '' || p.roof_reflectance_pp == null || !Number.isFinite(v)) problems.push({ field: 'roof_reflectance_pp', code: 'required' });
   else if (v < 0 || v > 100) problems.push({ field: 'roof_reflectance_pp', code: 'range', min: 0, max: 100 });
   const tf = p.treated_fraction_pct;
   const tfNum = Number(tf);
   if (tf === '' || tf == null || !Number.isFinite(tfNum)) problems.push({ field: 'treated_fraction_pct', code: 'required' });
   else if (tfNum < 0 || tfNum > 100) problems.push({ field: 'treated_fraction_pct', code: 'range', min: 0, max: 100 });
  }
  return problems;
 }

 /* Whether a stored run's settings still match the current draft closely
    enough to treat the run as "current" rather than "from an earlier
    configuration". Only the fields that actually change the computed
    result are compared -- name/notes are cosmetic. For cool-roofs this now
    ALSO covers treated_fraction_pct, data_mode and
    prioritize_hottest_20pct -- each changes the computed result just as
    much as the headline increment does, so a draft that only differs in
    treated_fraction_pct must NOT be treated as "the same run". */
 function isSamePlanForRun(runPlan, draftPlan) {
  if (!runPlan || !draftPlan) return false;
  if (runPlan.type !== draftPlan.type || runPlan.scope !== draftPlan.scope) return false;
  if (JSON.stringify(runPlan.bounds || null) !== JSON.stringify(draftPlan.bounds || null)) return false;
  if (runPlan.type === 'custom') {
   // FIXED 2026-10-28: paramKeyForType('custom') falls back to a single key
   // ('tree_increase_pp'), so the generic single-key check below would
   // silently ignore roof_reflectance_pp/treated_fraction_pct/data_mode/
   // prioritize_hottest_20pct entirely -- reproduced live: enabling or
   // changing ONLY the roof component (tree value unchanged) was not
   // detected as "settings changed", so the OLD (pre-roof-change) result
   // kept being shown/treated as current. runPlan.parameters is always
   // already the EFFECTIVE (zeroed-per-activation, flag-stripped) snapshot
   // (see buildCustomRequestParameters); draftPlan.parameters may still
   // carry the raw enable_tree/enable_roof UI state and a stale number for
   // a currently-disabled component (by design, see dist/setup.js), so the
   // draft must be reduced to its OWN effective values before comparing --
   // comparing raw-to-effective would wrongly call a draft "stale" merely
   // for having an unsubmitted leftover value sitting in a disabled field.
   const ra = runPlan.parameters || {};
   const da = buildCustomRequestParameters(draftPlan.parameters || {});
   const treeA = Number(ra.tree_increase_pp), treeB = Number(da.tree_increase_pp);
   if (!Number.isFinite(treeA) || !Number.isFinite(treeB) || Math.abs(treeA - treeB) >= 1e-9) return false;
   const roofA = Number(ra.roof_reflectance_pp), roofB = Number(da.roof_reflectance_pp);
   if (!Number.isFinite(roofA) || !Number.isFinite(roofB) || Math.abs(roofA - roofB) >= 1e-9) return false;
   if (roofB > 0) {
    const tfA = Number(ra.treated_fraction_pct), tfB = Number(da.treated_fraction_pct);
    if (!Number.isFinite(tfA) || !Number.isFinite(tfB) || Math.abs(tfA - tfB) >= 1e-9) return false;
    if ((ra.data_mode || 'standard') !== (da.data_mode || 'standard')) return false;
    if (!!ra.prioritize_hottest_20pct !== !!da.prioritize_hottest_20pct) return false;
   }
   return true;
  }
  const key = paramKeyForType(runPlan.type);
  const a = Number(runPlan.parameters?.[key]), b = Number(draftPlan.parameters?.[key]);
  if (!Number.isFinite(a) || !Number.isFinite(b) || Math.abs(a - b) >= 1e-9) return false;
  if (runPlan.type === 'cool-roofs') {
   const ra = runPlan.parameters || {}, da = draftPlan.parameters || {};
   const tfA = Number(ra.treated_fraction_pct), tfB = Number(da.treated_fraction_pct);
   if (!Number.isFinite(tfA) || !Number.isFinite(tfB) || Math.abs(tfA - tfB) >= 1e-9) return false;
   if ((ra.data_mode || 'standard') !== (da.data_mode || 'standard')) return false;
   if (!!ra.prioritize_hottest_20pct !== !!da.prioritize_hottest_20pct) return false;
  }
  if (runPlan.type === 'pavement') {
   // Same as cool-roofs, minus data_mode (not applicable to this scenario).
   const ra = runPlan.parameters || {}, da = draftPlan.parameters || {};
   const tfA = Number(ra.treated_fraction_pct), tfB = Number(da.treated_fraction_pct);
   if (!Number.isFinite(tfA) || !Number.isFinite(tfB) || Math.abs(tfA - tfB) >= 1e-9) return false;
   if (!!ra.prioritize_hottest_20pct !== !!da.prioritize_hottest_20pct) return false;
  }
  return true;
 }

 function genRunId() { return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 9); }

 /* Every intervention type has its own increment parameter name and its own
    backend-reported `intervention` string. Centralised here so every call
    site (building a request, reading an alternative's value, validating a
    response) agrees on which key a given plan.type actually uses, instead
    of each file separately hard-coding 'tree_increase_pp'. */
 const PARAM_KEY_BY_TYPE = { trees: 'tree_increase_pp', 'cool-roofs': 'roof_reflectance_pp', pavement: 'pavement_reflectance_pp' };
 const INTERVENTION_BY_TYPE = { trees: 'urban-greening', 'cool-roofs': 'cool-roofs', custom: 'custom-combined', pavement: 'reflective-pavement' };
 function paramKeyForType(type) { return PARAM_KEY_BY_TYPE[type] || 'tree_increase_pp'; }

 /* Suffix used by the few translation keys that must say something
    different per intervention (e.g. "cells meeting THIS GREENING
    scenario's criteria" vs "...this cool-roof scenario's criteria") rather
    than a single generic label -- see statEligibleLabel_trees /
    statEligibleLabel_coolroofs in experience.js. */
 function labelSuffixForType(type) { return type === 'cool-roofs' ? 'coolroofs' : type === 'custom' ? 'custom' : type === 'pavement' ? 'pavement' : 'trees'; }

 /* The set of cell_ids the backend SHOULD return for a given request,
    derived independently from the ALREADY-LOADED baseline -- not from
    anything the response itself claims. This is the basis both for the
    cheap meta-level count check in responseMatchesRequest() and for the
    stricter per-feature check in validateResponseSelection(). */
 function expectedSelection(baseline, planSnapshot) {
  const ids = new Set();
  for (const f of baseline.features) {
   if (!Number.isFinite(f.properties.lst_before)) continue;
   if (included(planSnapshot, f)) ids.add(String(f.properties.cell_id));
  }
  return { ids, count: ids.size };
 }

 /* Cheap, concrete sanity check that a response actually answers the request
    it is about to be committed for -- independent of (and in addition to)
    token-based staleness guarding, so a response can never be merged under
    the wrong settings even if some other guard had a bug. Checks the
    intervention, the requested increment, AND (when the caller supplies an
    independently-computed expectedCount) the selected-cell count the
    backend itself reports -- a response for a different area is extremely
    unlikely to share both the same increment and the same cell count. */
 function responseMatchesRequest(scenarioMeta, requestSnapshot, expectedCount) {
  if (!scenarioMeta || !requestSnapshot) return false;
  const expectedIntervention = INTERVENTION_BY_TYPE[requestSnapshot.type];
  if (expectedIntervention && scenarioMeta.intervention !== expectedIntervention) return false;
  if (Number.isFinite(expectedCount) && scenarioMeta.n_selected_cells !== expectedCount) return false;

  if (requestSnapshot.type === 'custom') {
   // Two independent increments (either may legitimately be 0/omitted -- a
   // disabled component), not one paramKey -- matches
   // backend/engine.py's _validate_custom_params defaults.
   const reqTreePp = Number(requestSnapshot.parameters?.tree_increase_pp ?? 0);
   const reqRoofPp = Number(requestSnapshot.parameters?.roof_reflectance_pp ?? 0);
   if (!Number.isFinite(scenarioMeta.requested_tree_increase_pp) || !Number.isFinite(scenarioMeta.requested_roof_reflectance_pp)) return false;
   if (Math.abs(scenarioMeta.requested_tree_increase_pp - reqTreePp) >= 1e-6) return false;
   if (Math.abs(scenarioMeta.requested_roof_reflectance_pp - reqRoofPp) >= 1e-6) return false;
   if (reqRoofPp > 0) {
    const reqTf = Number(requestSnapshot.parameters?.treated_fraction_pct);
    if (!Number.isFinite(reqTf) || !Number.isFinite(scenarioMeta.treated_fraction_pct)) return false;
    if (Math.abs(scenarioMeta.treated_fraction_pct - reqTf) >= 1e-6) return false;
   }
   const reqMode = requestSnapshot.parameters?.data_mode || 'standard';
   if (scenarioMeta.data_mode !== reqMode) return false;
   const reqHot = !!requestSnapshot.parameters?.prioritize_hottest_20pct;
   if (!!scenarioMeta.prioritize_hottest_20pct !== reqHot) return false;
   return true;
  }

  const paramKey = paramKeyForType(requestSnapshot.type);
  const reqPp = requestSnapshot.parameters?.[paramKey];
  if (!Number.isFinite(reqPp) || !Number.isFinite(scenarioMeta.requested_increment_pp)) return false;
  if (Math.abs(scenarioMeta.requested_increment_pp - reqPp) >= 1e-6) return false;
  if (requestSnapshot.type === 'cool-roofs') {
   const reqTf = Number(requestSnapshot.parameters?.treated_fraction_pct);
   if (!Number.isFinite(reqTf) || !Number.isFinite(scenarioMeta.treated_fraction_pct)) return false;
   if (Math.abs(scenarioMeta.treated_fraction_pct - reqTf) >= 1e-6) return false;
   const reqMode = requestSnapshot.parameters?.data_mode || 'standard';
   if (scenarioMeta.data_mode !== reqMode) return false;
   const reqHot = !!requestSnapshot.parameters?.prioritize_hottest_20pct;
   if (!!scenarioMeta.prioritize_hottest_20pct !== reqHot) return false;
  }
  if (requestSnapshot.type === 'pavement') {
   // Same treated-fraction/heat-priority check as cool-roofs -- no data_mode
   // (the pavement layer has no partial-coverage concept, see backend/engine.py).
   const reqTf = Number(requestSnapshot.parameters?.treated_fraction_pct);
   if (!Number.isFinite(reqTf) || !Number.isFinite(scenarioMeta.treated_fraction_pct)) return false;
   if (Math.abs(scenarioMeta.treated_fraction_pct - reqTf) >= 1e-6) return false;
   const reqHot = !!requestSnapshot.parameters?.prioritize_hottest_20pct;
   if (!!scenarioMeta.prioritize_hottest_20pct !== reqHot) return false;
  }
  return true;
 }

 /* Stricter, per-feature check: every cell_id actually present in the raw
    response must be one of the cells expected for this request's area, and
    the count must match exactly. This is what catches a response whose
    scenario_meta counts looked right but whose per-cell features were, for
    any reason, built from a different selection (the exact failure mode a
    structural GeoJSON validator alone cannot see, since foreign cell_ids
    are still perfectly well-formed features). Throws with a specific
    message rather than returning a boolean, since by the time this runs the
    caller is already committed to treating a mismatch as a hard failure. */
 function validateResponseSelection(rawFeatures, expected) {
  if (!expected || !(expected.ids instanceof Set)) return;
  if (rawFeatures.length !== expected.count) {
   throw Error(`Response contains ${rawFeatures.length} cells; ${expected.count} were expected for this selection`);
  }
  for (const f of rawFeatures) {
   if (!expected.ids.has(String(f.properties.cell_id))) {
    throw Error('Response contains a cell outside the requested area');
   }
  }
 }

 /* Three distinct outcomes, deliberately not a boolean: a stored run's
    model_version can be CONFIRMED to match the live backend, CONFIRMED to
    differ, or the check itself can fail to complete (network error, bad
    response, either side missing a version string). Collapsing the third
    case into either of the first two would misrepresent an unverified
    result as either safe or broken -- callers must handle 'unverified'
    as its own honestly-disclosed state. */
 async function checkVersionCompatibility(run) {
  try {
   const r = await fetch('/api/policy');
   if (!r.ok) return 'unverified';
   const policy = await r.json();
   if (!policy?.model_version || !run?.scenario_meta?.model_version) return 'unverified';
   return policy.model_version === run.scenario_meta.model_version ? 'compatible' : 'incompatible';
  } catch {
   return 'unverified';
  }
 }

 return { area, validate, center, included, mergeRun, snapshotPlan, genRunId, responseMatchesRequest, isSamePlanForRun, expectedSelection, validateResponseSelection, paramKeyForType, labelSuffixForType, checkVersionCompatibility, buildCustomRequestParameters, validateCustomParamsClient, runOutcome };
})();
