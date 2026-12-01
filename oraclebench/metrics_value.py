"""Métriques d'évaluation de la valeur agrégée : MAE, RMSE et erreur relative."""

from typing import Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error


def _validate_series(
    y_true: Sequence[float],
    y_pred: Sequence[float],
) -> tuple[np.ndarray, np.ndarray]:
    """Valide et convertit les séries ``y_true`` et ``y_pred`` en tableaux NumPy."""
    if not y_true or not y_pred:
        raise ValueError("Les séries 'y_true' et 'y_pred' ne doivent pas être vides.")
    if len(y_true) != len(y_pred):
        raise ValueError(
            f"Longueurs incompatibles : y_true ({len(y_true)}) != y_pred ({len(y_pred)})."
        )
    true_arr = np.asarray(y_true, dtype=float)
    pred_arr = np.asarray(y_pred, dtype=float)
    if not np.all(np.isfinite(true_arr)) or not np.all(np.isfinite(pred_arr)):
        raise ValueError(
            "Les séries 'y_true' et 'y_pred' ne doivent contenir ni NaN ni valeurs infinies."
        )
    return true_arr, pred_arr


def compute_mae(y_true: Sequence[float], y_pred: Sequence[float], decimals: int = 2) -> float:
    """Calcule la Mean Absolute Error (MAE) en USD."""
    true_arr, pred_arr = _validate_series(y_true, y_pred)
    return round(float(mean_absolute_error(true_arr, pred_arr)), decimals)


def compute_rmse(y_true: Sequence[float], y_pred: Sequence[float], decimals: int = 2) -> float:
    """Calcule la Root Mean Squared Error (RMSE) en USD."""
    true_arr, pred_arr = _validate_series(y_true, y_pred)
    return round(float(np.sqrt(mean_squared_error(true_arr, pred_arr))), decimals)


def compute_relative_error(
    y_true: Sequence[float],
    y_pred: Sequence[float],
    decimals: int = 2,
) -> float:
    """Calcule l'erreur relative moyenne en pourcentage (%)."""
    true_arr, pred_arr = _validate_series(y_true, y_pred)
    if np.any(true_arr == 0.0):
        raise ValueError(
            "Impossible de calculer l'erreur relative : 'y_true' contient une valeur nulle."
        )
    rel_pct = 100.0 * np.mean(np.abs(true_arr - pred_arr) / np.abs(true_arr))
    return round(float(rel_pct), decimals)


def compute_value_metrics(
    y_true: Sequence[float],
    y_pred: Sequence[float],
    decimals: int = 2,
) -> dict[str, float]:
    """Calcule simultanément MAE, RMSE et erreur relative (%).

    Returns:
        Dictionnaire ``{"mae": float, "rmse": float, "relative_error_pct": float}``.
    """
    return {
        "mae": compute_mae(y_true, y_pred, decimals=decimals),
        "rmse": compute_rmse(y_true, y_pred, decimals=decimals),
        "relative_error_pct": compute_relative_error(y_true, y_pred, decimals=decimals),
    }


def compute_round_error(truth: float, predicted: float, decimals: int = 2) -> float:
    """Calcule l'erreur absolue ponctuelle d'un round en USD."""
    return round(abs(float(truth) - float(predicted)), decimals)


def compare_methods_metrics(
    y_true: Sequence[float],
    preds_by_method: Mapping[str, Sequence[float]],
    decimals: int = 2,
) -> dict[str, dict[str, float]]:
    """Calcule MAE, RMSE et erreur relative pour chaque méthode d'agrégation.

    Args:
        y_true: Série des vérités terrain.
        preds_by_method: Dictionnaire ``{method_name: [predictions...]}``.
        decimals: Nombre de décimales d'arrondi.

    Returns:
        Dictionnaire ``{method_name: {"mae": ..., "rmse": ..., "relative_error_pct": ...}}``.
    """
    if not preds_by_method:
        raise ValueError("Le dictionnaire 'preds_by_method' ne doit pas être vide.")
    return {
        method: compute_value_metrics(y_true, preds, decimals=decimals)
        for method, preds in preds_by_method.items()
    }


def compare_methods_dataframe(
    y_true: Sequence[float],
    preds_by_method: Mapping[str, Sequence[float]],
    decimals: int = 2,
) -> pd.DataFrame:
    """Retourne un DataFrame comparatif trié par MAE croissante."""
    comparison = compare_methods_metrics(y_true, preds_by_method, decimals=decimals)
    rows = [{"method": method, **metrics} for method, metrics in comparison.items()]
    return pd.DataFrame(rows).sort_values("mae", ascending=True).reset_index(drop=True)
