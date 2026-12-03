"""Reproducible synthetic SME financial data generator for controlled ML experiments.

Generates chronological daily and monthly cash-flow histories across multiple
industries and controlled operating regimes. All outputs are explicitly tagged
as synthetic and must never be conflated with real-world business records.
"""

from dataclasses import dataclass
from datetime import date, timedelta
import math
from typing import Literal

import numpy as np
import pandas as pd

ScenarioName = Literal[
    "normal_operations",
    "business_growth",
    "declining_revenue",
    "delayed_customer_payments",
    "increasing_expenditure",
    "seasonality",
    "cash_flow_crisis",
]

ALL_SCENARIOS: tuple[ScenarioName, ...] = (
    "normal_operations",
    "business_growth",
    "declining_revenue",
    "delayed_customer_payments",
    "increasing_expenditure",
    "seasonality",
    "cash_flow_crisis",
)


@dataclass
class SyntheticBusinessDataset:
    business_code: str
    industry: str
    scenario: ScenarioName
    seed: int
    is_synthetic: bool
    daily_df: pd.DataFrame
    monthly_df: pd.DataFrame


def generate_synthetic_business(
    *,
    scenario: ScenarioName,
    industry: str = "Retail & E-commerce",
    months: int = 30,
    seed: int = 42,
    start_date: date = date(2023, 7, 1),
    opening_cash_balance: float = 45000.0,
) -> SyntheticBusinessDataset:
    """Generate chronological daily & monthly cash-flow records for a scenario."""
    rng = np.random.default_rng(seed)
    n_days = months * 30
    dates = [start_date + timedelta(days=i) for i in range(n_days)]

    base_daily_rev = 1400.0
    base_fixed_daily_exp = 750.0  # rent, base payroll amortized daily
    variable_cost_ratio = 0.36

    daily_rev = np.zeros(n_days, dtype=float)
    daily_exp = np.zeros(n_days, dtype=float)

    # First generate underlying earned billings & operating expenses
    raw_billings = np.zeros(n_days, dtype=float)
    for t in range(n_days):
        progress = t / max(1, n_days - 1)
        dow = dates[t].weekday()
        weekend_factor = 1.18 if dow in (4, 5) else (0.78 if dow == 6 else 1.0)
        seasonal_factor = 1.0 + 0.14 * math.sin(2.0 * math.pi * t / 365.0)

        if scenario == "normal_operations":
            trend = 1.0 + 0.04 * progress
        elif scenario == "business_growth":
            trend = 1.0 + 0.65 * progress
        elif scenario == "declining_revenue":
            trend = max(0.35, 1.15 - 0.58 * progress)
        elif scenario == "delayed_customer_payments":
            trend = 1.0 + 0.05 * progress
        elif scenario == "increasing_expenditure":
            trend = 1.0 + 0.06 * progress
        elif scenario == "seasonality":
            seasonal_factor = 1.0 + 0.42 * math.sin(2.0 * math.pi * (t - 30) / 365.0)
            trend = 1.02
        elif scenario == "cash_flow_crisis":
            # Sharp contraction in final third combined with elevated overhead
            trend = 1.04 if progress < 0.62 else max(0.32, 1.04 - 1.55 * (progress - 0.62))
        else:
            trend = 1.0

        noise = rng.normal(1.0, 0.09)
        raw_billings[t] = max(120.0, base_daily_rev * trend * weekend_factor * seasonal_factor * noise)

        # Expense dynamics
        cost_inflation = 1.0 + 0.08 * progress
        if scenario == "increasing_expenditure":
            cost_inflation = 1.0 + 0.55 * progress
        elif scenario == "cash_flow_crisis" and progress >= 0.55:
            cost_inflation = 1.28 + 0.25 * (progress - 0.55)

        fixed_part = base_fixed_daily_exp * cost_inflation
        variable_part = raw_billings[t] * variable_cost_ratio * (1.12 if scenario == "increasing_expenditure" else 1.0)
        exp_noise = rng.normal(1.0, 0.06)
        daily_exp[t] = max(80.0, (fixed_part + variable_part) * exp_noise)

    # Apply receivables collection lag when customer payments are delayed
    if scenario == "delayed_customer_payments":
        for t in range(n_days):
            progress = t / max(1, n_days - 1)
            lag_days = 7 if progress < 0.45 else 28
            target_day = t + lag_days
            if target_day < n_days:
                daily_rev[target_day] += raw_billings[t] * 0.94  # slight bad-debt haircut
            if t < 7:
                daily_rev[t] += base_daily_rev * 0.85
    else:
        daily_rev = raw_billings

    # Reconstruct chronological running cash balance
    balance = opening_cash_balance
    balances = np.zeros(n_days, dtype=float)
    for t in range(n_days):
        balance = round(balance + daily_rev[t] - daily_exp[t], 2)
        balances[t] = balance

    daily_df = pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "revenue": np.round(daily_rev, 2),
            "expenses": np.round(daily_exp, 2),
            "net_cash_flow": np.round(daily_rev - daily_exp, 2),
            "cash_balance": balances,
            "scenario": scenario,
            "industry": industry,
            "is_synthetic": True,
        }
    )

    daily_df["period_month"] = daily_df["date"].dt.to_period("M").dt.to_timestamp()
    monthly_df = (
        daily_df.groupby("period_month", as_index=False)
        .agg(
            revenue=("revenue", "sum"),
            expenses=("expenses", "sum"),
            net_cash_flow=("net_cash_flow", "sum"),
            closing_cash_balance=("cash_balance", "last"),
        )
        .sort_values("period_month")
        .reset_index(drop=True)
    )
    monthly_df["revenue"] = monthly_df["revenue"].round(2)
    monthly_df["expenses"] = monthly_df["expenses"].round(2)
    monthly_df["net_cash_flow"] = monthly_df["net_cash_flow"].round(2)
    monthly_df["scenario"] = scenario
    monthly_df["is_synthetic"] = True

    return SyntheticBusinessDataset(
        business_code=f"SYN-{scenario.upper()}-{seed}",
        industry=industry,
        scenario=scenario,
        seed=seed,
        is_synthetic=True,
        daily_df=daily_df,
        monthly_df=monthly_df,
    )
