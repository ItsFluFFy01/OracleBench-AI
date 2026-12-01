"""Méthodes d'agrégation de référence : mean, median, trimmed mean et reputation weighted."""

from typing import Mapping, Sequence

import numpy as np

VALID_METHODS = ("mean", "median", "trimmed", "weighted")


def trimmed_mean(values: list[float], trim_ratio: float = 0.2) -> float:
    """Calcule la moyenne tronquée en supprimant les extrêmes aux deux bornes.

    Si le nombre de valeurs est trop faible pour effectuer une troncature,
    revient à la moyenne des valeurs disponibles.

    Args:
        values: Liste de valeurs numériques non vide.
        trim_ratio: Proportion à retirer à chaque extrémité dans ``[0.0, 0.5[``.

    Returns:
        Moyenne tronquée arrondie à 2 décimales.
    """
    if not values:
        raise ValueError("La liste 'values' ne doit pas être vide.")
    if not 0.0 <= trim_ratio < 0.5:
        raise ValueError("Le paramètre 'trim_ratio' doit être dans [0.0, 0.5[.")

    sorted_vals = np.sort(np.asarray(values, dtype=float))
    k = int(len(sorted_vals) * trim_ratio)

    if k == 0 or 2 * k >= len(sorted_vals):
        result = float(np.mean(sorted_vals))
    else:
        result = float(np.mean(sorted_vals[k:-k]))

    return round(result, 2)


def _resolve_weights(
    n_values: int,
    weights: Sequence[float] | Mapping[str, float] | None,
    oracle_ids: Sequence[str] | None = None,
    default_weight: float = 0.5,
) -> np.ndarray:
    """Résout les poids de réputation sous forme de vecteur NumPy."""
    if weights is None:
        return np.ones(n_values, dtype=float)

    if isinstance(weights, Mapping):
        if oracle_ids is None:
            raise ValueError(
                "'oracle_ids' est requis lorsque 'weights' est un dictionnaire de réputations."
            )
        if len(oracle_ids) != n_values:
            raise ValueError(
                f"Longueurs incompatibles : values ({n_values}) != oracle_ids ({len(oracle_ids)})."
            )
        w = np.asarray([float(weights.get(oid, default_weight)) for oid in oracle_ids], dtype=float)
    else:
        w = np.asarray(list(weights), dtype=float)
        if len(w) != n_values:
            raise ValueError(
                f"Longueurs incompatibles : values ({n_values}) != weights ({len(w)})."
            )

    if not np.all(np.isfinite(w)) or np.any(w < 0.0):
        raise ValueError("Les poids de réputation doivent être finis et >= 0.")
    return w


def reputation_weighted_mean(
    values: list[float],
    weights: Sequence[float] | Mapping[str, float] | None = None,
    oracle_ids: Sequence[str] | None = None,
    default_weight: float = 0.5,
) -> float:
    """Calcule la moyenne pondérée par les scores de réputation.

    Compatible avec le dictionnaire retourné par ``ReputationEngine.get()``
    (en fournissant ``oracle_ids``) ou une liste directe de poids.
    Si la somme des poids est nulle, se replie sur la moyenne arithmétique simple.

    Args:
        values: Liste des valeurs d'oracles d'un round.
        weights: Poids par oracle (séquence alignée sur ``values`` ou mapping ``{oracle_id: rep}``).
        oracle_ids: Identifiants des oracles alignés sur ``values`` (requis si ``weights`` est un mapping).
        default_weight: Réputation par défaut pour un oracle inconnu (défaut: 0.5).

    Returns:
        Moyenne pondérée arrondie à 2 décimales (USD).
    """
    if not values:
        raise ValueError("La liste 'values' ne doit pas être vide.")

    arr = np.asarray(values, dtype=float)
    w = _resolve_weights(len(arr), weights, oracle_ids=oracle_ids, default_weight=default_weight)
    total_weight = float(np.sum(w))
    if total_weight <= 0.0:
        result = float(np.mean(arr))
    else:
        result = float(np.average(arr, weights=w))
    return round(result, 2)


def aggregate_baseline(
    values: list[float],
    method: str,
    trim_ratio: float = 0.2,
    weights: Sequence[float] | Mapping[str, float] | None = None,
    oracle_ids: Sequence[str] | None = None,
) -> float:
    """Agrège une liste de valeurs selon la méthode de référence demandée.

    Args:
        values: Liste des valeurs d'oracles d'un round.
        method: Méthode d'agrégation (``mean``, ``median``, ``trimmed`` ou ``weighted``).
        trim_ratio: Proportion de troncature utilisée pour ``trimmed`` (défaut: 0.2).
        weights: Poids de réputation utilisés pour ``weighted``.
        oracle_ids: Identifiants d'oracles si ``weights`` est un mapping ``{oracle_id: rep}``.

    Returns:
        Valeur agrégée arrondie à 2 décimales (USD).
    """
    if not values:
        raise ValueError("La liste 'values' ne doit pas être vide.")
    if method not in VALID_METHODS:
        raise ValueError(
            f"Méthode inconnue '{method}'. Méthodes valides : {VALID_METHODS}."
        )

    arr = np.asarray(values, dtype=float)
    if method == "mean":
        return round(float(np.mean(arr)), 2)
    if method == "median":
        return round(float(np.median(arr)), 2)
    if method == "trimmed":
        return trimmed_mean(values, trim_ratio=trim_ratio)
    return reputation_weighted_mean(values, weights=weights, oracle_ids=oracle_ids)


def aggregate_all_baselines(
    values: list[float],
    trim_ratio: float = 0.2,
    weights: Sequence[float] | Mapping[str, float] | None = None,
    oracle_ids: Sequence[str] | None = None,
) -> dict[str, float]:
    """Calcule simultanément toutes les méthodes de référence (mean, median, trimmed, weighted).

    Args:
        values: Liste des valeurs d'oracles d'un round.
        trim_ratio: Proportion de troncature utilisée pour ``trimmed``.
        weights: Poids de réputation utilisés pour ``weighted``.
        oracle_ids: Identifiants d'oracles si ``weights`` est un mapping ``{oracle_id: rep}``.

    Returns:
        Dictionnaire ``{"mean": float, "median": float, "trimmed": float, "weighted": float}``.
    """
    return {
        method: aggregate_baseline(
            values,
            method,
            trim_ratio=trim_ratio,
            weights=weights,
            oracle_ids=oracle_ids,
        )
        for method in VALID_METHODS
    }
