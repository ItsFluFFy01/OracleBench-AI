"""Orchestrateur de la campagne expérimentale OracleBench-AI (Partie A + intégration B)."""

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

# Permet l'exécution directe : python experiments/run_experiments.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml

from oraclebench.aggregation import aggregate_baseline
from oraclebench.collector import observations_to_dataframe, simulate_round
from oraclebench.generator import generate_ground_truth
from oraclebench.metrics_detection import detection_metrics, timer
from oraclebench.metrics_value import compare_methods_metrics, compute_round_error
from oraclebench.pipeline import RoundProcessor

ALL_METHODS = ("mean", "median", "trimmed", "weighted", "ai")
PROFILE_KEYS = ("NORMAL", "NOISY", "BIASED", "SPIKE", "STALE", "COLLUSION")


def load_config(config_path: str) -> dict:
    """Charge un fichier de configuration YAML."""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _effective_profile(obs: dict) -> str:
    """Retourne le profil effectif en majuscules conforme au schéma."""
    attack = str(obs.get("attack", "none")).lower()
    if attack != "none":
        return attack.upper()
    return str(obs.get("profile", "normal")).upper()


def _is_bad_oracle(obs: dict) -> int:
    """Indique si l'observation provient d'un oracle défaillant ou attaqué (pour l'évaluation)."""
    attack = str(obs.get("attack", "none")).lower()
    profile = str(obs.get("profile", "normal")).lower()
    return 1 if (attack != "none" or profile in ("noisy", "biased")) else 0


def run_single_experiment(
    base_cfg: dict,
    n_oracles: int,
    pct_bad: float,
    attack: str,
    seed: int,
) -> dict:
    """Exécute une expérience complète pour une combinaison de paramètres."""
    exp_cfg = dict(base_cfg)
    exp_cfg["n_oracles"] = int(n_oracles)
    exp_cfg["pct_bad"] = float(pct_bad)
    exp_cfg["attack"] = str(attack)
    exp_cfg["seed"] = int(seed)

    trim_ratio = float(exp_cfg.get("trim_ratio", 0.2))
    warmup = int(exp_cfg.get("warmup_rounds", 15))
    truths = generate_ground_truth(exp_cfg, seed)

    state: dict = {}
    processor = RoundProcessor(exp_cfg.get("pipeline"))

    round_rows: list[dict] = []
    preds_by_method: dict[str, list[float]] = {m: [] for m in ALL_METHODS}
    latencies_ms: dict[str, list[float]] = {m: [] for m in ALL_METHODS}
    det_y_true: list[int] = []
    det_y_pred: list[int] = []
    profile_counts: dict[str, int] = {k: 0 for k in PROFILE_KEYS}

    for round_id, truth in enumerate(truths, start=1):
        obs = simulate_round(exp_cfg, round_id, truth, state)
        obs_df = observations_to_dataframe(obs)
        values = obs_df["value"].tolist()
        oracle_ids = obs_df["oracle_id"].tolist()
        rep_before = processor.reputation.get()

        method_values: dict[str, float] = {}
        for m in ("mean", "median", "trimmed", "weighted"):
            with timer(latencies_ms[m]):
                method_values[m] = aggregate_baseline(
                    values,
                    m,
                    trim_ratio=trim_ratio,
                    weights=rep_before,
                    oracle_ids=oracle_ids,
                )

        with timer(latencies_ms["ai"]):
            prepared = processor.prepare(round_id, obs)
            processor.commit(prepared)

        ai_raw = prepared.result.get("final_value")
        ai_val = (
            round(float(ai_raw), 2)
            if ai_raw is not None and np.isfinite(ai_raw)
            else method_values["median"]
        )
        method_values["ai"] = ai_val

        for o in obs:
            eff = _effective_profile(o)
            profile_counts[eff] = profile_counts.get(eff, 0) + 1
            if len(truths) <= warmup or round_id > warmup:
                det_y_true.append(_is_bad_oracle(o))
                det_y_pred.append(1 if prepared.flags.get(o["oracle_id"], False) else 0)

        for method in ALL_METHODS:
            agg_val = method_values[method]
            preds_by_method[method].append(agg_val)
            round_rows.append(
                {
                    "seed": seed,
                    "n_oracles": n_oracles,
                    "pct_bad": pct_bad,
                    "attack": attack,
                    "method": method,
                    "round_id": round_id,
                    "ground_truth": truth,
                    "aggregated_value": agg_val,
                    "confidence": round(float(prepared.result["confidence"]), 4) if method == "ai" else None,
                    "error": compute_round_error(truth, agg_val),
                }
            )

    metrics_by_method = compare_methods_metrics(truths, preds_by_method)
    summary_rows: list[dict] = []
    for method in ALL_METHODS:
        m_metrics = metrics_by_method[method]
        mean_lat = float(np.mean(latencies_ms[method])) if latencies_ms[method] else 0.0
        summary_rows.append(
            {
                "seed": seed,
                "n_oracles": n_oracles,
                "pct_bad": pct_bad,
                "attack": attack,
                "method": method,
                "mae": m_metrics["mae"],
                "rmse": m_metrics["rmse"],
                "relative_error_pct": m_metrics["relative_error_pct"],
                "latency_ms": round(mean_lat, 4),
            }
        )

    return {
        "round_rows": round_rows,
        "summary_rows": summary_rows,
        "det_y_true": det_y_true,
        "det_y_pred": det_y_pred,
        "profile_counts": profile_counts,
        "latencies_ms": latencies_ms,
    }


