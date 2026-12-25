"""
Independent reproduction check for the Phase 8B v2 refined urban greening
scenario (G1 +3pp, G2 +6pp), run against the files shipped in backend_inputs/.

This script recomputes, from scratch, using only the files listed in
backend_inputs/README_Integration_Inputs.md:
  - the saved XGBoost baseline prediction,
  - the citywide eligibility mask (hot20 + rules B/C1/C2/C3/D),
  - the empirical NDVI~tree_fraction slope (B_NDVI) on comparable urban cells,
  - the multivariate support reference population + LOO thresholds,
  - the G1/G2 scenario predictions, deltas, corrected LST and support classes,

then diffs every one of those against the reference CSVs/JSON supplied in
backend_inputs/scenario_reference/, cell by cell where applicable, and
reports the maximum numerical differences and any mismatched flags.

C3 (the original Phase 8 scenario) is intentionally NOT reconstructed here:
its source files (Scenario_Summary.csv, Scenario_Cell_Level_Results.csv) are
not part of this bundle, and the task this script supports only needs the
greening/support logic, not the unrelated C3 comparison. This matches
backend_inputs/README_Integration_Inputs.md, which does not list those two
files as required runtime inputs.

Output: printed to stdout (ASCII-only to survive non-UTF8 Windows consoles)
and written in full to backend/reproduce_check_report.txt (UTF-8).
"""
import os, json
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BI = os.path.join(ROOT, "backend_inputs")
EXPECTED_N = 41524

PATHS = {
    "extended": os.path.join(BI, "data", "Phase4_Extended_Dataset.csv"),
    "model": os.path.join(BI, "model", "final_xgboost_model.json"),
    "order": os.path.join(BI, "model", "Final_Predictor_Order.txt"),
    "meta": os.path.join(BI, "model", "Final_Model_Metadata.json"),
    "baseline": os.path.join(BI, "data", "Final_Baseline_LST_Predictions.csv"),
    "config": os.path.join(BI, "scenario_reference", "Refined_Scenario_Config.json"),
    "eligibility_ref": os.path.join(BI, "scenario_reference", "Urban_Greening_Eligibility.csv"),
    "results_ref": os.path.join(BI, "scenario_reference", "Refined_Greening_Scenario_Results.csv"),
    "summary_ref": os.path.join(BI, "scenario_reference", "Refined_Greening_Summary.csv"),
    "support_ref": os.path.join(BI, "scenario_reference", "Corrected_Multivariate_Support.csv"),
    "nonmono_ref": os.path.join(BI, "scenario_reference", "Nonmonotonic_Response_Diagnostics.csv"),
}
for k, p in PATHS.items():
    assert os.path.exists(p), f"Missing required input: {k} -> {p}"

LOG = []
def log(s=""):
    s = str(s)
    print(s)
    LOG.append(s)

