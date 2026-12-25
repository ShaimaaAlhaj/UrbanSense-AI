"""
Regression tests for the defects reproduced and fixed in the 2026-10-28
review (see INTEGRATION.md Phase 18): per-cell eligibility fields on the
combined scenario, unified strict API validation across /api/scenario and
/api/eligibility, unknown/misspelled-parameter rejection, and the
self-contained (no second fetch needed) population snapshot.

Complements -- does not replace -- backend/test_bugfix_review.py,
backend/reproduce_check.py, backend/custom_scenario_check.py and
dist/test_frontend_logic.js.

Run with: python backend/test_session4_review.py
"""
import os
import sys
import unittest

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import app as backend_app  # noqa: E402


class UnifiedValidationTests(unittest.TestCase):
    """/api/scenario was already strict about JSON booleans; /api/eligibility
    silently coerced "false"/"true"/0/1 through Pydantic. Both must now agree,
    and a misspelled parameter must be a loud error, not a silent zero run."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(backend_app.app)

    def test_eligibility_rejects_string_false(self):
        """The exact reported case: "false" used to be accepted (and, worse,
        coerced to the boolean False, so it LOOKED right while silently
        disagreeing with /api/scenario's strict policy for the same value)."""
        r = self.client.post("/api/eligibility", json={
            "type": "cool-roofs", "scope": "all", "data_mode": "standard",
            "prioritize_hottest_20pct": "false"})
        self.assertEqual(r.status_code, 422, r.text)

    def test_eligibility_rejects_string_true_and_numbers(self):
        for bad in ("true", 0, 1):
            with self.subTest(value=bad):
                r = self.client.post("/api/eligibility", json={
                    "type": "cool-roofs", "scope": "all", "prioritize_hottest_20pct": bad})
                self.assertEqual(r.status_code, 422, f"{bad!r} -> {r.text}")

    def test_eligibility_accepts_real_booleans(self):
        for good in (True, False):
            with self.subTest(value=good):
                r = self.client.post("/api/eligibility", json={
                    "type": "cool-roofs", "scope": "all", "prioritize_hottest_20pct": good})
                self.assertEqual(r.status_code, 200, r.text)

    def test_both_endpoints_agree_on_the_same_bad_value(self):
        """The point of the fix: one policy, not two. The SAME non-boolean
        value must be rejected by both endpoints (the status codes differ by
        layer -- 422 from Pydantic, 400 from the engine validator -- but
        neither may accept it)."""
        elig = self.client.post("/api/eligibility", json={
            "type": "cool-roofs", "scope": "all", "prioritize_hottest_20pct": "false"})
        scen = self.client.post("/api/scenario", json={
            "type": "cool-roofs", "scope": "all",
            "parameters": {"roof_reflectance_pp": 20, "treated_fraction_pct": 100,
                           "prioritize_hottest_20pct": "false"}})
        self.assertGreaterEqual(elig.status_code, 400)
        self.assertGreaterEqual(scen.status_code, 400)

    def test_misspelled_parameter_is_rejected_not_silently_zero(self):
        """Reported: a custom request with tree_increas_pp returned HTTP 200
        and silently became a zero run."""
        r = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all", "parameters": {"tree_increas_pp": 6}})
        self.assertEqual(r.status_code, 400, r.text)
        detail = r.json()["detail"]
        self.assertIn("tree_increas_pp", detail)
        self.assertIn("tree_increase_pp", detail, "the error should suggest the correct spelling")

    def test_ui_only_flags_are_rejected_at_the_api(self):
        """enable_tree/enable_roof are frontend-only intent flags (see
        dist/setup.js); they must never be silently accepted server-side,
        which is what guarantees the frontend really does strip them."""
        r = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all",
            "parameters": {"tree_increase_pp": 6, "enable_tree": True}})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("enable_tree", r.json()["detail"])

    def test_unknown_top_level_field_is_rejected(self):
        r = self.client.post("/api/scenario", json={
            "type": "trees", "scope": "all", "parameters": {"tree_increase_pp": 6}, "boundz": None})
        self.assertEqual(r.status_code, 422, r.text)

    def test_boolean_in_a_numeric_field_is_rejected(self):
        r = self.client.post("/api/scenario", json={
            "type": "trees", "scope": "all", "parameters": {"tree_increase_pp": True}})
        self.assertEqual(r.status_code, 400, r.text)

    def test_intentional_zero_control_request_still_works(self):
        """Strictness must not break the legitimate zero-control case."""
        r = self.client.post("/api/scenario", json={"type": "custom", "scope": "all", "parameters": {}})
        self.assertEqual(r.status_code, 200, r.text)
        m = r.json()["scenario_meta"]
        self.assertEqual(m["requested_tree_increase_pp"], 0.0)
        self.assertEqual(m["requested_roof_reflectance_pp"], 0.0)
        self.assertEqual(m["n_modified_cells"], 0)

    def test_roof_request_with_zero_treated_area_modifies_nothing(self):
        """A nonzero reflectance increase applied to 0% of the roof area is a
        valid request that must modify zero cells -- the backend half of the
        "must not say 'intervention applied'" requirement (the UI half is
        dist/test_frontend_logic.js's runOutcome zero_treated case)."""
        r = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all",
            "parameters": {"roof_reflectance_pp": 20, "treated_fraction_pct": 0}})
        self.assertEqual(r.status_code, 200, r.text)
        m = r.json()["scenario_meta"]
        self.assertEqual(m["requested_roof_reflectance_pp"], 20.0)
        self.assertEqual(m["treated_fraction_pct"], 0.0)
        self.assertGreater(m["n_eligible_cells_roof"], 0, "cells ARE eligible -- this is not a no-eligible case")
        self.assertEqual(m["n_modified_cells"], 0, "0% treated area must modify nothing")


