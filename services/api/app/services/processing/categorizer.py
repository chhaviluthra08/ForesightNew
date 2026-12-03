"""Transparent rule-based categorization for SME income and expense rows."""

import re
from typing import Literal

CategorySource = Literal["source", "keyword_rule", "uncategorized"]

_EXPENSE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Payroll & Wages", re.compile(r"\b(payroll|salary|salaries|wages|stipend|bonus|pf|esi|contractor)\b", re.I)),
    ("Rent & Facilities", re.compile(r"\b(rent|lease|office\s*space|coworking|warehouse|maintenance|property)\b", re.I)),
    ("Software & Cloud", re.compile(r"\b(aws|gcp|azure|cloud|saas|software|hosting|github|figma|notion|adobe|slack|zoom|subscription)\b", re.I)),
    ("Utilities & Telecom", re.compile(r"\b(electricity|power|water|internet|broadband|wifi|phone|mobile|telecom|utility|utilities)\b", re.I)),
    ("Marketing & Ads", re.compile(r"\b(google\s*ads|meta\s*ads|facebook|instagram|marketing|advertising|campaign|seo|promo)\b", re.I)),
    ("Inventory & Suppliers", re.compile(r"\b(inventory|stock|supplier|vendor|raw\s*material|wholesale|goods|cogs|purchase|packaging)\b", re.I)),
    ("Logistics & Shipping", re.compile(r"\b(shipping|freight|courier|delivery|logistics|dhl|fedex|ups|fuel|transport)\b", re.I)),
    ("Taxes & Compliance", re.compile(r"\b(gst|vat|tax|tds|irs|filing|audit|legal|accounting|license|compliance)\b", re.I)),
    ("Bank & Payment Fees", re.compile(r"\b(bank\s*fee|stripe\s*fee|razorpay|gateway|interest|charge|overdraft|processing\s*fee)\b", re.I)),
    ("Travel & Meals", re.compile(r"\b(flight|hotel|travel|uber|ola|cab|meal|dining|coffee|hospitality)\b", re.I)),
]

_INCOME_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Sales & Customer Receipts", re.compile(r"\b(sale|sales|pos|shopify|stripe|razorpay|checkout|order|retail|product)\b", re.I)),
    ("Invoices & Retainers", re.compile(r"\b(invoice|inv[-\s#]*\d+|retainer|consulting|service|client|milestone|project)\b", re.I)),
    ("Subscriptions & Recurring", re.compile(r"\b(subscription|recurring|membership|plan|renewal|mrr|arr)\b", re.I)),
    ("Refunds & Reversals", re.compile(r"\b(refund|reversal|cashback|reimburse|credit\s*note)\b", re.I)),
    ("Interest & Grants", re.compile(r"\b(interest|dividend|grant|subsidy|payout)\b", re.I)),
]


def categorize_transaction(
    *,
    flow_type: Literal["income", "expense"],
    source_category: str | None,
    description: str | None,
) -> tuple[str, CategorySource]:
    """Return (category_name, category_source) without inventing unsupported precision."""
    if source_category and source_category.strip():
        return source_category.strip(), "source"

    text = (description or "").strip()
    if text:
        rules = _INCOME_RULES if flow_type == "income" else _EXPENSE_RULES
        for label, pattern in rules:
            if pattern.search(text):
                return label, "keyword_rule"

    return (
        "Uncategorized Income" if flow_type == "income" else "Uncategorized Expense",
        "uncategorized",
    )
