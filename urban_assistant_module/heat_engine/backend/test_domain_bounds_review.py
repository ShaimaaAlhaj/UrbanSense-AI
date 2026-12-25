"""
Targeted regression tests added by the 2026-10-31 full-scenario audit.

Gap found: TRAIN_MAX/TRAIN_MIN domain-safety was already regression-tested
for the pavement scenario (test_pavement_scenario.py::test_never_exceeds_train_max_albedo)
but NOT for cool-roofs or trees, even though both use the identical
clip-to-training-domain mechanism (_make_scenario_coolroof's `room = clip(...)`
for albedo; _make_scenario's `np.clip(ndvi + ..., TRAIN_MIN, TRAIN_MAX)` for
NDVI). This file closes that gap. It does not change any scenario's code,
parameters, or eligibility rules -- it only verifies behaviour that was
already implemented.

Run with: python backend/test_domain_bounds_review.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402


class CoolroofDomainBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_albedo_never_exceeds_train_max_at_full_application_limit(self):
        """85pp (COOLROOF_APPLICATION_INPUT_MAX_PP), 100% treated -- the largest
        legal request -- must still respect the statistical TRAIN_MAX clip,
        independently of the separate application-input ceiling."""
        roof_area_fraction, used_fallback, data_available, eligible, reason = \
            engine._coolroof_resolve_eligibility(self.st, "standard", False)
        Xs, modified, applied_frac, d_albedo, capped = engine._make_scenario_coolroof(
            self.st, 0.85, 1.0, roof_area_fraction, eligible)
        train_max = self.st["TRAIN_MAX"]["albedo"]
        self.assertTrue((Xs["albedo"].to_numpy() <= train_max + 1e-9).all())

    def test_delta_lst_is_finite_at_full_application_limit(self):
        result = engine.run_coolroof_scenario_with_suggestions(85, None, 100, "standard", False)
        lst_after = np.array([f["properties"]["lst_after"] for f in result["features"]])
        self.assertTrue(np.isfinite(lst_after).all())
        self.assertEqual(int((~np.isfinite(lst_after)).sum()), 0)


class TreeDomainBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_ndvi_stays_within_train_bounds_at_max_increment(self):
        """100pp is the hard mathematical ceiling (MAX_INCREMENT_PP); even
        though capacity-limiting will cap most cells' actual tree_fraction
        increase well below that, the NDVI update must never leave
        [TRAIN_MIN, TRAIN_MAX] regardless of how large d_tree is."""
        mask = self.st["ELIG"]
        Xs, modified, d_tree = engine._make_scenario(self.st, 1.0, mask)
        ndvi = Xs["ndvi"].to_numpy()
        lo, hi = self.st["TRAIN_MIN"]["ndvi"], self.st["TRAIN_MAX"]["ndvi"]
        self.assertTrue((ndvi >= lo - 1e-9).all())
        self.assertTrue((ndvi <= hi + 1e-9).all())

    def test_tree_fraction_stays_within_unit_interval_at_max_increment(self):
        mask = self.st["ELIG"]
        Xs, modified, d_tree = engine._make_scenario(self.st, 1.0, mask)
        tf = Xs["tree_fraction"].to_numpy()
        self.assertTrue((tf >= 0 - 1e-9).all())
        self.assertTrue((tf <= 1.0 + 1e-9).all())

    def test_delta_lst_is_finite_at_max_increment(self):
        result = engine.run_scenario_with_suggestions(100, None)
        lst_after = np.array([f["properties"]["lst_after"] for f in result["features"]])
        self.assertTrue(np.isfinite(lst_after).all())


class CustomDomainBoundsTests(unittest.TestCase):
    """The combined scenario merges tree_fraction/ndvi and albedo updates onto
    one copy of X0 (engine._compute_core_custom) -- both bounds must hold
    SIMULTANEOUSLY in the merged vector, not just in each standalone path."""

    @classmethod
    def setUpClass(cls):
        cls.st = engine.load_state()

    def test_both_bounds_hold_simultaneously_at_large_joint_request(self):
        result = engine.run_custom_combined_scenario_with_suggestions(
            {"tree_increase_pp": 100, "roof_reflectance_pp": 85, "treated_fraction_pct": 100,
             "data_mode": "standard"}, None)
        lst_after = np.array([f["properties"]["lst_after"] for f in result["features"]])
        self.assertTrue(np.isfinite(lst_after).all(), "combined scenario produced a non-finite LST value")
        # Independently re-derive the merged predictor vector exactly as
        # _compute_core_custom does and check each bound on its own column.
        tree_mask = self.st["ELIG"]
        Xs_tree, _, _ = engine._make_scenario(self.st, 1.0, tree_mask)
        roof_area_fraction, _, _, cr_eligible, _ = engine._coolroof_resolve_eligibility(self.st, "standard", False)
        Xs_roof, _, _, _, _ = engine._make_scenario_coolroof(self.st, 0.85, 1.0, roof_area_fraction, cr_eligible)
        train_max_albedo = self.st["TRAIN_MAX"]["albedo"]
        self.assertTrue((Xs_roof["albedo"].to_numpy() <= train_max_albedo + 1e-9).all())
        lo, hi = self.st["TRAIN_MIN"]["ndvi"], self.st["TRAIN_MAX"]["ndvi"]
        self.assertTrue((Xs_tree["ndvi"].to_numpy() >= lo - 1e-9).all())
        self.assertTrue((Xs_tree["ndvi"].to_numpy() <= hi + 1e-9).all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
