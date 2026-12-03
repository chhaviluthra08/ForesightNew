"""Reproducible expanding-window ML benchmark suite across synthetic SME scenarios.

Run with:
    python -m app.ml_lab.run_experiments
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.ml_lab.synthetic_generator import ALL_SCENARIOS, generate_synthetic_business
from app.services.forecasting.backtester import evaluate_models_chronologically
from app.services.forecasting.eligibility import assess_series_eligibility

DEFAULT_SEED = 42
DEFAULT_MONTHS = 30
REPORTS_DIR = Path(__file__).resolve().parent / "reports"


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
        rev_metrics, rev_winner = evaluate_models_chronologically(
            rev_series, eligibility
        )
        exp_metrics, exp_winner = evaluate_models_chronologically(
            exp_series, eligibility
        )

        # Also evaluate daily granularity on the trailing 120 days
        daily_tail = dataset.daily_df.tail(120)
        d_idx = pd.DatetimeIndex(daily_tail["date"])
        d_rev = pd.Series(daily_tail["revenue"].to_numpy(dtype=float), index=d_idx)
        d_elig = assess_series_eligibility(len(d_rev), "daily")
        d_rev_metrics, d_rev_winner = evaluate_models_chronologically(d_rev, d_elig)

        scenario_results.append(
            {
                "scenario": scenario,
                "is_synthetic": True,
                "seed": seed + idx,
                "monthly_observations": len(rev_series),
                "daily_observations": len(d_rev),
                "monthly_revenue_selected": rev_winner,
                "monthly_expenses_selected": exp_winner,
                "daily_revenue_selected": d_rev_winner,
                "monthly_revenue_metrics": [m.model_dump() for m in rev_metrics],
                "monthly_expenses_metrics": [m.model_dump() for m in exp_metrics],
                "daily_revenue_metrics": [m.model_dump() for m in d_rev_metrics],
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "seed": seed,
            "months": months,
            "backtest_strategy": "chronological_expanding_window",
            "selection_criterion": "out_of_sample_wape_then_rmse",
            "synthetic_disclaimer": (
                "Evaluated on seeded synthetic SME scenarios to verify leakage-free backtesting "
                "and model selection. Synthetic performance does not establish real-world generalization."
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
        f"- Disclaimer: {results['config']['synthetic_disclaimer']}",
        "",
        "## Monthly Revenue Backtest Summary (Out-of-Sample)",
        "",
        "| Scenario | Selected Model | MA WAPE | Holt-Winters WAPE | SARIMAX WAPE | XGBoost WAPE |",
        "| :--- | :--- | ---: | ---: | ---: | ---: |",
    ]
    for item in results["scenarios"]:
        by_name = {m["model_name"]: m for m in item["monthly_revenue_metrics"]}
        def fmt_wape(name: str) -> str:
            row = by_name.get(name, {})
            val = row.get("wape")
            return f"{val * 100:.2f}%" if val is not None else "n/a"

        lines.append(
            f"| `{item['scenario']}` | `{item['monthly_revenue_selected']}` | "
            f"{fmt_wape('moving_average')} | {fmt_wape('holt_winters')} | "
            f"{fmt_wape('sarimax')} | {fmt_wape('xgboost')} |"
        )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


if __name__ == "__main__":
    output = run_benchmark_suite()
    j_path, m_path = write_benchmark_reports(output)
    print(f"Wrote benchmark results to {j_path} and {m_path}")
