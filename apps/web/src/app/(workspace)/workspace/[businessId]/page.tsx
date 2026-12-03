import { AlertTriangle, ArrowRight, Upload } from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { CashflowTrendChart } from "@/components/charts/cashflow-trend-chart";
import { Container } from "@/components/layout/container";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { BusinessRecord } from "@/lib/business/types";
import { computeOverviewFromSummaries } from "@/lib/processing/overview";
import type { MonthlySummaryRow } from "@/lib/processing/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

function formatMoney(amount: number | null, currency: string): string {
  if (amount === null) return "—";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

function formatMonthLabel(isoDate: string): string {
  const [y, m] = isoDate.slice(0, 7).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-US", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export default async function BusinessOverviewPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { businessId } = await params;
  const supabase = await createClient();
  const { data } = await supabase
    .from("businesses")
    .select(
      "id, user_id, name, industry, location, currency, business_size, reporting_frequency, created_at, updated_at",
    )
    .eq("id", businessId)
    .eq("user_id", user.id)
    .maybeSingle();

  if (!data) notFound();
  const business = data as BusinessRecord;
  const currency = business.currency ?? "USD";

  const { data: summaryRows } = await supabase
    .from("monthly_financial_summaries")
    .select(
      "period_month, total_revenue, total_expenses, net_cash_flow, closing_cash_balance, transaction_count, income_count, expense_count, expense_breakdown, income_breakdown, has_balance_data, granularity",
    )
    .eq("business_id", business.id)
    .eq("user_id", user.id)
    .order("period_month", { ascending: true });

  const summaries = (summaryRows ?? []) as MonthlySummaryRow[];
  const overview = computeOverviewFromSummaries(summaries);

  const profileFields = [
    { label: "Industry", value: business.industry ?? "Not specified" },
    { label: "Location", value: business.location ?? "Not specified" },
    { label: "Currency", value: currency },
    {
      label: "Reporting cadence",
      value: business.reporting_frequency ?? "Not specified",
    },
    { label: "Business size", value: business.business_size ?? "Not specified" },
  ];

  return (
    <main>
      <Container className="py-12 sm:py-16">
        {!overview.hasData ? (
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(260px,0.75fr)]">
            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
                Financial overview
              </p>
              <h2 className="mt-3 font-serif text-3xl tracking-tight">
                No processed financial records yet
              </h2>
              <p className="mt-4 max-w-xl text-sm leading-7 text-muted">
                Foresight does not display placeholder revenue, expense, or
                cash-flow numbers. Upload historical spreadsheets or PDFs for{" "}
                <span className="font-medium text-foreground">
                  {business.name}
                </span>
                , confirm the column mapping, and process them to reconstruct
                your cash-flow history.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button asChild>
                  <Link href={`/workspace/${business.id}/upload`}>
                    <Upload className="h-4 w-4" />
                    Go to data upload
                  </Link>
                </Button>
                <Button asChild variant="secondary">
                  <Link href={`/workspace/${business.id}/settings`}>
                    Edit profile
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
              </div>
            </section>

            <aside className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <h2 className="font-serif text-xl tracking-tight">
                Business profile
              </h2>
              <dl className="mt-6 divide-y divide-line border-t border-line">
                {profileFields.map((item) => (
                  <div
                    key={item.label}
                    className="flex items-baseline justify-between gap-4 py-3.5 text-sm"
                  >
                    <dt className="text-muted">{item.label}</dt>
                    <dd className="text-right font-medium capitalize text-foreground">
                      {item.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </aside>
          </div>
        ) : (
          <div className="space-y-10">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
                  Financial overview
                </p>
                <h2 className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
                  Historical cash flow &amp; operating ledger
                </h2>
                <p className="mt-2 text-sm text-muted">
                  Aggregated across {overview.monthsCovered} observed month(s) ·
                  Granularity:{" "}
                  <span className="font-medium text-foreground">
                    {overview.granularity === "daily_transactions"
                      ? "Daily transactions"
                      : "Monthly summaries"}
                  </span>
                </p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link href={`/workspace/${business.id}/forecast`}>
                    Open 30/60/90d forecast
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
                <Button asChild variant="secondary">
                  <Link href={`/workspace/${business.id}/intelligence`}>
                    Risks &amp; advice
                  </Link>
                </Button>
                <Button asChild variant="secondary">
                  <Link href={`/workspace/${business.id}/upload`}>
                    <Upload className="h-4 w-4" />
                    Upload records
                  </Link>
                </Button>
              </div>
            </div>

            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg border border-line bg-surface p-5">
                <dt className="text-xs font-medium tracking-wider text-muted uppercase">
                  Total revenue (inflows)
                </dt>
                <dd className="mt-2 font-serif text-3xl tracking-tight text-foreground">
                  {formatMoney(overview.totalRevenue, currency)}
                </dd>
              </div>
              <div className="rounded-lg border border-line bg-surface p-5">
                <dt className="text-xs font-medium tracking-wider text-muted uppercase">
                  Total expenses (outflows)
                </dt>
                <dd className="mt-2 font-serif text-3xl tracking-tight text-foreground">
                  {formatMoney(overview.totalExpenses, currency)}
                </dd>
              </div>
              <div className="rounded-lg border border-line bg-surface p-5">
                <dt className="text-xs font-medium tracking-wider text-muted uppercase">
                  Net cash flow
                </dt>
                <dd
                  className={`mt-2 font-serif text-3xl tracking-tight ${
                    overview.netCashFlow < 0 ? "text-danger" : "text-foreground"
                  }`}
                >
                  {formatMoney(overview.netCashFlow, currency)}
                </dd>
              </div>
              <div className="rounded-lg border border-line bg-surface p-5">
                <dt className="text-xs font-medium tracking-wider text-muted uppercase">
                  Current cash balance
                </dt>
                <dd className="mt-2 font-serif text-3xl tracking-tight text-foreground">
                  {overview.hasBalanceData
                    ? formatMoney(overview.currentCashBalance, currency)
                    : "Not provided"}
                </dd>
                {!overview.hasBalanceData ? (
                  <p className="mt-1 text-xs text-muted">
                    No balance column mapped
                  </p>
                ) : null}
              </div>
            </dl>

            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <div className="mb-6 flex flex-wrap items-baseline justify-between gap-4">
                <div>
                  <h3 className="font-serif text-2xl tracking-tight">
                    Revenue, expenses &amp; net cash flow
                  </h3>
                  <p className="mt-1 text-sm text-muted">
                    Blue bars show monthly inflows, lavender bars show outflows,
                    and the navy line tracks net cash flow.
                  </p>
                </div>
                {overview.expenseToRevenueRatio !== null ? (
                  <Badge variant="neutral">
                    Expense / Inflow ratio:{" "}
                    {(overview.expenseToRevenueRatio * 100).toFixed(1)}%
                  </Badge>
                ) : null}
              </div>
              <CashflowTrendChart summaries={summaries} currency={currency} />
            </section>

            <div className="grid gap-8 lg:grid-cols-2">
              <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
                <h3 className="font-serif text-xl tracking-tight">
                  Top expense categories
                </h3>
                {overview.topExpenseCategories.length === 0 ? (
                  <p className="mt-4 text-sm text-muted">
                    No expense entries recorded.
                  </p>
                ) : (
                  <dl className="mt-4 divide-y divide-line border-t border-line">
                    {overview.topExpenseCategories.map(([cat, total]) => (
                      <div
                        key={cat}
                        className="flex items-baseline justify-between gap-4 py-3 text-sm"
                      >
                        <dt className="text-foreground">{cat}</dt>
                        <dd className="font-medium text-foreground">
                          {formatMoney(total, currency)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </section>

              <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
                <h3 className="font-serif text-xl tracking-tight">
                  Top income categories
                </h3>
                {overview.topIncomeCategories.length === 0 ? (
                  <p className="mt-4 text-sm text-muted">
                    No income entries recorded.
                  </p>
                ) : (
                  <dl className="mt-4 divide-y divide-line border-t border-line">
                    {overview.topIncomeCategories.map(([cat, total]) => (
                      <div
                        key={cat}
                        className="flex items-baseline justify-between gap-4 py-3 text-sm"
                      >
                        <dt className="text-foreground">{cat}</dt>
                        <dd className="font-medium text-foreground">
                          {formatMoney(total, currency)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </section>
            </div>

            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <h3 className="font-serif text-xl tracking-tight">
                Monthly reconstructed ledger
              </h3>
              <div className="mt-4 overflow-x-auto rounded-md border border-line">
                <table className="min-w-full divide-y divide-line text-left text-sm">
                  <thead className="bg-background/80 text-xs uppercase tracking-wider text-muted">
                    <tr>
                      <th className="px-4 py-3">Month</th>
                      <th className="px-4 py-3 text-right">Inflows</th>
                      <th className="px-4 py-3 text-right">Outflows</th>
                      <th className="px-4 py-3 text-right">Net cash flow</th>
                      <th className="px-4 py-3 text-right">Closing balance</th>
                      <th className="px-4 py-3 text-right">Entries</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line bg-surface">
                    {summaries.map((row) => (
                      <tr key={row.period_month}>
                        <td className="whitespace-nowrap px-4 py-2.5 font-medium">
                          {formatMonthLabel(row.period_month)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-2.5 text-right">
                          {formatMoney(Number(row.total_revenue), currency)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-2.5 text-right">
                          {formatMoney(Number(row.total_expenses), currency)}
                        </td>
                        <td
                          className={`whitespace-nowrap px-4 py-2.5 text-right font-medium ${
                            Number(row.net_cash_flow) < 0
                              ? "text-danger"
                              : "text-foreground"
                          }`}
                        >
                          {formatMoney(Number(row.net_cash_flow), currency)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-2.5 text-right text-muted">
                          {row.has_balance_data &&
                          row.closing_cash_balance !== null
                            ? formatMoney(
                                Number(row.closing_cash_balance),
                                currency,
                              )
                            : "—"}
                        </td>
                        <td className="px-4 py-2.5 text-right text-muted">
                          {row.transaction_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <h3 className="font-serif text-xl tracking-tight">
                Data boundaries &amp; missing information
              </h3>
              <ul className="mt-4 space-y-2.5 text-sm leading-6 text-muted">
                {overview.missingMonths.length > 0 ? (
                  <li className="flex items-start gap-2">
                    <AlertTriangle className="mt-1 h-4 w-4 shrink-0 text-accent" />
                    <span>
                      Missing calendar months with no recorded transactions:{" "}
                      <span className="font-medium text-foreground">
                        {overview.missingMonths.join(", ")}
                      </span>
                      . Foresight does not invent values for missing months.
                    </span>
                  </li>
                ) : null}
                {overview.unsupportedMetrics.map((note) => (
                  <li key={note} className="flex items-start gap-2">
                    <AlertTriangle className="mt-1 h-4 w-4 shrink-0 text-accent" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </Container>
    </main>
  );
}
