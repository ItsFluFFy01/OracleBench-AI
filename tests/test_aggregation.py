"""Tests unitaires pour oraclebench/aggregation.py."""

import unittest

from oraclebench.aggregation import (
    aggregate_all_baselines,
    aggregate_baseline,
    reputation_weighted_mean,
    trimmed_mean,
)
from oraclebench.reputation import ReputationEngine


class TestAggregation(unittest.TestCase):
    """Vérifie mean, median, trimmed mean et reputation weighted."""

    def test_baselines_with_spike_outlier(self) -> None:
        values = [3420.1, 3419.8, 3421.2, 3420.5, 4020.5]
        weights = [1.0, 1.0, 1.0, 1.0, 0.0]
        res = aggregate_all_baselines(values, trim_ratio=0.2, weights=weights)
        self.assertEqual(res["mean"], 3540.42)
        self.assertEqual(res["median"], 3420.5)
        self.assertEqual(res["trimmed"], 3420.6)
        self.assertEqual(res["weighted"], 3420.4)

    def test_reputation_weighted_with_reputation_engine(self) -> None:
        eng = ReputationEngine(oracle_ids=["oracle_01", "oracle_02", "oracle_03"])
        eng.update({"oracle_01": False, "oracle_02": False, "oracle_03": True})
        eng.update({"oracle_01": False, "oracle_02": False, "oracle_03": True})
        rep = eng.get()

        values = [3420.0, 3422.0, 4020.0]
        oracle_ids = ["oracle_01", "oracle_02", "oracle_03"]
        weighted_val = aggregate_baseline(values, "weighted", weights=rep, oracle_ids=oracle_ids)
        mean_val = aggregate_baseline(values, "mean")
        self.assertLess(weighted_val, mean_val)

    def test_reputation_weighted_fallbacks(self) -> None:
        # Poids tous nuls -> repli sur la moyenne simple
        self.assertEqual(reputation_weighted_mean([3420.0, 3424.0], weights=[0.0, 0.0]), 3422.0)
        # Sans poids -> moyenne simple
        self.assertEqual(reputation_weighted_mean([3420.0, 3424.0]), 3422.0)

    def test_trimmed_mean_small_list_fallback(self) -> None:
        self.assertEqual(trimmed_mean([3420.0, 3422.0], trim_ratio=0.2), 3421.0)
        self.assertEqual(trimmed_mean([3420.0], trim_ratio=0.2), 3420.0)

    def test_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            aggregate_baseline([], "mean")
        with self.assertRaises(ValueError):
            aggregate_baseline([3420.0, 3421.0], "unknown")
        with self.assertRaises(ValueError):
            trimmed_mean([3420.0, 3421.0], trim_ratio=0.5)
        with self.assertRaises(ValueError):
            reputation_weighted_mean([3420.0, 3421.0], weights=[1.0])
        with self.assertRaises(ValueError):
            reputation_weighted_mean([3420.0, 3421.0], weights=[-0.1, 1.0])
        with self.assertRaises(ValueError):
            reputation_weighted_mean([3420.0, 3421.0], weights={"oracle_01": 1.0})


if __name__ == "__main__":
    unittest.main()