FAILURES = []
def check(name, cond, detail=""):
    status = "PASS" if cond else "FAIL"
    log(f"[{status}] {name}" + (f" -- {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)

log("=" * 78)
log("PHASE 8B v2 REPRODUCTION CHECK")
log("=" * 78)

# ---------------------------------------------------------------- 1. Load ---
FORBIDDEN = ["x_utm", "y_utm", "longitude", "latitude", "cell_id", "row", "col", "gam_frac", "fold_2km", "block_2km"]
PRED = [l.strip() for l in open(PATHS["order"], encoding="utf-8").read().splitlines() if l.strip()]
META = json.load(open(PATHS["meta"], encoding="utf-8"))
CONFIG = json.load(open(PATHS["config"], encoding="utf-8"))

booster = xgb.Booster()
booster.load_model(PATHS["model"])
N_ROUNDS = booster.num_boosted_rounds()

check("predictor order matches booster.feature_names and metadata", booster.feature_names == PRED == META["final_predictors_in_order"])
check("coordinates/ids excluded from predictor list", not set(PRED) & set(FORBIDDEN))
check("ndmi excluded from predictor list", "ndmi" not in PRED)

ext = pd.read_csv(PATHS["extended"])
base = pd.read_csv(PATHS["baseline"])
check("extended dataset has 41524 unique cells", len(ext) == EXPECTED_N and ext.cell_id.is_unique)
check("baseline predictions file has 41524 unique cells", len(base) == EXPECTED_N and base.cell_id.is_unique)

df = base.merge(ext[["cell_id"] + PRED], on="cell_id", how="inner", validate="one_to_one")
check("join by cell_id preserves 41524 rows", len(df) == EXPECTED_N)

X0 = df[PRED].astype(float).copy()
check("all predictor values finite, none missing", bool(X0.notna().all().all() and np.isfinite(X0.to_numpy()).all()))

def predict(Xm):
    return booster.predict(xgb.DMatrix(Xm[PRED], feature_names=PRED)).astype(float)

P0 = predict(X0)
BASE_DIFF = float(np.abs(P0 - df.predictor_model_lst_c.to_numpy(float)).max())
log(f"\nmax |fresh XGBoost predict() - saved predictor_model_lst_c| = {BASE_DIFF:.6e} C")
log("tolerance: 1e-3 C (this is the notebook's own assert tolerance for this exact check;")
log("not widened here -- any residual gap is attributable to floating point summation")
log("order / library build, not a different model or different predictors).")
check("saved baseline prediction reproduced within 1e-3 C", BASE_DIFF < 1e-3, f"max diff = {BASE_DIFF:.3e}")

BC = df.baseline_corrected_lst_c.to_numpy(float)
TREND = BC - df.predictor_model_lst_c.to_numpy(float)
XY = df[["x_utm", "y_utm"]].to_numpy(float)
TRAIN_MIN, TRAIN_MAX = X0.min(), X0.max()

rt = META["residual_trend"]
trend_formula = rt["intercept"] + rt["beta_x"] * XY[:, 0] + rt["beta_y"] * XY[:, 1]
TREND_FORMULA_DIFF = float(np.abs(trend_formula - TREND).max())
# TREND is defined as (baseline_corrected - SAVED predictor_model_lst_c), so this
# diff is mathematically bounded by BASE_DIFF above (saved vs freshly-predicted
# predictor_model_lst_c) -- it cannot be smaller than that already-accepted,
# fully-explained floating point gap. Tolerance is tied to BASE_DIFF with margin,
# not widened arbitrarily.
check("residual trend formula matches (baseline_corrected - predictor_model)",
      TREND_FORMULA_DIFF < max(1e-5, BASE_DIFF * 2), f"max diff = {TREND_FORMULA_DIFF:.3e} (BASE_DIFF = {BASE_DIFF:.3e})")

# ----------------------------------------------------- 2. Eligibility ------
RULES = {"hot20_threshold_C": float(np.percentile(BC, 80)), "urban_min_built_wc": 0.25, "max_built_wc": 0.90,
          "max_bare_fraction": 0.50, "max_slope_deg": 15.0, "max_existing_tree_fraction": 0.10}
HOT20 = BC >= RULES["hot20_threshold_C"]
HOT10 = BC >= np.percentile(BC, 90)
wc, bf, tf, sl = (X0[c].to_numpy() for c in ["built_up_wc2021", "bare_fraction", "tree_fraction", "slope_deg"])
CRIT = {"B_urban_context": wc >= RULES["urban_min_built_wc"], "C1_not_fully_sealed": wc <= RULES["max_built_wc"],
        "C2_not_bare_dominated": bf <= RULES["max_bare_fraction"], "C3_slope_ok": sl <= RULES["max_slope_deg"],
        "D_not_tree_covered": tf < RULES["max_existing_tree_fraction"]}
ELIG = HOT20.copy()
for m in CRIT.values():
    ELIG &= m

log(f"\nrecomputed hot20_threshold_C = {RULES['hot20_threshold_C']!r}")
log(f"config hot20_threshold_C     = {CONFIG['eligibility_rules']['hot20_threshold_C']!r}")
check("hot20 threshold matches config", abs(RULES["hot20_threshold_C"] - CONFIG["eligibility_rules"]["hot20_threshold_C"]) < 1e-6)
check("n_eligible == 2289 (V1 reference)", int(ELIG.sum()) == 2289, f"got {int(ELIG.sum())}")

elig_ref = pd.read_csv(PATHS["eligibility_ref"]).set_index("cell_id").reindex(df.cell_id)
ref_elig_bool = elig_ref["potential_greening_candidate"].astype(bool).to_numpy()
n_elig_mismatch = int((ELIG != ref_elig_bool).sum())
check("eligibility mask matches Urban_Greening_Eligibility.csv exactly", n_elig_mismatch == 0, f"{n_elig_mismatch} mismatched cells")

for name in ["B_urban_context", "C1_not_fully_sealed", "C2_not_bare_dominated", "C3_slope_ok", "D_not_tree_covered"]:
    ref_rule = elig_ref[f"rule_{name}"].astype(bool).to_numpy()
    n_mismatch = int((CRIT[name] != ref_rule).sum())
    check(f"rule_{name} matches reference", n_mismatch == 0, f"{n_mismatch} mismatched cells")

# ----------------------------------------------------- 3. B_NDVI -----------
COMPARABLE = CRIT["B_urban_context"] & CRIT["C1_not_fully_sealed"] & CRIT["C2_not_bare_dominated"] & CRIT["C3_slope_ok"]
tf_c = tf[COMPARABLE]
nd = X0.ndvi.to_numpy()
bin_edges = [-0.001, 0, 0.02, 0.05, 0.1, 0.2, 0.4, 1.0]
qb = pd.cut(tf_c, bin_edges)
binned_all = pd.DataFrame({"tree": tf_c, "ndvi": nd[COMPARABLE], "b": qb}).groupby("b", observed=True).agg(
    n=("ndvi", "size"), tree_med=("tree", "median"), ndvi_med=("ndvi", "median"))
binned = binned_all[binned_all.n >= 30]
B_NDVI = float(np.polyfit(binned.tree_med, binned.ndvi_med, 1, w=np.sqrt(binned.n))[0])

log(f"\ncomparable urban cells (rules B-C1-C2-C3, any temperature): n = {int(COMPARABLE.sum())}")
log("binned medians (tree_fraction bin -> n, tree_med, ndvi_med), all bins:")
log(binned_all.to_string())
log(f"bins kept after n>=30 filter: {len(binned)} of {len(binned_all)}")
log(f"\nB_NDVI (weighted polyfit on kept bins) = {B_NDVI!r}")
log("target precise value (independently reported) = 0.3116478440464945")
log("config rounded value = 0.31165")
B_NDVI_TARGET = 0.3116478440464945
check("B_NDVI matches target precise value", abs(B_NDVI - B_NDVI_TARGET) < 1e-6, f"diff = {abs(B_NDVI - B_NDVI_TARGET):.3e}")
check("B_NDVI matches config rounded value to 1e-4", abs(B_NDVI - 0.31165) < 1e-4, f"diff = {abs(B_NDVI - 0.31165):.3e}")

# --------------------------------------------- 4. make_scenario builder ----
def make_scenario(inc, mask, ndvi_mult=1.0):
    Xs = X0.copy()
    room = np.clip(1.0 - Xs.built_up_wc2021.to_numpy() - Xs.tree_fraction.to_numpy(), 0, None)
    d_tree = np.where(mask, np.minimum(inc, room), 0.0)
    new_tree = np.clip(Xs.tree_fraction.to_numpy() + d_tree, None, 1.0)
    d_tree = new_tree - Xs.tree_fraction.to_numpy()
    Xs["tree_fraction"] = new_tree
    Xs["ndvi"] = np.clip(Xs.ndvi.to_numpy() + ndvi_mult * B_NDVI * d_tree, TRAIN_MIN.ndvi, TRAIN_MAX.ndvi)
    return Xs, d_tree > 0, d_tree

INCREMENTS = {"G1": 0.03, "G2": 0.06}
SCEN = {g: make_scenario(inc, ELIG) for g, inc in INCREMENTS.items()}

# --------------------------------------------- 5. Support diagnostic -------
MU, SD = X0.mean(), X0.std().replace(0, 1)
Z0 = ((X0 - MU) / SD).to_numpy()
K = 10

def knn_mean_excl_self(tree, ref_idx, Zq, q_idx, k=K):
    dd, ii = tree.query(Zq, k=k + 1)
    keep = ref_idx[ii] != q_idx[:, None]
    sel = keep & (np.cumsum(keep, axis=1) <= k)
    assert (sel.sum(1) == k).all()
    return (dd * sel).sum(1) / k, (~keep).sum(1), ref_idx[ii][sel].reshape(-1, k)

def make_reference(mask):
    idx = np.where(mask)[0]
    tree = cKDTree(Z0[idx])
    d_loo, n_self, nb = knn_mean_excl_self(tree, idx, Z0[idx], idx)
    lo, vlo = np.percentile(d_loo, [95, 99])
    return {"idx": idx, "tree": tree, "d_loo": pd.Series(d_loo, index=idx), "thr_low": float(lo), "thr_vlow": float(vlo)}

REF_URB = make_reference(COMPARABLE)
log(f"\nsupport reference population n = {len(REF_URB['idx'])} (config = {CONFIG['support_diagnostic']['n_reference_cells']})")
log(f"thr_low (P95)  = {REF_URB['thr_low']!r}  (config = {CONFIG['support_diagnostic']['low_threshold_P95']!r})")
log(f"thr_vlow (P99) = {REF_URB['thr_vlow']!r}  (config = {CONFIG['support_diagnostic']['very_low_threshold_P99']!r})")
check("support reference population size matches config", len(REF_URB["idx"]) == CONFIG["support_diagnostic"]["n_reference_cells"])
check("support P95 threshold matches config", abs(REF_URB["thr_low"] - CONFIG["support_diagnostic"]["low_threshold_P95"]) < 1e-9)
check("support P99 threshold matches config", abs(REF_URB["thr_vlow"] - CONFIG["support_diagnostic"]["very_low_threshold_P99"]) < 1e-9)

wc_bin = np.clip((wc * 10).astype(int), 0, 9)
COND_P95 = pd.Series(tf).groupby(wc_bin).quantile(0.95)

def classify(d, mod, lo, vlo):
    return np.where(~mod, "unmodified", np.where(d > vlo, "very_low_support", np.where(d > lo, "low_support", "well_supported")))

def support(Xs, mod, ref):
    Zs = ((Xs - MU) / SD).to_numpy()
    q = np.where(mod)[0]
    d = np.full(EXPECTED_N, np.nan)
    if mod.any():
        dm, ns, nb = knn_mean_excl_self(ref["tree"], ref["idx"], Zs[mod], q)
        assert not (nb == q[:, None]).any()
        d[mod] = dm
    cond_exceed = mod & (Xs.tree_fraction.to_numpy() > COND_P95.reindex(wc_bin).to_numpy())
    return d, classify(d, mod, ref["thr_low"], ref["thr_vlow"]), cond_exceed

SUP = {g: support(SCEN[g][0], SCEN[g][1], REF_URB) for g in SCEN}

# --------------------------------------------- 6. G1/G2 predictions --------
DELTA = {}
for g, (Xs, mod, dt) in SCEN.items():
    ps = predict(Xs)
    d = ps - P0
    check(f"{g}: delta is zero for all unmodified cells", bool(np.allclose(d[~mod], 0, atol=1e-6)))
    DELTA[g] = d

results_ref = pd.read_csv(PATHS["results_ref"])
summary_ref = pd.read_csv(PATHS["summary_ref"]).set_index("scenario")

log("\n" + "=" * 78)
log("CELL-BY-CELL COMPARISON AGAINST Refined_Greening_Scenario_Results.csv")
log("=" * 78)

for g, (Xs, mod, dt) in SCEN.items():
    ref_g = results_ref[results_ref.scenario_name == g].set_index("cell_id").reindex(df.cell_id)
    ps = P0 + DELTA[g]
    corrected = BC + DELTA[g]

    diffs = {
        "tree_fraction_scenario": float(np.abs(Xs.tree_fraction.to_numpy() - ref_g.tree_fraction_scenario.to_numpy()).max()),
        "ndvi_scenario": float(np.abs(Xs.ndvi.to_numpy() - ref_g.ndvi_scenario.to_numpy()).max()),
        "delta_tree_pp": float(np.abs(100 * dt - ref_g.delta_tree_pp.to_numpy()).max()),
        "scenario_prediction": float(np.abs(ps - ref_g.scenario_prediction.to_numpy()).max()),
        "delta_lst_c": float(np.abs(DELTA[g] - ref_g.delta_lst_c.to_numpy()).max()),
        "scenario_corrected_lst_c": float(np.abs(corrected - ref_g.scenario_corrected_lst_c.to_numpy()).max()),
    }
    log(f"\n{g}: max abs differences vs reference CSV")
    for k, v in diffs.items():
        log(f"  {k:<28} {v:.6e}")
    for k, v in diffs.items():
        check(f"{g}.{k} within 1e-6", v < 1e-6, f"max diff = {v:.3e}")

    modified_ref = ref_g.modified.astype(bool).to_numpy()
    n_mod_mismatch = int((mod != modified_ref).sum())
    check(f"{g}: modified flag matches reference", n_mod_mismatch == 0, f"{n_mod_mismatch} mismatched cells")

    cls_ref = ref_g.support_class.to_numpy()
    n_cls_mismatch = int((SUP[g][1] != cls_ref).sum())
    check(f"{g}: support_class matches reference", n_cls_mismatch == 0, f"{n_cls_mismatch} mismatched cells")

    # aggregate cross-check against Refined_Greening_Summary.csv
    cool = -DELTA[g]
    mean_cooling_modified = float(cool[mod].mean())
    ref_mean_cooling_modified = float(summary_ref.loc[g, "modified_mean_cooling_C"])
    check(f"{g}: mean cooling (modified) matches summary CSV", abs(mean_cooling_modified - ref_mean_cooling_modified) < 1e-6,
          f"{mean_cooling_modified:.6f} vs {ref_mean_cooling_modified:.6f}")

# --------------------------------------------- 7. Support summary cross-check
support_ref = pd.read_csv(PATHS["support_ref"])
for g in SCEN:
    row = support_ref[(support_ref.scenario == g) & (support_ref.main_method == True)]
    if len(row) != 1:
        check(f"{g}: exactly one CORRECTED support summary row in reference", False, f"found {len(row)}")
        continue
    row = row.iloc[0]
    n_low_or_vlow = int(np.isin(SUP[g][1], ["low_support", "very_low_support"]).sum())
    check(f"{g}: n_low_or_very_low_support matches reference", n_low_or_vlow == int(row.n_low_or_very_low),
          f"{n_low_or_vlow} vs {int(row.n_low_or_very_low)}")

# --------------------------------------------- 8. Non-monotonic diagnostic --
TOL = 1e-6
COOL1, COOL2 = -DELTA["G1"], -DELTA["G2"]
NONMONO = ELIG & (COOL2 < COOL1 - TOL)
nonmono_ref = pd.read_csv(PATHS["nonmono_ref"])
ref_n = int(nonmono_ref.loc[nonmono_ref.group == "SUMMARY", "n_nonmonotonic_G2_lt_G1"].iloc[0])
check("non-monotonic G2<G1 cell count matches reference", int(NONMONO.sum()) == ref_n, f"{int(NONMONO.sum())} vs {ref_n}")

# --------------------------------------------- 9. Policy-relevant stats ----
log("\n" + "=" * 78)
log("DATA FOR INCREMENT INPUT POLICY (not a pass/fail check, informational)")
log("=" * 78)
log(f"comparable urban cells tree_fraction: min={tf_c.min():.4f} P50={np.percentile(tf_c,50):.4f} "
    f"P90={np.percentile(tf_c,90):.4f} P95={np.percentile(tf_c,95):.4f} P99={np.percentile(tf_c,99):.4f} max={tf_c.max():.4f}")
log(f"highest tree_fraction bin edge retained by n>=30 filter for the NDVI fit: {binned.index.max()}")
log(f"eligible cells (n={int(ELIG.sum())}) baseline tree_fraction: min={tf[ELIG].min():.4f} max={tf[ELIG].max():.4f} "
    f"(by definition D, all < 0.10)")
room_elig = np.clip(1.0 - wc[ELIG] - tf[ELIG], 0, None)
log(f"eligible cells 'room' = 1-built_up_wc2021-tree_fraction: min={room_elig.min():.4f} P10={np.percentile(room_elig,10):.4f} "
    f"P50={np.percentile(room_elig,50):.4f} P90={np.percentile(room_elig,90):.4f} max={room_elig.max():.4f}")
for test_pp in [3, 6, 10, 15, 20, 25, 30, 40, 50, 75, 100]:
    inc = test_pp / 100
    capped = int((room_elig < inc).sum())
    log(f"  requested +{test_pp:>3}pp: {capped:>5} / {int(ELIG.sum())} eligible cells ({100*capped/ELIG.sum():.1f}%) would be capacity-capped below the full request")

log("\n" + "=" * 78)
if FAILURES:
    log(f"RESULT: {len(FAILURES)} CHECK(S) FAILED:")
    for f in FAILURES:
        log(f"  - {f}")
else:
    log("RESULT: ALL CHECKS PASSED")
log("=" * 78)

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reproduce_check_report.txt")
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(LOG))
print(f"\nFull report written to {out_path}")