def build_experiments_summary(
    summary_df: pd.DataFrame,
    det_y_true: Sequence[int],
    det_y_pred: Sequence[int],
    profile_counts: dict[str, int],
) -> dict:
    """Construit le JSON de synthèse compatible avec backend/api.py et ExperimentsView.jsx."""
    methods_summary: dict[str, dict[str, float]] = {}
    for method in ALL_METHODS:
        sub = summary_df[summary_df["method"] == method]
        if sub.empty:
            continue
        methods_summary[method] = {
            "mae": round(float(sub["mae"].mean()), 4),
            "rmse": round(float(sub["rmse"].mean()), 4),
            "latency_ms": round(float(sub["latency_ms"].mean()), 4),
        }

    if det_y_true:
        det = detection_metrics(det_y_true, det_y_pred)
        detection_summary = {
            "precision": 0.0 if np.isnan(det["precision"]) else round(float(det["precision"]), 4),
            "recall": 0.0 if np.isnan(det["recall"]) else round(float(det["recall"]), 4),
            "f1": 0.0 if np.isnan(det["f1"]) else round(float(det["f1"]), 4),
            "fpr": 0.0 if np.isnan(det["fpr"]) else round(float(det["fpr"]), 4),
        }
    else:
        detection_summary = {"precision": 0.0, "recall": 0.0, "f1": 0.0, "fpr": 0.0}

    malicious_breakdown: list[dict] = []
    if not summary_df.empty:
        grouped = summary_df.groupby(["pct_bad", "method"], as_index=False)["mae"].mean()
        for pct_bad, g_pct in grouped.groupby("pct_bad"):
            row = {"malicious_pct": int(round(float(pct_bad) * 100))}
            by_m = dict(zip(g_pct["method"], g_pct["mae"]))
            for method in ALL_METHODS:
                row[f"{method}_mae"] = round(float(by_m.get(method, 0.0)), 4)
            malicious_breakdown.append(row)
        malicious_breakdown.sort(key=lambda x: x["malicious_pct"])

    return {
        "methods": methods_summary,
        "detection": detection_summary,
        "malicious_breakdown": malicious_breakdown,
        "profile_distribution": {k: int(profile_counts.get(k, 0)) for k in PROFILE_KEYS},
    }


