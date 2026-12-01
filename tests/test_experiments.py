"""Tests d'intégration pour experiments/run_experiments.py (Partie A + Partie B)."""

import json
from pathlib import Path
import tempfile
import unittest

from experiments.run_experiments import ALL_METHODS, run_campaign


class TestExperiments(unittest.TestCase):
    """Vérifie la reproductibilité, les 5 méthodes et les exports CSV/JSON."""

    def _small_cfg(self, out_dir: str) -> dict:
        return {
            "rounds": 20,
            "base_value": 3420.50,
            "amplitude": 15.0,
            "period": 20.0,
            "trend": 0.1,
            "noise_std": 2.0,
            "n_oracles_list": [5],
            "pct_bad_list": [0.0, 0.2],
            "attacks": ["none", "spike"],
            "seeds": [42],
            "output_dir": out_dir,
        }

    def test_campaign_reproducibility_and_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            r1, s1, sum1 = run_campaign(self._small_cfg(d1), formats=("csv", "json"))
            r2, s2, sum2 = run_campaign(self._small_cfg(d2), formats=("csv", "json"))

            self.assertEqual(set(s1["method"].unique()), set(ALL_METHODS))
            self.assertTrue(r1["aggregated_value"].equals(r2["aggregated_value"]))
            self.assertEqual(sum1["malicious_breakdown"], sum2["malicious_breakdown"])

            # Vérifie les fichiers exportés et le schéma attendu par backend/api.py & Dashboard
            self.assertTrue((Path(d1) / "rounds_results.csv").is_file())
            self.assertTrue((Path(d1) / "summary_metrics.csv").is_file())
            summary_path = Path(d1) / "experiments_summary.json"
            self.assertTrue(summary_path.is_file())

            loaded = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(set(loaded["methods"].keys()), set(ALL_METHODS))
            for m in ALL_METHODS:
                self.assertIn("mae", loaded["methods"][m])
                self.assertIn("rmse", loaded["methods"][m])
                self.assertIn("latency_ms", loaded["methods"][m])
            self.assertEqual(set(loaded["detection"].keys()), {"precision", "recall", "f1", "fpr"})
            self.assertEqual([b["malicious_pct"] for b in loaded["malicious_breakdown"]], [0, 20])


if __name__ == "__main__":
    unittest.main()
