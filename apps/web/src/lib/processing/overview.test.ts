import assert from "node:assert/strict";
import test from "node:test";

import { computeOverviewFromSummaries } from "./overview.ts";
import type { MonthlySummaryRow } from "./types.ts";

test("computes cash-flow totals, missing months, and respects absent balance data", () => {
  const summaries: MonthlySummaryRow[] = [
    {
      period_month: "2025-01-01",
      total_revenue: 10000,
      total_expenses: 6000,
      net_cash_flow: 4000,
      closing_cash_balance: null,
      transaction_count: 12,
      income_count: 4,
      expense_count: 8,
      expense_breakdown: { "Payroll & Wages": 4000, "Rent & Facilities": 2000 },
      income_breakdown: { "Invoices & Retainers": 10000 },
      has_balance_data: false,
      granularity: "daily_transactions",
    },
    {
      period_month: "2025-03-01",
      total_revenue: 12000,
      total_expenses: 7000,
      net_cash_flow: 5000,
      closing_cash_balance: null,
      transaction_count: 10,
      income_count: 5,
      expense_count: 5,
      expense_breakdown: { "Payroll & Wages": 4500, "Software & Cloud": 2500 },
      income_breakdown: { "Invoices & Retainers": 12000 },
      has_balance_data: false,
      granularity: "daily_transactions",
    },
  ];

  const overview = computeOverviewFromSummaries(summaries);
  assert.equal(overview.hasData, true);
  assert.equal(overview.totalRevenue, 22000);
  assert.equal(overview.totalExpenses, 13000);
  assert.equal(overview.netCashFlow, 9000);
  assert.equal(overview.hasBalanceData, false);
  assert.equal(overview.currentCashBalance, null);
  assert.deepEqual(overview.missingMonths, ["2025-02"]);
  assert.equal(overview.topExpenseCategories[0][0], "Payroll & Wages");
  assert.equal(overview.topExpenseCategories[0][1], 8500);
});
