"""Tests unitaires pour oraclebench/metrics_value.py."""

import unittest

from oraclebench.metrics_value import (
    compare_methods_dataframe,
    compare_methods_metrics,
    compute_mae,
    compute_relative_error,
    compute_rmse,
    compute_round_error,
    compute_value_metrics,
)


class TestMetricsValue(unittest.TestCase):
    """Vérifie MAE, RMSE, erreur relative et la comparaison multi-méthodes."""

    def test_exact_metrics(self) -> None:
        y_true = [100.0, 200.0]
        y_pred = [110.0, 180.0]
        # Erreurs absolues: 10, 20 -> MAE = 15.0
        # Erreurs carrées: 100, 400 -> mean = 250 -> RMSE = 15.81
        # Erreurs relatives: 10%, 10% -> 10.0%
        self.assertEqual(compute_mae(y_true, y_pred), 15.0)
        self.assertEqual(compute_rmse(y_true, y_pred), 15.81)
        self.assertEqual(compute_relative_error(y_true, y_pred), 10.0)
        self.assertEqual(compute_round_error(100.0, 110.0), 10.0)

        metrics = compute_value_metrics(y_true, y_pred)
        self.assertEqual(metrics, {"mae": 15.0, "rmse": 15.81, "relative_error_pct": 10.0})

    def test_compare_methods(self) -> None:
        y_true = [3420.0, 3425.0, 3430.0]
        preds = {
            "mean": [3500.0, 3525.0, 3530.0],
            "median": [3422.0, 3426.0, 3431.0],
            "ai": [3420.5, 3425.0, 3430.2],
        }
        res = compare_methods_metrics(y_true, preds)
        self.assertIn("mean", res)
        self.assertIn("median", res)
        self.assertIn("ai", res)
        self.assertLess(res["ai"]["mae"], res["median"]["mae"])
        self.assertLess(res["median"]["mae"], res["mean"]["mae"])

        df = compare_methods_dataframe(y_true, preds)
        self.assertEqual(df.iloc[0]["method"], "ai")

    def test_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            compute_mae([], [])
        with self.assertRaises(ValueError):
            compute_mae([100.0], [100.0, 101.0])
        with self.assertRaises(ValueError):
            compute_relative_error([0.0, 100.0], [1.0, 100.0])
        with self.assertRaises(ValueError):
            compare_methods_metrics([100.0], {})


if __name__ == "__main__":
    unittest.main()
