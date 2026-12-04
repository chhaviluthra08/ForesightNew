"""Reproducible expanding-window ML benchmark suite across synthetic SME scenarios.

Run with:
    python -m app.ml_lab.run_experiments
"""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.ml_lab.synthetic_generator import ALL_SCENARIOS, generate_synthetic_business
from app.services.forecasting.backtester import (
    TargetEvaluationResult,
    evaluate_and_calibrate_target,
)
from app.services.forecasting.eligibility import assess_series_eligibility

DEFAULT_SEED = 42
DEFAULT_MONTHS = 30
REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def _serialize_conformal(eval_res: TargetEvaluationResult) -> dict[str, Any]:
    return {
        "conformal_available": eval_res.conformal_available,
        "empirical_coverage": eval_res.empirical_coverage,
        "average_interval_width": eval_res.average_interval_width,
        "test_points_evaluated": eval_res.test_points_evaluated,
        "fallback_reason": eval_res.conformal_fallback_reason,
        "split_plan": asdict(eval_res.split_plan),
        "horizons": {
            k: {
                "n_cal": v.n_cal,
                "k_rank": v.k_rank,
                "available": v.available,
                "quantile": v.quantile,
                "interval_source": v.interval_source,
                "fallback_reason": v.fallback_reason,
            }
            for k, v in eval_res.horizon_calibrations.items()
        },
    }


def run_benchmark_suite(
    *, seed: int = DEFAULT_SEED, months: int = DEFAULT_MONTHS
) -> dict[str, Any]:
    """Evaluate all candidate forecasting models chronologically per scenario."""
    scenario_results: list[dict[str, Any]] = []

    for idx, scenario in enumerate(ALL_SCENARIOS):
        dataset = generate_synthetic_business(
            scenario=scenario,
            months=months,
            seed=seed + idx,
        )
        monthly = dataset.monthly_df
        idx_dates = pd.DatetimeIndex(monthly["period_month"])
        rev_series = pd.Series(monthly["revenue"].to_numpy(dtype=float), index=idx_dates)
        exp_series = pd.Series(monthly["expenses"].to_numpy(dtype=float), index=idx_dates)

        eligibility = assess_series_eligibility(len(rev_series), "monthly")
        rev_eval = evaluate_and_calibrate_target(rev_series, eligibility)
        exp_eval = evaluate_and_calibrate_target(exp_series, eligibility)

        # Also evaluate daily granularity on the trailing 360 days so 4-way
        # Train / Validation / Calibration / Untouched Test split calibrates 30d/60d/90d.
        daily_tail = dataset.daily_df.tail(360)
        d_idx = pd.DatetimeIndex(daily_tail["date"])
        d_rev = pd.Series(daily_tail["revenue"].to_numpy(dtype=float), index=d_idx)
        d_elig = assess_series_eligibility(len(d_rev), "daily")
        d_rev_eval = evaluate_and_calibrate_target(d_rev, d_elig)

        scenario_results.append(
            {
                "scenario": scenario,
                "is_synthetic": True,
                "seed": seed + idx,
                "monthly_observations": len(rev_series),
                "daily_observations": len(d_rev),
                "monthly_revenue_selected": rev_eval.selected_model,
                "monthly_expenses_selected": exp_eval.selected_model,
                "daily_revenue_selected": d_rev_eval.selected_model,
                "monthly_revenue_metrics": [m.model_dump() for m in rev_eval.validation_metrics],
                "monthly_expenses_metrics": [m.model_dump() for m in exp_eval.validation_metrics],
                "daily_revenue_metrics": [m.model_dump() for m in d_rev_eval.validation_metrics],
                "monthly_revenue_test_metrics": (
                    rev_eval.test_metrics.model_dump() if rev_eval.test_metrics else None
                ),
                "monthly_expenses_test_metrics": (
                    exp_eval.test_metrics.model_dump() if exp_eval.test_metrics else None
                ),
                "daily_revenue_test_metrics": (
                    d_rev_eval.test_metrics.model_dump() if d_rev_eval.test_metrics else None
                ),
                "monthly_revenue_conformal": _serialize_conformal(rev_eval),
                "monthly_expenses_conformal": _serialize_conformal(exp_eval),
                "daily_revenue_conformal": _serialize_conformal(d_rev_eval),
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "seed": seed,
            "months": months,
            "nominal_coverage": 0.90,
            "backtest_strategy": "chronological_4way_train_val_cal_test",
            "selection_criterion": "validation_wape_then_rmse",
            "conformal_method": "split_conformal_horizon_aware",
            "synthetic_disclaimer": (
                "Evaluated on seeded synthetic SME scenarios to verify leakage-free validation, "
                "out-of-sample conformal calibration, and untouched test evaluation. "
                "Synthetic performance does not establish real-world generalization."
            ),
        },
        "scenarios": scenario_results,
    }


