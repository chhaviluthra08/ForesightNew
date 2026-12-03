import { notFound, redirect } from "next/navigation";

import { ForecastWorkspace } from "@/components/intelligence/forecast-workspace";
import { Container } from "@/components/layout/container";
import type { ForecastRecord } from "@/lib/intelligence/types";
import type { MonthlySummaryRow } from "@/lib/processing/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function BusinessForecastPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { businessId } = await params;
  const supabase = await createClient();
  const { data: business } = await supabase
    .from("businesses")
    .select("id, name, currency")
    .eq("id", businessId)
    .eq("user_id", user.id)
    .maybeSingle();

  if (!business) notFound();

  const [{ data: summaryRows }, { data: forecastRows }] = await Promise.all([
    supabase
      .from("monthly_financial_summaries")
      .select(
        "period_month, total_revenue, total_expenses, net_cash_flow, closing_cash_balance, transaction_count, income_count, expense_count, expense_breakdown, income_breakdown, has_balance_data, granularity",
      )
      .eq("business_id", business.id)
      .eq("user_id", user.id)
      .order("period_month", { ascending: true }),
    supabase
      .from("forecasts")
      .select("*")
      .eq("business_id", business.id)
      .eq("user_id", user.id)
      .order("created_at", { ascending: false })
      .limit(1),
  ]);

  const summaries = (summaryRows ?? []) as MonthlySummaryRow[];
  const latestForecast = (forecastRows?.[0] ?? null) as ForecastRecord | null;

  return (
    <main>
      <Container className="py-12 sm:py-16">
        <ForecastWorkspace
          businessId={business.id}
          businessName={business.name}
          currency={business.currency ?? "USD"}
          hasProcessedData={summaries.length > 0}
          summaries={summaries}
          initialForecast={latestForecast}
        />
      </Container>
    </main>
  );
}
