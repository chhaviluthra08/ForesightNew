"""Modular forecasting models with explicit statistical vs heuristic interval tracking."""

from dataclasses import dataclass
import math
from typing import Literal
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

ForecastGranularity = Literal["daily", "monthly"]
IntervalType = Literal["statistical", "heuristic"]


@dataclass
class ModelPrediction:
    model_name: str
    display_name: str
    point: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    interval_type: IntervalType
    shap_features: list[dict[str, object]] | None = None


def _clip_non_negative(arr: np.ndarray) -> np.ndarray:
    return np.maximum(0.0, np.asarray(arr, dtype=float))


def _heuristic_band(
    point: np.ndarray, residuals: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    if len(residuals) >= 3:
        sigma = float(np.std(residuals, ddof=1))
    else:
        sigma = float(np.mean(np.abs(point)) * 0.15) if len(point) else 0.0
    sigma = max(sigma, float(np.mean(np.abs(point)) * 0.05) if len(point) else 0.0)
    steps = np.sqrt(np.arange(1, len(point) + 1, dtype=float))
    margin = 1.645 * sigma * steps  # ~90% heuristic fan
    return _clip_non_negative(point - margin), _clip_non_negative(point + margin)


def forecast_moving_average(
    series: pd.Series, horizon: int, granularity: ForecastGranularity
) -> ModelPrediction:
    values = series.to_numpy(dtype=float)
    window = min(14, len(values)) if granularity == "daily" else min(3, len(values))
    window = max(1, window)
    level = float(np.mean(values[-window:]))
    point = np.full(horizon, max(0.0, level), dtype=float)

    # In-sample one-step trailing errors for dispersion estimate
    if len(values) > window:
        preds = np.array(
            [np.mean(values[max(0, i - window) : i]) for i in range(window, len(values))]
        )
        residuals = values[window:] - preds
    else:
        residuals = values - level

    lower, upper = _heuristic_band(point, residuals)
    return ModelPrediction(
        model_name="moving_average",
        display_name="Moving Average Baseline",
        point=point,
        lower=lower,
        upper=upper,
        interval_type="heuristic",
    )


def forecast_holt_winters(
    series: pd.Series, horizon: int, granularity: ForecastGranularity
) -> ModelPrediction:
    values = series.to_numpy(dtype=float)
    n = len(values)
    seasonal_period = 7 if granularity == "daily" else 12
    use_seasonal = n >= seasonal_period * 2

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            if use_seasonal:
                model = ExponentialSmoothing(
                    values,
                    trend="add",
                    damped_trend=True,
                    seasonal="add",
                    seasonal_periods=seasonal_period,
                    initialization_method="estimated",
                ).fit(optimized=True)
            elif n >= 6:
                model = ExponentialSmoothing(
                    values,
                    trend="add",
                    damped_trend=True,
                    seasonal=None,
                    initialization_method="estimated",
                ).fit(optimized=True)
            else:
                model = ExponentialSmoothing(
                    values,
                    trend=None,
                    seasonal=None,
                    initialization_method="estimated",
                ).fit(optimized=True)

            point = _clip_non_negative(model.forecast(horizon))
            residuals = values - model.fittedvalues
        except Exception:
            return forecast_moving_average(series, horizon, granularity)

    if n >= 8 and len(residuals) >= 6:
        sigma = float(np.std(residuals, ddof=1))
        steps = np.sqrt(np.arange(1, horizon + 1, dtype=float))
        margin = 1.645 * sigma * steps
        lower = _clip_non_negative(point - margin)
        upper = _clip_non_negative(point + margin)
        interval_type: IntervalType = "statistical"
    else:
        lower, upper = _heuristic_band(point, residuals)
        interval_type = "heuristic"

    return ModelPrediction(
        model_name="holt_winters",
        display_name="Holt-Winters Exponential Smoothing",
        point=point,
        lower=lower,
        upper=upper,
        interval_type=interval_type,
    )


def forecast_sarimax(
    series: pd.Series, horizon: int, granularity: ForecastGranularity
) -> ModelPrediction:
    values = series.to_numpy(dtype=float)
    n = len(values)
    seasonal_period = 7 if granularity == "daily" else 12

    candidates: list[tuple[tuple[int, int, int], tuple[int, int, int, int]]] = [
        ((1, 1, 0), (0, 0, 0, 0)),
        ((0, 1, 1), (0, 0, 0, 0)),
        ((1, 0, 1), (0, 0, 0, 0)),
        ((1, 1, 1), (0, 0, 0, 0)),
    ]
    if n >= seasonal_period * 2:
        candidates.insert(0, ((1, 0, 0), (1, 0, 0, seasonal_period)))
        candidates.insert(1, ((0, 1, 1), (0, 1, 0, seasonal_period)))

    best_res = None
    best_aic = math.inf

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for order, seasonal_order in candidates:
            try:
                fit = SARIMAX(
                    values,
                    order=order,
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(method="bfgs", disp=False, maxiter=80)
                if np.isfinite(fit.aic) and fit.aic < best_aic:
                    best_aic = float(fit.aic)
                    best_res = fit
            except Exception:
                continue

    if best_res is None:
        return forecast_holt_winters(series, horizon, granularity)

    forecast_obj = best_res.get_forecast(steps=horizon)
    point = _clip_non_negative(np.asarray(forecast_obj.predicted_mean, dtype=float))
    conf = np.asarray(forecast_obj.conf_int(alpha=0.10), dtype=float)
    lower = _clip_non_negative(conf[:, 0])
    upper = _clip_non_negative(conf[:, 1])

    return ModelPrediction(
        model_name="sarimax",
        display_name="ARIMA / SARIMAX",
        point=point,
        lower=lower,
        upper=upper,
        interval_type="statistical",
    )


def _build_lag_features(
    history: np.ndarray,
    dates: pd.DatetimeIndex,
    idx: int,
    granularity: ForecastGranularity,
) -> dict[str, float]:
    dt = dates[idx]
    if granularity == "monthly":
        lag_1 = float(history[idx - 1])
        lag_2 = float(history[idx - 2])
        lag_3 = float(history[idx - 3])
        roll_3_mean = float(np.mean(history[idx - 3 : idx]))
        roll_6_mean = float(np.mean(history[max(0, idx - 6) : idx]))
        roll_3_std = float(np.std(history[idx - 3 : idx], ddof=0))
        return {
            "lag_1": lag_1,
            "lag_2": lag_2,
            "lag_3": lag_3,
            "roll_3_mean": roll_3_mean,
            "roll_6_mean": roll_6_mean,
            "roll_3_std": roll_3_std,
            "month_sin": math.sin(2 * math.pi * dt.month / 12.0),
            "month_cos": math.cos(2 * math.pi * dt.month / 12.0),
            "trend_idx": float(idx),
        }

    lag_1 = float(history[idx - 1])
    lag_7 = float(history[idx - 7])
    lag_14 = float(history[idx - 14])
    roll_7_mean = float(np.mean(history[idx - 7 : idx]))
    roll_14_mean = float(np.mean(history[idx - 14 : idx]))
    roll_7_std = float(np.std(history[idx - 7 : idx], ddof=0))
    return {
        "lag_1": lag_1,
        "lag_7": lag_7,
        "lag_14": lag_14,
        "roll_7_mean": roll_7_mean,
        "roll_14_mean": roll_14_mean,
        "roll_7_std": roll_7_std,
        "day_of_week": float(dt.dayofweek),
        "is_weekend": 1.0 if dt.dayofweek >= 5 else 0.0,
        "day_of_month": float(dt.day),
    }


def forecast_xgboost(
    series: pd.Series,
    horizon: int,
    granularity: ForecastGranularity,
    *,
    compute_shap: bool = True,
) -> ModelPrediction:
    import shap
    from xgboost import XGBRegressor

    values = series.to_numpy(dtype=float)
    dates = pd.DatetimeIndex(series.index)
    start_idx = 14 if granularity == "daily" else 3

    if len(values) <= start_idx + 5:
        return forecast_holt_winters(series, horizon, granularity)

    rows = [
        _build_lag_features(values, dates, i, granularity)
        for i in range(start_idx, len(values))
    ]
    X_train = pd.DataFrame(rows)
    y_train = values[start_idx:]

    model = XGBRegressor(
        n_estimators=120,
        max_depth=3,
        learning_rate=0.06,
        subsample=0.85,
        colsample_bytree=0.9,
        random_state=42,
        n_jobs=1,
    )
    model.fit(X_train, y_train)
    residuals = y_train - model.predict(X_train)

    # Recursive multi-step forecast (no future leakage)
    buffer = values.copy().tolist()
    future_dates = list(dates)
    step_freq = pd.DateOffset(days=1) if granularity == "daily" else pd.DateOffset(months=1)
    point_preds: list[float] = []
    future_feature_rows: list[dict[str, float]] = []

    for _ in range(horizon):
        next_dt = future_dates[-1] + step_freq
        future_dates.append(next_dt)
        next_idx = len(buffer)
        buffer.append(0.0)  # placeholder overwritten immediately after feature build
        feats = _build_lag_features(
            np.asarray(buffer[:-1], dtype=float),
            pd.DatetimeIndex(future_dates),
            next_idx,
            granularity,
        )
        future_feature_rows.append(feats)
        pred = float(model.predict(pd.DataFrame([feats]))[0])
        pred = max(0.0, pred)
        buffer[-1] = pred
        point_preds.append(pred)

    point = np.asarray(point_preds, dtype=float)
    lower, upper = _heuristic_band(point, residuals)

    shap_features: list[dict[str, object]] | None = None
    if compute_shap and future_feature_rows:
        try:
            explainer = shap.TreeExplainer(model)
            first_step_df = pd.DataFrame([future_feature_rows[0]])
            shap_vals = explainer.shap_values(first_step_df)
            arr = np.asarray(shap_vals, dtype=float).reshape(-1)
            ranked = sorted(
                zip(first_step_df.columns, first_step_df.iloc[0].tolist(), arr),
                key=lambda item: abs(item[2]),
                reverse=True,
            )[:5]
            shap_features = [
                {
                    "feature": str(feat),
                    "feature_value": round(float(val), 4),
                    "shap_value": round(float(sv), 2),
                    "direction": "increases" if sv >= 0 else "decreases",
                }
                for feat, val, sv in ranked
            ]
        except Exception:
            shap_features = None

    return ModelPrediction(
        model_name="xgboost",
        display_name="XGBoost Regressor",
        point=point,
        lower=lower,
        upper=upper,
        interval_type="heuristic",
        shap_features=shap_features,
    )