def export_results(
    rounds_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    experiments_summary: dict,
    output_dir: Path,
    formats: Sequence[str] = ("csv", "json", "parquet"),
) -> list[str]:
    """Exporte les résultats aux formats demandés (CSV, JSON, Parquet)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    exported: list[str] = []
    fmt_set = {f.strip().lower() for f in formats if f.strip()}

    if "csv" in fmt_set:
        p_rounds = output_dir / "rounds_results.csv"
        p_summary = output_dir / "summary_metrics.csv"
        rounds_df.to_csv(p_rounds, index=False)
        summary_df.to_csv(p_summary, index=False)
        exported.extend([str(p_rounds), str(p_summary)])

    if "json" in fmt_set:
        p_json = output_dir / "experiments_summary.json"
        with open(p_json, "w", encoding="utf-8") as f:
            json.dump(experiments_summary, f, indent=2)
        exported.append(str(p_json))

    if "parquet" in fmt_set:
        p_rounds_pq = output_dir / "rounds_results.parquet"
        p_summary_pq = output_dir / "summary_metrics.parquet"
        try:
            rounds_df.to_parquet(p_rounds_pq, index=False)
            summary_df.to_parquet(p_summary_pq, index=False)
            exported.extend([str(p_rounds_pq), str(p_summary_pq)])
        except ImportError as exc:
            print(f"[AVERTISSEMENT] Export Parquet ignoré (pyarrow/fastparquet requis) : {exc}")

    return exported


def run_campaign(
    cfg: dict,
    formats: Sequence[str] = ("csv", "json", "parquet"),
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Lance la campagne expérimentale sur toute la grille et exporte les résultats."""
    output_dir = Path(cfg.get("output_dir", "experiments/results"))
    output_dir.mkdir(parents=True, exist_ok=True)

    n_oracles_list = cfg.get("n_oracles_list", [5, 10, 20])
    pct_bad_list = cfg.get("pct_bad_list", [0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
    attacks = cfg.get("attacks", ["none", "spike", "stale", "collusion"])
    seeds = cfg.get("seeds", [42, 43, 44])

    all_rounds: list[dict] = []
    all_summaries: list[dict] = []
    all_det_true: list[int] = []
    all_det_pred: list[int] = []
    total_profiles: dict[str, int] = {k: 0 for k in PROFILE_KEYS}

    for n_oracles in n_oracles_list:
        for pct_bad in pct_bad_list:
            for attack in attacks:
                for seed in seeds:
                    res = run_single_experiment(cfg, n_oracles, pct_bad, attack, seed)
                    all_rounds.extend(res["round_rows"])
                    all_summaries.extend(res["summary_rows"])
                    all_det_true.extend(res["det_y_true"])
                    all_det_pred.extend(res["det_y_pred"])
                    for k, cnt in res["profile_counts"].items():
                        total_profiles[k] = total_profiles.get(k, 0) + cnt

    rounds_df = pd.DataFrame(all_rounds)
    summary_df = pd.DataFrame(all_summaries)
    experiments_summary = build_experiments_summary(
        summary_df, all_det_true, all_det_pred, total_profiles
    )
    export_results(rounds_df, summary_df, experiments_summary, output_dir, formats=formats)

    return rounds_df, summary_df, experiments_summary


def generate_plots(summary_df: pd.DataFrame, output_dir: str) -> list[str]:
    """Génère les graphiques comparatifs Matplotlib dans ``output_dir``."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    generated_files: list[str] = []

    # 1. MAE en fonction du pourcentage d'oracles attaqués (par attaque)
    attack_types = [a for a in summary_df["attack"].unique() if a != "none"]
    if attack_types:
        fig, axes = plt.subplots(
            1, len(attack_types), figsize=(5 * len(attack_types), 4), sharey=True
        )
        if len(attack_types) == 1:
            axes = [axes]

        for ax, attack in zip(axes, attack_types):
            sub = summary_df[summary_df["attack"] == attack]
            grouped = sub.groupby(["pct_bad", "method"], as_index=False)["mae"].mean()
            for method, m_df in grouped.groupby("method"):
                ax.plot(m_df["pct_bad"] * 100, m_df["mae"], marker="o", label=method)
            ax.set_title(f"Attaque : {attack}")
            ax.set_xlabel("% d'oracles attaqués")
            ax.set_ylabel("MAE (USD)")
            ax.grid(True, linestyle="--", alpha=0.5)
            ax.legend()

        fig.suptitle("Impact du pourcentage d'oracles attaqués sur la MAE (ETH/USD)")
        fig.tight_layout()
        p1 = out_path / "mae_vs_pct_bad.png"
        fig.savefig(p1, dpi=150)
        plt.close(fig)
        generated_files.append(str(p1))

    # 2. RMSE moyenne par attaque et par méthode
    fig, ax = plt.subplots(figsize=(8, 5))
    pivot_attack = summary_df.groupby(["attack", "method"], as_index=False)["rmse"].mean()
    pivot_table = pivot_attack.pivot(index="attack", columns="method", values="rmse")
    pivot_table.plot(kind="bar", ax=ax)
    ax.set_title("RMSE moyenne par type d'attaque et méthode")
    ax.set_xlabel("Type d'attaque")
    ax.set_ylabel("RMSE (USD)")
    ax.grid(True, axis="y", linestyle="--", alpha=0.5)
    fig.tight_layout()
    p2 = out_path / "rmse_by_attack.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    generated_files.append(str(p2))

    # 3. Impact du nombre d'oracles N sur la RMSE
    fig, ax = plt.subplots(figsize=(7, 5))
    grouped_n = summary_df.groupby(["n_oracles", "method"], as_index=False)["rmse"].mean()
    for method, m_df in grouped_n.groupby("method"):
        ax.plot(m_df["n_oracles"], m_df["rmse"], marker="s", label=method)
    ax.set_title("Impact du nombre d'oracles (N) sur la RMSE")
    ax.set_xlabel("Nombre d'oracles (N)")
    ax.set_ylabel("RMSE moyenne (USD)")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend()
    fig.tight_layout()
    p3 = out_path / "rmse_by_n_oracles.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    generated_files.append(str(p3))

    return generated_files


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exécute la campagne expérimentale OracleBench-AI."
    )
    parser.add_argument(
        "--config",
        default="experiments/configs/example.yaml",
        help="Chemin vers le fichier de configuration YAML.",
    )
    parser.add_argument(
        "--formats",
        default="csv,json,parquet",
        help="Formats d'export séparés par des virgules (csv,json,parquet).",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="Désactive la génération des graphiques Matplotlib.",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    output_dir = cfg.get("output_dir", "experiments/results")
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]

    rounds_df, summary_df, exp_summary = run_campaign(cfg, formats=formats)
    plots = [] if args.no_plots else generate_plots(summary_df, output_dir)

    print(f"Campagne terminée : {len(rounds_df)} lignes de rounds, {len(summary_df)} résumés.")
    print(f"Résultats exportés dans : {output_dir}")
    print(f"F1 détection IA : {exp_summary['detection']['f1']:.3f}")
    if plots:
        print(f"Graphiques générés : {plots}")


if __name__ == "__main__":
    main()
