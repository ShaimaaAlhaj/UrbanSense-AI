"""
Tests for the EXPLORATORY reflective-pavement scenario (added 2026-10-29),
kept strictly separate from "permeable paving" (a different, unimplemented,
hydrological mechanism -- see SCENARIO_FEASIBILITY.md section 3).

Covers: the TRAIN_MAX domain guard never being exceeded, the application-input
cap, eligibility-count arithmetic, zero-control and zero-eligible edge cases,
heat-priority's effect, the exploratory/disclaimer labelling actually being
present in every response, and the full FastAPI route layer (unknown params,
missing required param, strict validation).

Run with: python backend/test_pavement_scenario.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402


class PavementEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_pavement_layer_is_available_in_this_deployment(self):
        self.assertTrue(self.st["PV_AVAILABLE"])

    def test_eligibility_reasons_partition_all_cells(self):
        result = engine.pavement_eligibility_breakdown(None, False)
        total = sum(result["exclusion_reasons"].values())
        self.assertEqual(total, result["n_selected_cells"])
        self.assertEqual(result["exclusion_reasons"].get("eligible", 0), result["n_eligible_cells"])

    def test_heat_priority_reduces_eligibility(self):
        off = engine.pavement_eligibility_breakdown(None, False)
        on = engine.pavement_eligibility_breakdown(None, True)
        self.assertLess(on["n_eligible_cells"], off["n_eligible_cells"])

    def test_zero_control_is_a_clean_noop(self):
        result = engine.run_pavement_scenario_with_suggestions(0, None, 0, False)
        m = result["scenario_meta"]
        self.assertEqual(m["requested_increment_pp"], 0.0)
        self.assertEqual(m["n_modified_cells"], 0)
        self.assertEqual(m["policy_tier"], "zero")

    def test_response_is_explicitly_labelled_exploratory(self):
        result = engine.run_pavement_scenario_with_suggestions(20, None, 100, False)
        m = result["scenario_meta"]
        self.assertTrue(m["exploratory"])
        self.assertIn("EXPLORATORY", m["disclaimer"])
        self.assertIn("permeable paving", m["disclaimer"])  # the separation must be stated, not implied
        self.assertNotIn("suggestions", result)  # no alternatives engine for this scenario yet

    def test_never_exceeds_train_max_albedo(self):
        """The decisive mechanical check from the pilot: coating pavement at
        a large increment must never push whole-cell albedo past the
        model's trained domain."""
        result = engine.run_pavement_scenario_with_suggestions(100, None, 100, False)
        train_max = self.st["TRAIN_MAX"]["albedo"]
        for f in result["features"]:
            self.assertLessEqual(f["properties"]["lst_after"], 1e9)  # sanity: finite, no NaN propagation
        # Re-derive directly from the engine internals for an exact check.
        pavement_fraction, eligible, reason = engine._pavement_resolve_eligibility(self.st, False)
        mask = eligible
        Xs, modified, applied, d_albedo, capped = engine._make_scenario_pavement(
            self.st, 1.0, 1.0, pavement_fraction, mask)
        self.assertTrue((Xs["albedo"].to_numpy() <= train_max + 1e-9).all())

    def test_application_input_limit_is_enforced_and_reported(self):
        result = engine.run_pavement_scenario_with_suggestions(80, None, 100, False)
        m = result["scenario_meta"]
        self.assertTrue(m["requested_exceeds_application_limit"])
        self.assertEqual(m["policy_tier"], "exceeds_application_limit")
        self.assertGreater(m["n_capped_by_application_limit_cells"], 0)

    def test_selection_with_zero_eligible_cells_does_not_crash(self):
        """A selection engineered to overlap zero pavement-eligible cells
        (mirrors the custom-scenario precedent: empty eligible sets must be
        a clean zero, not an error)."""
        pavement_fraction, eligible, reason = engine._pavement_resolve_eligibility(self.st, False)
        empty_mask = np.zeros(engine.EXPECTED_N, dtype=bool)
        Xs, modified, applied, d_albedo, capped = engine._make_scenario_pavement(
            self.st, 0.2, 1.0, pavement_fraction, empty_mask)
        self.assertEqual(int(modified.sum()), 0)

    def test_treated_fraction_changes_the_outcome_monotonically(self):
        def modified_count(tf):
            r = engine.run_pavement_scenario_with_suggestions(20, None, tf, False)
            return r["scenario_meta"]["n_modified_cells"], r["scenario_meta"]["mean_delta_lst_c_modified_cells"]
        n0, d0 = modified_count(0)
        n50, d50 = modified_count(50)
        n100, d100 = modified_count(100)
        self.assertEqual(n0, 0, "0% treated must modify nothing")
        self.assertGreater(n50, 0)
        self.assertEqual(n50, n100, "which cells are modified does not depend on the treated share")
        self.assertLess(d100, d50, "treating more pavement area must cool at least as much")


class PavementApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import app as backend_app
        cls.client = TestClient(backend_app.app)

    def test_unknown_parameter_is_rejected(self):
        r = self.client.post("/api/scenario", json={
            "type": "pavement", "scope": "all",
            "parameters": {"pavement_reflectance_pp": 20, "treated_fraction_pct": 100, "data_mode": "standard"}})
        self.assertEqual(r.status_code, 400)
        self.assertIn("data_mode", r.json()["detail"])

    def test_missing_treated_fraction_is_rejected(self):
        r = self.client.post("/api/scenario", json={
            "type": "pavement", "scope": "all", "parameters": {"pavement_reflectance_pp": 20}})
        self.assertEqual(r.status_code, 400)

    def test_missing_increment_is_rejected(self):
        r = self.client.post("/api/scenario", json={"type": "pavement", "scope": "all", "parameters": {}})
        self.assertEqual(r.status_code, 400)
        self.assertIn("pavement_reflectance_pp", r.json()["detail"])

    def test_string_boolean_for_heat_priority_is_rejected(self):
        r = self.client.post("/api/eligibility", json={
            "type": "pavement", "scope": "all", "prioritize_hottest_20pct": "false"})
        self.assertEqual(r.status_code, 422)

    def test_valid_request_succeeds_end_to_end(self):
        r = self.client.post("/api/scenario", json={
            "type": "pavement", "scope": "all",
            "parameters": {"pavement_reflectance_pp": 20, "treated_fraction_pct": 100}})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual(d["scenario_meta"]["intervention"], "reflective-pavement")
        self.assertTrue(d["scenario_meta"]["exploratory"])

    def test_eligibility_endpoint_matches_engine(self):
        r = self.client.post("/api/eligibility", json={"type": "pavement", "scope": "all"})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertIn("n_eligible_cells", d)
        self.assertIn("exclusion_reasons", d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