def write_benchmark_reports(results: dict[str, Any], out_dir: Path = REPORTS_DIR) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "benchmark_results.json"
    md_path = out_dir / "benchmark_report.md"

    json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    lines = [
        "# Foresight ML Forecasting Benchmark Report",
        "",
        f"- Generated at: `{results['generated_at']}`",
        f"- Base seed: `{results['config']['seed']}` | Months per scenario: `{results['config']['months']}`",
        f"- Backtest strategy: `{results['config']['backtest_strategy']}`",
        f"- Conformal method: `{results['config']['conformal_method']}` (nominal 90%)",
        f"- Disclaimer: {results['config']['synthetic_disclaimer']}",
        "",
        "## Monthly Revenue Validation Model Selection",
        "",
        "| Scenario | Selected Model | MA Val WAPE | HW Val WAPE | SARIMAX Val WAPE | XGBoost Val WAPE | Untouched Test WAPE | Conformal Coverage (Width) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for item in results["scenarios"]:
        by_name = {m["model_name"]: m for m in item["monthly_revenue_metrics"]}
        def fmt_wape(name: str) -> str:
            row = by_name.get(name, {})
            val = row.get("wape")
            return f"{val * 100:.2f}%" if val is not None else "n/a"

        test_m = item.get("monthly_revenue_test_metrics") or {}
        test_wape = (
            f"{test_m['wape'] * 100:.2f}%" if test_m.get("wape") is not None else "n/a"
        )
        conf = item.get("monthly_revenue_conformal") or {}
        if conf.get("conformal_available") and conf.get("empirical_coverage") is not None:
            cov_str = (
                f"{conf['empirical_coverage'] * 100:.1f}% "
                f"(width {conf.get('average_interval_width', 0):,.0f})"
            )
        else:
            h30 = (conf.get("horizons") or {}).get("30d") or {}
            cov_str = f"heuristic (n_cal={h30.get('n_cal', 0)})"

        lines.append(
            f"| `{item['scenario']}` | `{item['monthly_revenue_selected']}` | "
            f"{fmt_wape('moving_average')} | {fmt_wape('holt_winters')} | "
            f"{fmt_wape('sarimax')} | {fmt_wape('xgboost')} | {test_wape} | {cov_str} |"
        )

    lines.extend(
        [
            "",
            "## Daily Revenue Conformal Calibration & Untouched Test Evaluation (360 days)",
            "",
            "| Scenario | Selected Model | Untouched Test WAPE | Conformal Available | 30d/60d/90d n_cal | Empirical Coverage | Avg Interval Width |",
            "| :--- | :--- | ---: | :--- | :--- | ---: | ---: |",
        ]
    )
    for item in results["scenarios"]:
        d_test = item.get("daily_revenue_test_metrics") or {}
        d_wape = (
            f"{d_test['wape'] * 100:.2f}%" if d_test.get("wape") is not None else "n/a"
        )
        d_conf = item.get("daily_revenue_conformal") or {}
        hs = d_conf.get("horizons") or {}
        ncal_str = (
            f"{(hs.get('30d') or {}).get('n_cal', 0)}/"
            f"{(hs.get('60d') or {}).get('n_cal', 0)}/"
            f"{(hs.get('90d') or {}).get('n_cal', 0)}"
        )
        cov = (
            f"{d_conf['empirical_coverage'] * 100:.1f}%"
            if d_conf.get("empirical_coverage") is not None
            else "n/a"
        )
        width = (
            f"{d_conf['average_interval_width']:,.0f}"
            if d_conf.get("average_interval_width") is not None
            else "n/a"
        )
        lines.append(
            f"| `{item['scenario']}` | `{item['daily_revenue_selected']}` | "
            f"{d_wape} | {'Yes' if d_conf.get('conformal_available') else 'No (Heuristic)'} | "
            f"{ncal_str} | {cov} | {width} |"
        )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


if __name__ == "__main__":
    output = run_benchmark_suite()
    j_path, m_path = write_benchmark_reports(output)
    print(f"Wrote benchmark results to {j_path} and {m_path}")
