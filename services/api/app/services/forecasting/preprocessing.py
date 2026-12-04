"""Chronological preprocessing distinguishing zero-activity days from missing or incomplete periods."""

import calendar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from app.schemas.forecast import ForecastGranularity
from app.schemas.processing import MonthlyFinancialSummaryResponse


@dataclass
class PreparedSeriesBundle:
    granularity: ForecastGranularity
    rev_series: pd.Series
    exp_series: pd.Series
    latest_balance: float | None
    active_days_count: int
    observed_months: list[str] = field(default_factory=list)
    missing_months: list[str] = field(default_factory=list)
    incomplete_trailing_month: str | None = None
    notes: list[str] = field(default_factory=list)


def _as_date(val: Any) -> date:
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _month_sequence(start_ym: tuple[int, int], end_ym: tuple[int, int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    y, m = start_ym
    while (y, m) <= end_ym:
        out.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _detect_incomplete_trailing_month(
    max_d: date,
    observed_month_count: int,
) -> str | None:
    """Flag trailing month if records stop more than 3 days before month-end."""
    if observed_month_count < 2:
        return None
    last_day = calendar.monthrange(max_d.year, max_d.month)[1]
    if max_d.day < last_day - 3:
        return f"{max_d.year:04d}-{max_d.month:02d}"
    return None


def prepare_forecast_inputs(
    *,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    transactions: list[dict[str, Any]],
) -> PreparedSeriesBundle:
    """Prepare leak-free chronological revenue/expense series without fake zero-filled gaps."""
    ordered_summaries = sorted(monthly_summaries, key=lambda s: s.period_month)
    observed_yms = {(s.period_month.year, s.period_month.month) for s in ordered_summaries}
    all_yms = _month_sequence(
        (ordered_summaries[0].period_month.year, ordered_summaries[0].period_month.month),
        (ordered_summaries[-1].period_month.year, ordered_summaries[-1].period_month.month),
    )
    missing_months = [f"{y:04d}-{m:02d}" for (y, m) in all_yms if (y, m) not in observed_yms]
    observed_month_labels = [f"{y:04d}-{m:02d}" for (y, m) in sorted(observed_yms)]

    notes: list[str] = []
    if missing_months:
        notes.append(
            f"Missing statement month(s) detected ({', '.join(missing_months)}). "
            "Foresight does not fill missing months with synthetic zeros."
        )

    incomplete_trailing: str | None = None
    if transactions:
        txn_dates = [_as_date(t["transaction_date"]) for t in transactions]
        max_txn_d = max(txn_dates)
        incomplete_trailing = _detect_incomplete_trailing_month(
            max_txn_d, len(observed_yms)
        )
        if incomplete_trailing:
            notes.append(
                f"Trailing month {incomplete_trailing} ends on {max_txn_d.isoformat()} "
                "and is incomplete; excluded from completed evaluation periods."
            )

    # Attempt daily preparation when source records have transaction-level dates
    if ordered_summaries[-1].granularity == "daily_transactions" and transactions:
        daily_bundle = _prepare_daily_bundle(
            transactions=transactions,
            observed_yms=observed_yms,
            all_yms=all_yms,
            missing_months=missing_months,
            observed_month_labels=observed_month_labels,
            incomplete_trailing=incomplete_trailing,
            notes=list(notes),
        )
        if daily_bundle is not None:
            return daily_bundle

    # Monthly fallback: exclude incomplete trailing month if enough complete months exist
    complete_summaries = [
        s
        for s in ordered_summaries
        if f"{s.period_month.year:04d}-{s.period_month.month:02d}" != incomplete_trailing
    ]
    if len(complete_summaries) < len(ordered_summaries) and complete_summaries:
        used_summaries = complete_summaries
    else:
        used_summaries = ordered_summaries

    # If monthly series has a missing-month gap, keep the longest contiguous observed block
    blocks: list[list[MonthlyFinancialSummaryResponse]] = []
    current_block: list[MonthlyFinancialSummaryResponse] = []
    for item in used_summaries:
        if not current_block:
            current_block.append(item)
            continue
        prev = current_block[-1].period_month
        prev_ym = (prev.year, prev.month)
        next_y = prev_ym[0] + (1 if prev_ym[1] == 12 else 0)
        next_m = 1 if prev_ym[1] == 12 else prev_ym[1] + 1
        if (item.period_month.year, item.period_month.month) == (next_y, next_m):
            current_block.append(item)
        else:
            blocks.append(current_block)
            current_block = [item]
    if current_block:
        blocks.append(current_block)

    # Prefer trailing contiguous block when tied
    best_block = max(blocks, key=lambda b: (len(b), b[-1].period_month))
    if len(best_block) < len(used_summaries):
        notes.append(
            f"Monthly series restricted to longest contiguous block "
            f"({best_block[0].period_month.strftime('%Y-%m')} to "
            f"{best_block[-1].period_month.strftime('%Y-%m')}) to avoid lagging across missing months."
        )

    idx = pd.DatetimeIndex([pd.Timestamp(s.period_month) for s in best_block])
    rev_series = pd.Series([float(s.total_revenue) for s in best_block], index=idx, dtype=float)
    exp_series = pd.Series([float(s.total_expenses) for s in best_block], index=idx, dtype=float)

    balance_rows = [
        s for s in ordered_summaries if s.has_balance_data and s.closing_cash_balance is not None
    ]
    latest_balance = float(balance_rows[-1].closing_cash_balance) if balance_rows else None

    return PreparedSeriesBundle(
        granularity="monthly",
        rev_series=rev_series,
        exp_series=exp_series,
        latest_balance=latest_balance,
        active_days_count=len(best_block),
        observed_months=observed_month_labels,
        missing_months=missing_months,
        incomplete_trailing_month=incomplete_trailing,
        notes=notes,
    )


def _prepare_daily_bundle(
    *,
    transactions: list[dict[str, Any]],
    observed_yms: set[tuple[int, int]],
    all_yms: list[tuple[int, int]],
    missing_months: list[str],
    observed_month_labels: list[str],
    incomplete_trailing: str | None,
    notes: list[str],
) -> PreparedSeriesBundle | None:
    """Build daily series inside complete observed months only (preserving true 0-flow days)."""
    df = pd.DataFrame(
        {
            "date": pd.to_datetime([t["transaction_date"] for t in transactions]),
            "flow_type": [t["flow_type"] for t in transactions],
            "amount": [float(t["amount"]) for t in transactions],
            "running_balance": [
                float(t["running_balance"])
                if t.get("running_balance") is not None
                else np.nan
                for t in transactions
            ],
        }
    )

    bal_rows = df.dropna(subset=["running_balance"])
    latest_balance = (
        round(float(bal_rows.iloc[-1]["running_balance"]), 2)
        if not bal_rows.empty
        else None
    )

    # Filter out incomplete trailing month from completed daily evaluation series
    usable_yms = {
        ym
        for ym in observed_yms
        if f"{ym[0]:04d}-{ym[1]:02d}" != incomplete_trailing
    }
    if not usable_yms:
        usable_yms = set(observed_yms)

    # Partition usable observed months into contiguous month blocks (do NOT bridge missing months)
    contiguous_month_blocks: list[list[tuple[int, int]]] = []
    cur: list[tuple[int, int]] = []
    for ym in all_yms:
        if ym in usable_yms:
            cur.append(ym)
        else:
            if cur:
                contiguous_month_blocks.append(cur)
                cur = []
    if cur:
        contiguous_month_blocks.append(cur)

    if not contiguous_month_blocks:
        return None

    # Use the longest contiguous observed month block (tie-break: most recent)
    chosen_months = max(contiguous_month_blocks, key=lambda b: (len(b), b[-1]))
    if len(chosen_months) < len(usable_yms):
        notes.append(
            f"Daily modeling uses the contiguous complete block "
            f"{chosen_months[0][0]:04d}-{chosen_months[0][1]:02d} to "
            f"{chosen_months[-1][0]:04d}-{chosen_months[-1][1]:02d} without bridging missing months."
        )

    min_txn_d = df["date"].min().date()
    max_txn_d = df["date"].max().date()
    raw_block_start = date(chosen_months[0][0], chosen_months[0][1], 1)
    block_start = max(raw_block_start, min_txn_d) if chosen_months[0] == min(usable_yms) else raw_block_start
    end_y, end_m = chosen_months[-1]
    end_last_day = calendar.monthrange(end_y, end_m)[1]
    block_end = min(date(end_y, end_m, end_last_day), max_txn_d) if incomplete_trailing is None else date(end_y, end_m, end_last_day)

    in_block = df[(df["date"] >= pd.Timestamp(block_start)) & (df["date"] <= pd.Timestamp(block_end))]
    active_days = int(in_block["date"].dt.date.nunique())
    span_days = (block_end - block_start).days + 1
    if span_days < 21 or active_days < 10:
        return None

    daily_rev = in_block[in_block["flow_type"] == "income"].groupby("date")["amount"].sum()
    daily_exp = in_block[in_block["flow_type"] == "expense"].groupby("date")["amount"].sum()

    # Reindex ONLY over the contiguous observed-month range (true zero-flow days stay 0.0)
    full_idx = pd.date_range(start=block_start, end=block_end, freq="D")
    rev_series = daily_rev.reindex(full_idx, fill_value=0.0).astype(float)
    exp_series = daily_exp.reindex(full_idx, fill_value=0.0).astype(float)

    return PreparedSeriesBundle(
        granularity="daily",
        rev_series=rev_series,
        exp_series=exp_series,
        latest_balance=latest_balance,
        active_days_count=active_days,
        observed_months=observed_month_labels,
        missing_months=missing_months,
        incomplete_trailing_month=incomplete_trailing,
        notes=notes,
    )