class CustomPerCellEligibilityTests(unittest.TestCase):
    """The combined scenario's per-cell features must carry explicit,
    independently-meaningful eligibility flags -- the response previously had
    no eligibility field at all, which is what left the merged frontend
    features with eligible=false for every cell including modified ones."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(backend_app.app)
        r = cls.client.post("/api/scenario", json={
            "type": "custom", "scope": "all",
            "parameters": {"tree_increase_pp": 6, "roof_reflectance_pp": 20, "treated_fraction_pct": 100}})
        assert r.status_code == 200, r.text
        cls.payload = r.json()
        cls.by_id = {f["properties"]["cell_id"]: f["properties"] for f in cls.payload["features"]}

    def test_every_feature_has_the_three_eligibility_fields(self):
        for key in ("eligible_tree", "eligible_roof", "eligible_union"):
            self.assertTrue(all(key in p for p in self.by_id.values()), f"missing {key}")

    def test_union_field_is_consistent_per_cell(self):
        for p in self.by_id.values():
            self.assertEqual(p["eligible_union"], p["eligible_tree"] or p["eligible_roof"])

    def test_modified_cells_are_always_eligible_for_their_component(self):
        for p in self.by_id.values():
            if p["modified_tree"]:
                self.assertTrue(p["eligible_tree"], f"cell {p['cell_id']} modified by tree but not tree-eligible")
            if p["modified_roof"]:
                self.assertTrue(p["eligible_roof"], f"cell {p['cell_id']} modified by roof but not roof-eligible")

    def test_reported_cell_295131_retains_its_tree_increment(self):
        p = self.by_id["295131"]
        self.assertEqual(p["delta_tree_pp_actual"], 6.0)
        self.assertTrue(p["modified_tree"])

    def test_reported_cell_295128_is_roof_eligible_but_not_tree_eligible(self):
        """The exact asymmetry the reported bug hinged on."""
        p = self.by_id["295128"]
        self.assertTrue(p["eligible_roof"])
        self.assertFalse(p["eligible_tree"])

    def test_per_cell_counts_match_the_scenario_meta_counts(self):
        m = self.payload["scenario_meta"]
        self.assertEqual(sum(1 for p in self.by_id.values() if p["eligible_tree"]), m["n_eligible_cells_tree"])
        self.assertEqual(sum(1 for p in self.by_id.values() if p["eligible_roof"]), m["n_eligible_cells_roof"])
        self.assertEqual(sum(1 for p in self.by_id.values() if p["modified_tree"]), m["n_modified_cells_tree"])
        self.assertEqual(sum(1 for p in self.by_id.values() if p["modified_roof"]), m["n_modified_cells_roof"])

    def test_eligibility_is_activation_independent(self):
        """A component requested at 0pp still reports its STRUCTURAL
        eligibility -- the frontend is what narrows this to "active only"
        (see dist/scenario-core.js mergeRun), and it can only do that if the
        backend reports the unnarrowed truth."""
        r = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all", "parameters": {"tree_increase_pp": 6}})
        self.assertEqual(r.status_code, 200)
        by_id = {f["properties"]["cell_id"]: f["properties"] for f in r.json()["features"]}
        self.assertTrue(by_id["295128"]["eligible_roof"], "roof eligibility must be reported even at 0pp")
        self.assertFalse(by_id["295128"]["modified_roof"], "but nothing may actually be modified by it")


class PopulationSnapshotTests(unittest.TestCase):
    """The results page used to re-fetch the baseline hot-threshold figure
    from /api/population on every load. Those figures must now be part of the
    scenario response itself, so a saved run is self-contained."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(backend_app.app)

    def test_scenario_population_summary_includes_hot_threshold_fields(self):
        r = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all", "parameters": {"tree_increase_pp": 6}})
        ps = r.json()["population_summary"]
        self.assertTrue(ps["available"])
        for key in ("baseline_hot_threshold_c", "baseline_hot_threshold_definition",
                    "n_selected_cells_at_or_above_hot_threshold",
                    "resident_population_est_selected_at_or_above_hot_threshold",
                    "population_source", "population_data_year"):
            self.assertIn(key, ps, f"population_summary missing {key} -- results page would need a second fetch")

    def test_inline_hot_threshold_matches_the_standalone_endpoint(self):
        """The inlined figures must be the SAME numbers /api/population
        returns for the same selection -- an inlined copy that quietly
        disagreed would be worse than the extra fetch it replaced."""
        bounds = [[31.90, 35.85], [31.99, 35.95]]
        scen = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "area", "bounds": bounds,
            "parameters": {"tree_increase_pp": 6}}).json()["population_summary"]
        base = self.client.post("/api/population", json={"scope": "area", "bounds": bounds}).json()
        self.assertEqual(scen["baseline_hot_threshold_c"], base["baseline_hot_threshold_c"])
        self.assertEqual(scen["n_selected_cells_at_or_above_hot_threshold"],
                         base["n_selected_cells_at_or_above_hot_threshold"])
        self.assertEqual(scen["resident_population_est_selected_at_or_above_hot_threshold"],
                         base["resident_population_est_selected_at_or_above_hot_threshold"])
        self.assertEqual(scen["resident_population_est_selected"], base["resident_population_est_selected"])

    def test_methodology_version_changed_so_older_runs_are_flagged(self):
        """Saved runs predating these fields must be caught by the existing
        version check rather than rendered with silently-missing indicators."""
        self.assertIn("population-v3", engine.ENGINE_METHODOLOGY_VERSION)
        self.assertIn("custom-v2", engine.ENGINE_METHODOLOGY_VERSION)


