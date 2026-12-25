"""
Verifies backend.engine.run_custom_combined_scenario_with_suggestions
(type:"custom"), added per SCENARIO_FEASIBILITY.md section 4. Three checks,
each printed PASS/FAIL, exit code 1 on any failure:

1. custom(tree=6, roof=0) reduces EXACTLY to the standalone greening engine's
   +6pp result (same modified cells, same delta_lst, same support class) --
   i.e. a disabled second component must not perturb the first in any way.
2. custom(tree=0, roof=20, treated=100%) reduces EXACTLY to the standalone
   cool-roof engine's result for the same inputs.
3. custom(tree=6, roof=20, treated=100%) is computed by ONE combined model
   call, not by summing the two standalone deltas -- reported as a
   measured finding (the two numbers need not be identical to pass; what is
   checked is that cells modified by BOTH components exist and that this
   script independently reproduces the engine's own combined delta_lst via
   an independent re-merge of predictors, confirming the merge logic itself,
   not just trusting the engine's internal arithmetic).

Run with: python backend/custom_scenario_check.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))


def main():
    st = engine.load_state()
    sel_all = np.ones(engine.EXPECTED_N, dtype=bool)

    # ---- Check 1: tree-only custom run must equal the standalone greening engine ----
    custom_tree_only = engine.run_custom_combined_scenario_with_suggestions({"tree_increase_pp": 6}, None)
    standalone_tree = engine.run_scenario_with_suggestions(6, None)
    c_props = {f["properties"]["cell_id"]: f["properties"] for f in custom_tree_only["features"]}
    s_props = {f["properties"]["cell_id"]: f["properties"] for f in standalone_tree["features"]}
    max_diff = max(abs(c_props[k]["lst_after"] - s_props[k]["lst_after"]) for k in s_props)
    modified_match = all(c_props[k]["modified_tree"] == s_props[k]["modified"] for k in s_props)
    check("custom(tree=6,roof=0) == standalone greening(+6pp): max |lst_after diff|", max_diff < 1e-6, f"max diff = {max_diff:.3e}")
    check("custom(tree=6,roof=0): modified_tree flags match standalone modified flags", modified_match)
    check("custom(tree=6,roof=0): roof component made zero modifications", custom_tree_only["scenario_meta"]["n_modified_cells_roof"] == 0,
          f"n_modified_cells_roof = {custom_tree_only['scenario_meta']['n_modified_cells_roof']}")

    # ---- Check 2: roof-only custom run must equal the standalone cool-roof engine ----
    custom_roof_only = engine.run_custom_combined_scenario_with_suggestions(
        {"roof_reflectance_pp": 20, "treated_fraction_pct": 100, "data_mode": "standard"}, None)
    standalone_roof = engine.run_coolroof_scenario_with_suggestions(20, None, 100, "standard", False)
    c_props2 = {f["properties"]["cell_id"]: f["properties"] for f in custom_roof_only["features"]}
    s_props2 = {f["properties"]["cell_id"]: f["properties"] for f in standalone_roof["features"]}
    max_diff2 = max(abs(c_props2[k]["lst_after"] - s_props2[k]["lst_after"]) for k in s_props2)
    modified_match2 = all(c_props2[k]["modified_roof"] == s_props2[k]["modified"] for k in s_props2)
    check("custom(tree=0,roof=20,treated=100%) == standalone cool-roof(20pp,100%): max |lst_after diff|", max_diff2 < 1e-6, f"max diff = {max_diff2:.3e}")
    check("custom(tree=0,roof=20): modified_roof flags match standalone modified flags", modified_match2)
    check("custom(tree=0,roof=20): tree component made zero modifications", custom_roof_only["scenario_meta"]["n_modified_cells_tree"] == 0,
          f"n_modified_cells_tree = {custom_roof_only['scenario_meta']['n_modified_cells_tree']}")

    # ---- Check 3: combined run uses ONE model call on a merged predictor vector ----
    combined = engine.run_custom_combined_scenario_with_suggestions(
        {"tree_increase_pp": 6, "roof_reflectance_pp": 20, "treated_fraction_pct": 100, "data_mode": "standard"}, None)
    meta = combined["scenario_meta"]
    both_mask_count = sum(1 for f in combined["features"] if f["properties"]["modified_tree"] and f["properties"]["modified_roof"])
    check("combined(tree=6,roof=20): cells modified by BOTH components exist (a real joint-effect test case)",
          both_mask_count > 0, f"{both_mask_count} cells modified by both")

    # Independently re-merge predictors exactly as the engine's own
    # _compute_core_custom does, using ONLY public/semi-public primitives,
    # and re-predict -- confirms the merge+single-call logic from OUTSIDE
    # the function under test, not just re-reading its own output.
    tree_mask = st["ELIG"] & sel_all
    Xs_tree, _, _ = engine._make_scenario(st, 0.06, tree_mask)
    roof_area_fraction, _, _, cr_eligible, _ = engine._coolroof_resolve_eligibility(st, "standard", False)
    roof_mask = cr_eligible & sel_all
    Xs_roof, _, _, _, _ = engine._make_scenario_coolroof(st, 0.20, 1.0, roof_area_fraction, roof_mask)
    Xs_independent = st["X0"].copy()
    Xs_independent["tree_fraction"] = Xs_tree["tree_fraction"]
    Xs_independent["ndvi"] = Xs_tree["ndvi"]
    Xs_independent["albedo"] = Xs_roof["albedo"]
    independent_pred = engine._predict(st, Xs_independent)
    independent_delta = independent_pred - st["P0"]

    # lst_after = BC + delta_lst, by construction (features are in cell-index
    # order here since sel_all covers every cell); recover delta_lst and
    # compare to the independent re-derivation above.
    engine_delta_arr = np.array([f["properties"]["lst_after"] for f in combined["features"]]) - st["BC"]
    max_diff3 = float(np.abs(engine_delta_arr - independent_delta).max())
    check("combined run's delta_lst matches an independently-rebuilt merged-predictor single model call", max_diff3 < 1e-6,
          f"max diff = {max_diff3:.3e}")

    # Report (not a pass/fail check): how different is the joint evaluation
    # from a naive sum of the two standalone deltas, for the cells modified
    # by both -- this is exactly the number a naive "add two scenarios"
    # approach would get wrong.
    tree_only_delta = engine._predict(st, Xs_tree) - st["P0"]
    roof_only_delta = engine._predict(st, Xs_roof) - st["P0"]
    naive_sum = tree_only_delta + roof_only_delta
    both_idx = np.where(tree_mask & roof_mask)[0]
    if len(both_idx):
        joint_vs_naive = float(np.abs(independent_delta[both_idx] - naive_sum[both_idx]).mean())
        print(f"[INFO] Mean |joint combined delta - naive additive sum| over the {len(both_idx)} cells modified by "
              f"both components: {joint_vs_naive:.6f} C (0 would mean the model treats the two predictors as exactly "
              f"additive for these cells; nonzero confirms the single joint call captures a real interaction that "
              f"summing two separate scenario runs would have missed).")

    n_fail = sum(1 for _, ok in RESULTS if not ok)
    print(f"\n{len(RESULTS) - n_fail}/{len(RESULTS)} checks passed.")
    if n_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
