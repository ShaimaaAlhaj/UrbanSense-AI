"""
Focused regression tests for the five bugs reproduced and fixed in this
review (see INTEGRATION.md Phase 17): the boolean-truthiness validation bug,
the custom-scenario eligibility fall-through bug, and edge cases around
population availability / zero-eligible selections for the combined
scenario. Complements (does not replace) backend/reproduce_check.py and
backend/custom_scenario_check.py.

Run with: python backend/test_bugfix_review.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402


class BooleanValidationTests(unittest.TestCase):
    """The core bug: bool("false") == True in Python. engine._validate_bool_param
    must reject every non-boolean JSON type, not guess from truthiness."""

    def test_real_booleans_pass_through(self):
        self.assertIs(engine._validate_bool_param(True, "x"), True)
        self.assertIs(engine._validate_bool_param(False, "x"), False)

    def test_none_uses_default(self):
        self.assertIs(engine._validate_bool_param(None, "x", default=False), False)
        self.assertIs(engine._validate_bool_param(None, "x", default=True), True)

    def test_string_false_is_rejected_not_coerced_to_true(self):
        """This is the exact bug: bool("false") is True in plain Python."""
        self.assertEqual(bool("false"), True)  # sanity check the bug would otherwise exist
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param("false", "prioritize_hottest_20pct")

    def test_string_true_is_also_rejected(self):
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param("true", "prioritize_hottest_20pct")

    def test_numbers_are_rejected(self):
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param(1, "x")
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param(0, "x")

    def test_list_and_dict_are_rejected(self):
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param([], "x")
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_bool_param({}, "x")

    def test_data_mode_empty_string_is_rejected_not_silently_defaulted(self):
        """The old `data_mode or "standard"` pattern would have silently
        replaced an explicitly-sent "" with the default instead of
        rejecting it -- now it must raise."""
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_data_mode("")

    def test_data_mode_none_uses_default(self):
        self.assertEqual(engine._validate_data_mode(None), "standard")

    def test_data_mode_boolean_is_rejected(self):
        with self.assertRaises(engine.InvalidScenarioInput):
            engine._validate_data_mode(True)


class CustomEligibilityEndpointTests(unittest.TestCase):
    """The type:"custom" eligibility fall-through bug: POST /api/eligibility
    used to silently return greening-only results for type=custom."""

    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_union_formula_holds_citywide(self):
        result = engine.custom_eligibility_breakdown(None, "standard", False)
        n_union = result["n_eligible_cells_union"]
        n_tree = result["n_eligible_cells_tree"]
        n_roof = result["n_eligible_cells_roof"]
        n_both = result["n_eligible_cells_both"]
        self.assertEqual(n_union, n_tree + n_roof - n_both)
        # Known citywide values from this project's own reference data (see
        # DATA_SOURCES.md / reproduce_check_report.txt) -- re-asserted here so
        # a future change to eligibility rules is caught by this test too.
        self.assertEqual(n_tree, 2289)
        self.assertGreater(n_roof, 0)

    def test_result_is_not_silently_greening_only(self):
        """Direct regression test for the actual bug: the combined result
        must expose roof-specific fields at all (the old fallback,
        eligibility_breakdown(), does not have these keys)."""
        result = engine.custom_eligibility_breakdown(None, "standard", False)
        for key in ("n_eligible_cells_roof", "n_eligible_cells_both", "n_eligible_cells_union",
                    "exclusion_reasons_roof", "eligible_cell_ids_roof"):
            self.assertIn(key, result, f"custom eligibility result missing {key} -- looks like the greening-only fallback")

    def test_heat_priority_reduces_roof_eligibility(self):
        off = engine.custom_eligibility_breakdown(None, "standard", False)
        on = engine.custom_eligibility_breakdown(None, "standard", True)
        self.assertLess(on["n_eligible_cells_roof"], off["n_eligible_cells_roof"])
        self.assertEqual(on["n_eligible_cells_tree"], off["n_eligible_cells_tree"],
                          "heat-priority is roof-only and must not affect tree eligibility")

    def test_app_layer_routes_custom_to_combined_not_greening_only(self):
        """End-to-end through the actual FastAPI route function (not just the
        engine function), reproducing the exact reported bug location."""
        import app as backend_app  # backend/app.py
        from app import EligibilityRequest
        body = EligibilityRequest(type="custom", scope="all", data_mode="standard", prioritize_hottest_20pct=False)
        result = backend_app.post_eligibility(body)
        self.assertIn("n_eligible_cells_roof", result)
        self.assertIn("n_eligible_cells_union", result)


class ZeroAndDisabledComponentTests(unittest.TestCase):
    """Both components disabled / zero increments must be a clean no-op, not
    an error -- and a selection engineered to contain zero cells eligible
    for ONE component must not crash the other component's computation."""

    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_both_components_zero_is_a_clean_noop(self):
        result = engine.run_custom_combined_scenario_with_suggestions({}, None)
        m = result["scenario_meta"]
        self.assertEqual(m["requested_tree_increase_pp"], 0.0)
        self.assertEqual(m["requested_roof_reflectance_pp"], 0.0)
        self.assertEqual(m["n_modified_cells"], 0)
        self.assertEqual(m["n_modified_cells_tree"], 0)
        self.assertEqual(m["n_modified_cells_roof"], 0)

    def test_tree_only_component_active_roof_untouched(self):
        result = engine.run_custom_combined_scenario_with_suggestions({"tree_increase_pp": 3}, None)
        m = result["scenario_meta"]
        self.assertGreater(m["n_modified_cells_tree"], 0)
        self.assertEqual(m["n_modified_cells_roof"], 0)
        self.assertEqual(m["n_modified_cells_both"], 0)
        self.assertEqual(m["n_modified_cells"], m["n_modified_cells_tree"])

    def test_selection_eligible_for_tree_only_not_roof(self):
        """White-box: construct a selection mask directly from cells that ARE
        tree-eligible but are NOT roof-eligible (a real, non-empty set in
        this dataset), bypassing lat/lon bounds entirely, and confirm the
        roof side degrades to zero cleanly rather than erroring."""
        st = self.st
        roof_area_fraction, used_fallback, data_available, cr_eligible, _ = engine._coolroof_resolve_eligibility(st, "standard", False)
        tree_only_mask = st["ELIG"] & (~cr_eligible)
        self.assertGreater(int(tree_only_mask.sum()), 0, "expected at least one tree-eligible, non-roof-eligible cell in this dataset")
        sel = tree_only_mask
        meta, delta_lst, modified, modified_tree, modified_roof, *_ = engine._compute_core_custom(
            st, 6.0, 20.0, 100.0, "standard", False, sel)
        self.assertEqual(int(modified_roof.sum()), 0)
        self.assertGreater(int(modified_tree.sum()), 0)

    def test_selection_with_zero_eligible_cells_for_either_component(self):
        """A selection mask engineered to overlap neither eligibility mask at
        all -- the combined engine must report zero modified cells for BOTH
        components, not raise."""
        st = self.st
        roof_area_fraction, used_fallback, data_available, cr_eligible, _ = engine._coolroof_resolve_eligibility(st, "standard", False)
        neither_mask = (~st["ELIG"]) & (~cr_eligible)
        self.assertGreater(int(neither_mask.sum()), 0, "expected at least one cell eligible for neither component")
        meta, delta_lst, modified, modified_tree, modified_roof, *_ = engine._compute_core_custom(
            st, 6.0, 20.0, 100.0, "standard", False, neither_mask)
        self.assertEqual(int(modified_tree.sum()), 0)
        self.assertEqual(int(modified_roof.sum()), 0)
        self.assertEqual(int(modified.sum()), 0)