class SmallAreaAndHeatPriorityTests(unittest.TestCase):
    """Matrix coverage the brief asks for: small-area vs full-study runs, and
    heat-priority on/off, on the combined pathway."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(backend_app.app)
        cls.bounds = [[31.94, 35.89], [31.97, 35.93]]

    def test_small_area_run_selects_fewer_cells_than_citywide(self):
        small = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "area", "bounds": self.bounds,
            "parameters": {"tree_increase_pp": 6}}).json()["scenario_meta"]
        full = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all", "parameters": {"tree_increase_pp": 6}}).json()["scenario_meta"]
        self.assertLess(small["n_selected_cells"], full["n_selected_cells"])
        self.assertLessEqual(small["n_modified_cells"], full["n_modified_cells"])

    def test_heat_priority_reduces_roof_modification_only(self):
        off = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all",
            "parameters": {"tree_increase_pp": 6, "roof_reflectance_pp": 20,
                           "treated_fraction_pct": 100, "prioritize_hottest_20pct": False}}).json()["scenario_meta"]
        on = self.client.post("/api/scenario", json={
            "type": "custom", "scope": "all",
            "parameters": {"tree_increase_pp": 6, "roof_reflectance_pp": 20,
                           "treated_fraction_pct": 100, "prioritize_hottest_20pct": True}}).json()["scenario_meta"]
        self.assertLess(on["n_modified_cells_roof"], off["n_modified_cells_roof"])
        self.assertEqual(on["n_modified_cells_tree"], off["n_modified_cells_tree"],
                         "heat-priority is roof-only and must not affect the tree component")

    def test_partial_roof_treatment_is_between_zero_and_full(self):
        def mean_delta(tf):
            m = self.client.post("/api/scenario", json={
                "type": "custom", "scope": "all",
                "parameters": {"roof_reflectance_pp": 20, "treated_fraction_pct": tf}}).json()["scenario_meta"]
            return m["mean_delta_lst_c_modified_cells"], m["n_modified_cells"]
        d0, n0 = mean_delta(0)
        d50, n50 = mean_delta(50)
        d100, n100 = mean_delta(100)
        self.assertEqual(n0, 0, "0% treated must modify nothing")
        self.assertGreater(n50, 0)
        self.assertEqual(n50, n100, "which cells are modified does not depend on the treated share")
        self.assertLess(d100, d50, "treating more roof area must produce at least as much cooling")


if __name__ == "__main__":
    unittest.main(verbosity=2)
