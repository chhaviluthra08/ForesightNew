"""Split Conformal Prediction for horizon-aware time-series uncertainty intervals.

Implements distribution-free absolute conformity scores s_i = |y_i - yhat_i|
and the finite-sample order-statistic quantile k = ceil((n_cal + 1) * (1 - alpha)).

Limitation: Split conformal finite-sample coverage guarantees rely on exchangeability
of calibration and test residuals. Because financial time series exhibit temporal
dependence, seasonality, and regime shifts, nominal 90% coverage is an empirical
target calibrated on chronological out-of-sample errors rather than an unconditional
theoretical guarantee under non-stationarity.
"""

from dataclasses import dataclass, field
import math
from typing import Literal, Sequence

import numpy as np

CONFORMAL_TEMPORAL_LIMITATION = (
    "Split conformal prediction assumes exchangeability of calibration and test residuals. "
    "Because business cash-flow series exhibit temporal dependence, trend shifts, and seasonality, "
    "nominal 90% coverage is not strictly guaranteed under distribution shift."
)

HorizonBucketKey = Literal["30d", "60d", "90d"]


@dataclass
class ConformalQuantileResult:
    available: bool
    nominal_coverage: float
    alpha: float
    n_cal: int
    k_rank: int
    quantile: float | None
    fallback_reason: str | None = None


@dataclass
class HorizonConformalCalibration:
    bucket_key: str
    horizon_label: str
    available: bool
    nominal_coverage: float
    n_cal: int
    k_rank: int
    quantile: float | None
    interval_source: Literal["conformal", "heuristic"]
    fallback_reason: str | None = None


@dataclass
class ConformalEvaluationSummary:
    target: str
    nominal_coverage: float
    conformal_available: bool
    horizon_calibrations: dict[str, HorizonConformalCalibration] = field(default_factory=dict)
    empirical_coverage: float | None = None
    average_interval_width: float | None = None
    test_points_evaluated: int = 0
    fallback_reason: str | None = None


def compute_conformity_scores(
    actuals: Sequence[float] | np.ndarray,
    predictions: Sequence[float] | np.ndarray,
) -> np.ndarray:
    """Compute non-conformity scores s_i = |y_i - yhat_i|."""
    y_true = np.asarray(actuals, dtype=float)
    y_pred = np.asarray(predictions, dtype=float)
    if len(y_true) != len(y_pred):
        raise ValueError("Actuals and predictions must have identical length.")
    return np.abs(y_true - y_pred)


def finite_sample_conformal_quantile(
    scores: Sequence[float] | np.ndarray,
    *,
    alpha: float = 0.10,
) -> ConformalQuantileResult:
    """Compute the finite-sample split conformal quantile at level 1 - alpha.

    Uses k = ceil((n_cal + 1) * (1 - alpha)) over sorted 1-indexed conformity scores.
    When k > n_cal (e.g. n_cal < 9 for alpha = 0.10), returns available=False rather
    than silently clamping or substituting a parametric/Gaussian approximation.
    """
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must lie strictly between 0 and 1.")

    arr = np.asarray(scores, dtype=float)
    arr = arr[np.isfinite(arr)]
    n_cal = int(len(arr))
    nominal = round(1.0 - alpha, 4)

    if n_cal == 0:
        return ConformalQuantileResult(
            available=False,
            nominal_coverage=nominal,
            alpha=alpha,
            n_cal=0,
            k_rank=1,
            quantile=None,
            fallback_reason=(
                f"No out-of-sample calibration observations available for {nominal * 100:.0f}% conformal bounds."
            ),
        )

    k = math.ceil((n_cal + 1) * (1.0 - alpha))
    if k > n_cal or k < 1:
        return ConformalQuantileResult(
            available=False,
            nominal_coverage=nominal,
            alpha=alpha,
            n_cal=n_cal,
            k_rank=k,
            quantile=None,
            fallback_reason=(
                f"Finite-sample conformal rank k={k} exceeds calibration count n_cal={n_cal} "
                f"for {nominal * 100:.0f}% nominal coverage (requires at least {math.ceil((1.0 - alpha) / alpha)} calibration residuals)."
            ),
        )

    sorted_scores = np.sort(arr)
    q_val = float(sorted_scores[k - 1])
    return ConformalQuantileResult(
        available=True,
        nominal_coverage=nominal,
        alpha=alpha,
        n_cal=n_cal,
        k_rank=k,
        quantile=round(q_val, 4),
        fallback_reason=None,
    )


def build_conformal_bounds(
    point_predictions: Sequence[float] | np.ndarray,
    quantile: float,
    *,
    clip_non_negative: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct symmetric conformal bounds [yhat - q, yhat + q]."""
    preds = np.asarray(point_predictions, dtype=float)
    lower = preds - float(quantile)
    if clip_non_negative:
        lower = np.maximum(0.0, lower)
    upper = preds + float(quantile)
    return lower, upper


def evaluate_empirical_coverage_and_width(
    actuals: Sequence[float] | np.ndarray,
    lower: Sequence[float] | np.ndarray,
    upper: Sequence[float] | np.ndarray,
) -> tuple[float | None, float | None]:
    """Compute empirical coverage and mean interval width on an untouched test slice."""
    y_true = np.asarray(actuals, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    if len(y_true) == 0:
        return None, None
    covered = (y_true >= lo) & (y_true <= hi)
    coverage = round(float(np.mean(covered)), 4)
    avg_width = round(float(np.mean(hi - lo)), 2)
    return coverage, avg_width
