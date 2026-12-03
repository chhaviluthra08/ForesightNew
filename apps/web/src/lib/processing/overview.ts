import type { Granularity, MonthlySummaryRow } from "./types.ts";

export type ComputedOverview = {
  hasData: boolean;
  granularity: Granularity | null;
  totalRevenue: number;
  totalExpenses: number;
  netCashFlow: number;
  currentCashBalance: number | null;
  hasBalanceData: boolean;
  expenseToRevenueRatio: number | null;
  monthsCovered: number;
  missingMonths: string[];
  topExpenseCategories: [string, number][];
  topIncomeCategories: [string, number][];
  unsupportedMetrics: string[];
};

function monthSequence(startIso: string, endIso: string): string[] {
  const [sy, sm] = startIso.slice(0, 7).split("-").map(Number);
  const [ey, em] = endIso.slice(0, 7).split("-").map(Number);
  const months: string[] = [];
  let y = sy;
  let m = sm;
  while (y < ey || (y === ey && m <= em)) {
    months.push(`${y}-${String(m).padStart(2, "0")}`);
    m += 1;
    if (m > 12) {
      m = 1;
      y += 1;
    }
  }
  return months;
}

export function computeOverviewFromSummaries(
  summaries: MonthlySummaryRow[],
): ComputedOverview {
  if (summaries.length === 0) {
    return {
      hasData: false,
      granularity: null,
      totalRevenue: 0,
      totalExpenses: 0,
      netCashFlow: 0,
      currentCashBalance: null,
      hasBalanceData: false,
      expenseToRevenueRatio: null,
      monthsCovered: 0,
      missingMonths: [],
      topExpenseCategories: [],
      topIncomeCategories: [],
      unsupportedMetrics: [],
    };
  }

  const ordered = [...summaries].sort((a, b) =>
    a.period_month.localeCompare(b.period_month),
  );

  let totalRevenue = 0;
  let totalExpenses = 0;
  const expenseMap = new Map<string, number>();
  const incomeMap = new Map<string, number>();

  for (const row of ordered) {
    totalRevenue += Number(row.total_revenue);
    totalExpenses += Number(row.total_expenses);
    for (const [cat, val] of Object.entries(row.expense_breakdown ?? {})) {
      expenseMap.set(cat, (expenseMap.get(cat) ?? 0) + Number(val));
    }
    for (const [cat, val] of Object.entries(row.income_breakdown ?? {})) {
      incomeMap.set(cat, (incomeMap.get(cat) ?? 0) + Number(val));
    }
  }

  const balanceRows = ordered.filter(
    (r) => r.has_balance_data && r.closing_cash_balance !== null,
  );
  const hasBalanceData = balanceRows.length > 0;
  const currentCashBalance = hasBalanceData
    ? Number(balanceRows[balanceRows.length - 1].closing_cash_balance)
    : null;

  const observed = new Set(ordered.map((r) => r.period_month.slice(0, 7)));
  const expected = monthSequence(
    ordered[0].period_month,
    ordered[ordered.length - 1].period_month,
  );
  const missingMonths = expected.filter((m) => !observed.has(m));

  const unsupportedMetrics = [
    "Accrual accounting profit (EBITDA / net income) is kept separate and not inferred from cash inflows and outflows.",
  ];
  if (!hasBalanceData) {
    unsupportedMetrics.push(
      "Current cash balance and cash runway require an opening or running balance column in the uploaded statement.",
    );
  }
  if (totalRevenue <= 0) {
    unsupportedMetrics.push(
      "Expense-to-revenue ratio is undefined when recorded revenue is zero.",
    );
  }

  return {
    hasData: true,
    granularity: ordered[ordered.length - 1].granularity,
    totalRevenue: Math.round(totalRevenue * 100) / 100,
    totalExpenses: Math.round(totalExpenses * 100) / 100,
    netCashFlow: Math.round((totalRevenue - totalExpenses) * 100) / 100,
    currentCashBalance,
    hasBalanceData,
    expenseToRevenueRatio:
      totalRevenue > 0
        ? Math.round((totalExpenses / totalRevenue) * 10000) / 10000
        : null,
    monthsCovered: ordered.length,
    missingMonths,
    topExpenseCategories: [...expenseMap.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6),
    topIncomeCategories: [...incomeMap.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6),
    unsupportedMetrics,
  };
}
