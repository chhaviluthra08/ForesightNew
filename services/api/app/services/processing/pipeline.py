"""Pure Python financial normalization, cash-flow reconstruction, and summary logic."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from app.schemas.processing import (
    FinancialOverviewResponse,
    FinancialTransactionResponse,
    Granularity,
    MonthlyFinancialSummaryResponse,
)
from app.schemas.upload import ColumnMapping
from app.services.ingestion.validator import (
    _is_empty,
    _resolve_amount_and_flow,
    parse_flexible_date,
    parse_flexible_amount,
)
from app.services.processing.categorizer import categorize_transaction


@dataclass
class NormalizedTransaction:
    transaction_date: date
    flow_type: Literal["income", "expense"]
    amount: float
    signed_amount: float
    category: str
    category_source: Literal["source", "keyword_rule", "uncategorized"]
    description: str | None
    running_balance: float | None
    row_number: int


@dataclass
class FileNormalizationResult:
    transactions: list[NormalizedTransaction]
    total_raw_rows: int
    skipped_invalid_rows: int
    skipped_duplicate_rows: int
    has_balance_data: bool


def normalize_file_rows(
    rows: list[dict[str, Any]], mapping: ColumnMapping
) -> FileNormalizationResult:
    """Normalize raw parsed rows into clean financial transactions."""
    transactions: list[NormalizedTransaction] = []
    seen_signatures: set[tuple[str, float, str, str]] = set()
    skipped_invalid = 0
    skipped_duplicates = 0
    any_balance = False

    for idx, row in enumerate(rows, start=1):
        if not mapping.date:
            skipped_invalid += 1
            continue

        parsed_date, _ = parse_flexible_date(row.get(mapping.date))
        if parsed_date is None:
            skipped_invalid += 1
            continue

        signed_amount, flow_type, issues = _resolve_amount_and_flow(row, mapping)
        if signed_amount is None or flow_type == "unknown" or issues:
            skipped_invalid += 1
            continue

        running_balance: float | None = None
        if mapping.balance and not _is_empty(row.get(mapping.balance)):
            bal, _ = parse_flexible_amount(row.get(mapping.balance))
            if bal is not None:
                running_balance = round(bal, 2)
                any_balance = True

        source_cat = (
            str(row.get(mapping.category)).strip()
            if mapping.category and not _is_empty(row.get(mapping.category))
            else None
        )
        description = (
            str(row.get(mapping.description)).strip()
            if mapping.description and not _is_empty(row.get(mapping.description))
            else None
        )

        sig = (
            parsed_date.isoformat(),
            round(signed_amount, 2),
            (source_cat or "").lower(),
            (description or "").lower(),
        )
        if sig in seen_signatures:
            skipped_duplicates += 1
            continue
        seen_signatures.add(sig)

        category, category_source = categorize_transaction(
            flow_type=flow_type,
            source_category=source_cat,
            description=description,
        )

        transactions.append(
            NormalizedTransaction(
                transaction_date=parsed_date,
                flow_type=flow_type,
                amount=round(abs(signed_amount), 2),
                signed_amount=round(
                    abs(signed_amount) if flow_type == "income" else -abs(signed_amount),
                    2,
                ),
                category=category,
                category_source=category_source,
                description=description,
                running_balance=running_balance,
                row_number=idx,
            )
        )

    return FileNormalizationResult(
        transactions=transactions,
        total_raw_rows=len(rows),
        skipped_invalid_rows=skipped_invalid,
        skipped_duplicate_rows=skipped_duplicates,
        has_balance_data=any_balance,
    )


def infer_granularity(transactions: list[dict[str, Any]]) -> Granularity:
    """Detect whether observations reflect daily transactions or monthly summaries."""
    if not transactions:
        return "monthly_summary"

    days_per_month: dict[str, set[int]] = defaultdict(set)
    for txn in transactions:
        txn_date = _as_date(txn["transaction_date"])
        month_key = txn_date.strftime("%Y-%m")
        days_per_month[month_key].add(txn_date.day)

    multi_day_months = sum(1 for days in days_per_month.values() if len(days) > 1)
    if multi_day_months >= 1 and len(transactions) > len(days_per_month):
        return "daily_transactions"
    return "monthly_summary"


def _as_date(value: date | str) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _month_sequence(start_month: date, end_month: date) -> list[date]:
    months: list[date] = []
    year, month = start_month.year, start_month.month
    while (year, month) <= (end_month.year, end_month.month):
        months.append(date(year, month, 1))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return months


def build_monthly_summaries(
    transactions: list[dict[str, Any]],
) -> list[MonthlyFinancialSummaryResponse]:
    """Aggregate normalized transactions chronologically by calendar month."""
    if not transactions:
        return []

    granularity = infer_granularity(transactions)
    sorted_txns = sorted(
        transactions,
        key=lambda t: (_as_date(t["transaction_date"]), int(t.get("row_number", 0))),
    )

    buckets: dict[date, list[dict[str, Any]]] = defaultdict(list)
    for txn in sorted_txns:
        d = _as_date(txn["transaction_date"])
        buckets[date(d.year, d.month, 1)].append(txn)

    summaries: list[MonthlyFinancialSummaryResponse] = []
    for period_month in sorted(buckets.keys()):
        month_txns = buckets[period_month]
        revenue = 0.0
        expenses = 0.0
        income_count = 0
        expense_count = 0
        income_cats: dict[str, float] = defaultdict(float)
        expense_cats: dict[str, float] = defaultdict(float)
        closing_balance: float | None = None
        has_balance = False

        for txn in month_txns:
            amt = float(txn["amount"])
            cat = str(txn.get("category") or "Uncategorized")
            if txn["flow_type"] == "income":
                revenue += amt
                income_count += 1
                income_cats[cat] += amt
            else:
                expenses += amt
                expense_count += 1
                expense_cats[cat] += amt

            if txn.get("running_balance") is not None:
                closing_balance = round(float(txn["running_balance"]), 2)
                has_balance = True

        summaries.append(
            MonthlyFinancialSummaryResponse(
                period_month=period_month,
                total_revenue=round(revenue, 2),
                total_expenses=round(expenses, 2),
                net_cash_flow=round(revenue - expenses, 2),
                closing_cash_balance=closing_balance,
                transaction_count=len(month_txns),
                income_count=income_count,
                expense_count=expense_count,
                expense_breakdown={
                    k: round(v, 2)
                    for k, v in sorted(
                        expense_cats.items(), key=lambda item: item[1], reverse=True
                    )
                },
                income_breakdown={
                    k: round(v, 2)
                    for k, v in sorted(
                        income_cats.items(), key=lambda item: item[1], reverse=True
                    )
                },
                has_balance_data=has_balance,
                granularity=granularity,
            )
        )

    return summaries


def build_financial_overview(
    *,
    business_id: Any,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    recent_transactions: list[FinancialTransactionResponse],
) -> FinancialOverviewResponse:
    """Compute business-level KPIs and explicitly document unsupported metrics."""
    if not monthly_summaries:
        return FinancialOverviewResponse(
            business_id=business_id,
            has_data=False,
            unsupported_metrics=[
                "No confirmed financial records have been processed yet."
            ],
        )

    ordered = sorted(monthly_summaries, key=lambda m: m.period_month)
    total_revenue = round(sum(m.total_revenue for m in ordered), 2)
    total_expenses = round(sum(m.total_expenses for m in ordered), 2)
    net_cash_flow = round(total_revenue - total_expenses, 2)
    months_count = len(ordered)

    balance_months = [m for m in ordered if m.has_balance_data and m.closing_cash_balance is not None]
    has_balance_data = len(balance_months) > 0
    current_cash_balance = (
        balance_months[-1].closing_cash_balance if has_balance_data else None
    )

    expense_ratio = (
        round(total_expenses / total_revenue, 4) if total_revenue > 0 else None
    )

    observed_months = {m.period_month for m in ordered}
    expected_months = _month_sequence(ordered[0].period_month, ordered[-1].period_month)
    missing_months = [
        m.strftime("%Y-%m") for m in expected_months if m not in observed_months
    ]

    expense_totals: dict[str, float] = defaultdict(float)
    income_totals: dict[str, float] = defaultdict(float)
    for m in ordered:
        for cat, val in m.expense_breakdown.items():
            expense_totals[cat] += val
        for cat, val in m.income_breakdown.items():
            income_totals[cat] += val

    unsupported_metrics: list[str] = [
        "Accrual accounting profit (EBITDA / net income) is not inferred from cash inflows and outflows because receivables, payables, and depreciation are not separated."
    ]
    if not has_balance_data:
        unsupported_metrics.append(
            "Current cash balance and cash runway cannot be computed because no running or closing cash balance column was provided."
        )
    if total_revenue <= 0:
        unsupported_metrics.append(
            "Expense-to-revenue ratio is undefined when total recorded inflow is zero."
        )

    methodology_notes = [
        "Cash inflows and outflows are aggregated strictly from confirmed uploaded records; missing calendar months are reported rather than filled with estimates."
    ]
    if missing_months:
        methodology_notes.append(
            f"{len(missing_months)} calendar month(s) had no recorded entries between {ordered[0].period_month.strftime('%Y-%m')} and {ordered[-1].period_month.strftime('%Y-%m')}."
        )

    return FinancialOverviewResponse(
        business_id=business_id,
        has_data=True,
        granularity=ordered[-1].granularity,
        total_revenue=total_revenue,
        total_expenses=total_expenses,
        net_cash_flow=net_cash_flow,
        current_cash_balance=current_cash_balance,
        has_balance_data=has_balance_data,
        expense_to_revenue_ratio=expense_ratio,
        average_monthly_revenue=round(total_revenue / months_count, 2),
        average_monthly_expenses=round(total_expenses / months_count, 2),
        average_monthly_net_cash_flow=round(net_cash_flow / months_count, 2),
        months_covered=months_count,
        missing_months=missing_months,
        unsupported_metrics=unsupported_metrics,
        methodology_notes=methodology_notes,
        monthly_summaries=ordered,
        top_expense_categories={
            k: round(v, 2)
            for k, v in sorted(
                expense_totals.items(), key=lambda item: item[1], reverse=True
            )[:8]
        },
        top_income_categories={
            k: round(v, 2)
            for k, v in sorted(
                income_totals.items(), key=lambda item: item[1], reverse=True
            )[:8]
        },
        recent_transactions=recent_transactions,
    )