class PopulationAvailabilityTests(unittest.TestCase):
    """Population-zero (a real cell with ~0 residents) and population-layer-
    unavailable (the whole optional file missing) must both be handled
    explicitly -- never silently presented as the other."""

    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_population_layer_is_available_in_this_deployment(self):
        self.assertIsNotNone(self.st["POP_EST"], "expected the population layer to be built in this deployment")

    def test_population_unavailable_is_reported_explicitly_not_as_zero(self):
        """Simulates the 'layer not built' case by constructing a minimal
        fake state with POP_EST=None, exactly what _load_population returns
        when the file is missing -- confirms the summary functions report
        {'available': False, ...}, never a silent zero total."""
        fake_st = dict(self.st)
        fake_st["POP_EST"] = None
        fake_st["POP_COVERAGE"] = None
        n = engine.EXPECTED_N
        sel = np.ones(n, dtype=bool)
        modified = np.zeros(n, dtype=bool)
        delta_lst = np.zeros(n)
        result = engine._population_scenario_summary(fake_st, sel, modified, delta_lst)
        self.assertEqual(result, {"available": False, "reason": "population_by_cell.csv not found -- run scripts/build_population_by_cell.py"})

    def test_population_zero_cell_is_distinguished_from_unavailable(self):
        """A real cell with (near-)zero estimated population must still
        report available=True with a real (near-zero) number, never
        confused with the whole-layer-unavailable case above."""
        pop = self.st["POP_EST"]
        zero_idx = np.where(pop <= 1e-9)[0]
        self.assertGreater(len(zero_idx), 0, "expected at least one near-zero-population cell in this dataset")
        n = engine.EXPECTED_N
        sel = np.zeros(n, dtype=bool)
        sel[zero_idx[0]] = True
        modified = np.zeros(n, dtype=bool)
        delta_lst = np.zeros(n)
        result = engine._population_scenario_summary(self.st, sel, modified, delta_lst)
        self.assertTrue(result["available"])
        self.assertEqual(result["resident_population_est_selected"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
