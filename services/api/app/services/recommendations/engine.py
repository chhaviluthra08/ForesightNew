"""Evidence-backed business recommendation engine grounded in calculated results."""

from app.schemas.forecast import ForecastResponse
from app.schemas.intelligence import (
    RecommendationPriority,
    RecommendationResponse,
    RiskAlertResponse,
)
from app.schemas.processing import FinancialOverviewResponse, MonthlyFinancialSummaryResponse


def generate_recommendations(
    *,
    overview: FinancialOverviewResponse,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    forecast: ForecastResponse | None,
    risk_alerts: list[RiskAlertResponse],
    currency: str,
) -> list[RecommendationResponse]:
    """Generate practical, data-grounded recommendations without generic filler."""
    if not overview.has_data or not monthly_summaries:
        return []

    recs: list[RecommendationResponse] = []
    alert_types = {a.risk_type: a for a in risk_alerts}
    avg_exp = overview.average_monthly_expenses or 0.0
    avg_rev = overview.average_monthly_revenue or 0.0

    # 1. Projected cash shortage or low runway -> Receivables acceleration & cash buffer
    if "projected_cash_shortage" in alert_types or "liquidity_runway" in alert_types or "projected_net_outflow" in alert_types:
        h90 = forecast.horizon_summaries.get("90") if forecast else None
        gap = abs(h90.projected_net_cash_flow) if h90 and h90.projected_net_cash_flow < 0 else avg_exp
        target_buffer = round(avg_exp * 2.0, 2)
        recs.append(
            RecommendationResponse(
                priority="high",
                title="Tighten customer payment collection and protect near-term cash",
                action=(
                    "Follow up on open receivables immediately, shorten invoice payment terms on new quotes, "
                    "and pause non-essential capital or discretionary spending over the next 30–60 days."
                ),
                rationale=(
                    "Projected outflows or trailing burn indicate liquidity pressure unless cash inflows arrive earlier "
                    "or outgoing disbursements are reduced."
                ),
                supporting_figures={
                    "currency": currency,
                    "average_monthly_expenses": avg_exp,
                    "current_cash_balance": overview.current_cash_balance,
                    "projected_90d_net_cash_flow": h90.projected_net_cash_flow if h90 else None,
                    "recommended_2_month_reserve": target_buffer,
                },
                estimated_impact=(
                    f"Closing {currency} {gap:,.2f} in net cash gap or building toward a {currency} {target_buffer:,.2f} "
                    "2-month reserve prevents forced short-term borrowing."
                ),
                assumptions_and_limitations=(
                    "Assumes customer invoices exist to accelerate and discretionary outlays can be deferred without halting core delivery."
                ),
            )
        )

    # 2. Top / rising expense category review
    if overview.top_expense_categories:
        top_cat, top_total = next(iter(overview.top_expense_categories.items()))
        cat_share = (top_total / overview.total_expenses * 100.0) if overview.total_expenses > 0 else 0.0
        monthly_cat_avg = round(top_total / max(1, overview.months_covered), 2)
        ten_pct_monthly_saving = round(monthly_cat_avg * 0.10, 2)
        priority: RecommendationPriority = (
            "high"
            if ("increasing_operating_costs" in alert_types or "expense_anomaly" in alert_types)
            else "medium"
        )
        recs.append(
            RecommendationResponse(
                priority=priority,
                title=f"Audit and optimize '{top_cat}' expenditure",
                action=(
                    f"Review vendor invoices and recurring commitments inside '{top_cat}' "
                    "to eliminate unused capacity or renegotiate unit rates."
                ),
                rationale=(
                    f"'{top_cat}' is your largest outflow category, representing {cat_share:.1f}% "
                    f"of total recorded outflows ({currency} {top_total:,.2f} over {overview.months_covered} month(s))."
                ),
                supporting_figures={
                    "currency": currency,
                    "category": top_cat,
                    "category_total": top_total,
                    "share_of_total_expenses_pct": round(cat_share, 2),
                    "monthly_average_spend": monthly_cat_avg,
                    "ten_percent_reduction_monthly": ten_pct_monthly_saving,
                },
                estimated_impact=(
                    f"A 10% reduction in '{top_cat}' saves approximately {currency} {ten_pct_monthly_saving:,.2f} per month "
                    f"({currency} {ten_pct_monthly_saving * 3:,.2f} per quarter)."
                ),
                assumptions_and_limitations=(
                    "Assumes a portion of this category is variable or renegotiable; fixed statutory/contract obligations may limit near-term savings."
                ),
            )
        )

    # 3. Supplier payment terms when Inventory/Suppliers is material or expenses are high
    supplier_total = overview.top_expense_categories.get("Inventory & Suppliers", 0.0)
    if supplier_total > 0 or "increasing_operating_costs" in alert_types:
        base_amt = supplier_total if supplier_total > 0 else overview.total_expenses
        monthly_supplier = round(base_amt / max(1, overview.months_covered), 2)
        working_cap_relief = round(monthly_supplier * (15.0 / 30.0), 2)
        recs.append(
            RecommendationResponse(
                priority="medium",
                title="Negotiate extended supplier payment terms",
                action=(
                    "Request Net-30 or Net-45 payment windows with key suppliers, or split bulk orders into smaller "
                    "batches aligned with customer cash receipts."
                ),
                rationale=(
                    "Matching outgoing supplier disbursements more closely to incoming customer collections improves "
                    "working-capital timing without reducing sales volume."
                ),
                supporting_figures={
                    "currency": currency,
                    "monthly_supplier_or_operating_outflow": monthly_supplier,
                    "estimated_15_day_timing_relief": working_cap_relief,
                },
                estimated_impact=(
                    f"Shifting payment timing by 15 days retains roughly {currency} {working_cap_relief:,.2f} in average "
                    "intra-month working capital."
                ),
                assumptions_and_limitations=(
                    "Improves cash timing rather than total profitability; requires supplier agreement without losing early-pay discounts exceeding borrowing cost."
                ),
            )
        )

    # 4. Pricing & margin review when expense ratio is tight or revenue is declining
    ratio = overview.expense_to_revenue_ratio
    if "declining_revenue" in alert_types or (ratio is not None and ratio >= 0.85):
        five_pct_rev = round(avg_rev * 0.05, 2)
        recs.append(
            RecommendationResponse(
                priority="high" if "declining_revenue" in alert_types else "medium",
                title="Review pricing tiers and low-margin offerings",
                action=(
                    "Evaluate price adjustments on inelastic products/retainers, bundle high-demand services, "
                    "and pause discounting on low-margin lines."
                ),
                rationale=(
                    f"Outflows currently consume {(ratio * 100):.1f}% of inflows"
                    if ratio is not None
                    else "Recent monthly inflows show a contraction trend"
                )
                + f" against average monthly inflows of {currency} {avg_rev:,.2f}.",
                supporting_figures={
                    "currency": currency,
                    "average_monthly_revenue": avg_rev,
                    "expense_to_revenue_ratio": ratio,
                    "five_percent_inflow_lift_monthly": five_pct_rev,
                },
                estimated_impact=(
                    f"A 5% improvement in realized pricing/revenue yields {currency} {five_pct_rev:,.2f}/month "
                    "if unit volume holds."
                ),
                assumptions_and_limitations=(
                    "Cash-flow records do not include unit-level gross margin or price elasticity; test pricing changes on a subset of customers first."
                ),
            )
        )

    # 5. Seasonal reserve planning
    if "seasonal_fluctuation" in alert_types:
        ev = alert_types["seasonal_fluctuation"].financial_evidence
        recs.append(
            RecommendationResponse(
                priority="medium",
                title="Pre-fund a seasonal operating reserve during peak months",
                action=(
                    "Set aside a fixed percentage of peak-month net inflows into a dedicated reserve account "
                    "to cover fixed overhead during predictable slow months."
                ),
                rationale=(
                    f"Observed inflows ranged from {currency} {ev.get('trough_revenue', 0):,.2f} ({ev.get('trough_month')}) "
                    f"to {currency} {ev.get('peak_revenue', 0):,.2f} ({ev.get('peak_month')})."
                ),
                supporting_figures={
                    "currency": currency,
                    **ev,
                    "average_monthly_expenses": avg_exp,
                },
                estimated_impact=(
                    f"Maintaining a buffer equal to 1–2 months of expenses ({currency} {avg_exp:,.2f}–{avg_exp * 2:,.2f}) "
                    "prevents seasonal deficits."
                ),
                assumptions_and_limitations=(
                    "Assumes historical seasonal amplitude repeats; verify whether past peaks were driven by one-off contracts."
                ),
            )
        )

    # 6. Positive-cashflow baseline recommendation if no risks triggered above
    if not recs:
        two_mo_reserve = round(avg_exp * 2.0, 2)
        recs.append(
            RecommendationResponse(
                priority="low",
                title="Maintain a 2-month operating cash reserve",
                action=(
                    f"Keep at least {currency} {two_mo_reserve:,.2f} in liquid reserves while continuing monthly "
                    "reconciliation of cash inflows and outflows."
                ),
                rationale=(
                    f"Net cash flow is currently positive ({currency} {overview.net_cash_flow:,.2f} across "
                    f"{overview.months_covered} month(s)), with average monthly outflows of {currency} {avg_exp:,.2f}."
                ),
                supporting_figures={
                    "currency": currency,
                    "net_cash_flow": overview.net_cash_flow,
                    "average_monthly_expenses": avg_exp,
                    "target_two_month_reserve": two_mo_reserve,
                },
                estimated_impact="Protects operating continuity against unexpected customer payment delays.",
                assumptions_and_limitations=(
                    "Reserve target is heuristic (2x average monthly outflow) and should be adjusted for upcoming planned commitments."
                ),
            )
        )

    return recs
