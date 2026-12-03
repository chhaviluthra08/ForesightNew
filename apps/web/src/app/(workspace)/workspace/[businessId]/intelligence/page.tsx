import { notFound, redirect } from "next/navigation";

import { RiskRecommendationsWorkspace } from "@/components/intelligence/risk-recommendations-workspace";
import { Container } from "@/components/layout/container";
import type {
  IntelligenceReportRecord,
  RecommendationRecord,
  RiskAlertRecord,
} from "@/lib/intelligence/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function BusinessIntelligencePage({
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
    .select("id, name")
    .eq("id", businessId)
    .eq("user_id", user.id)
    .maybeSingle();

  if (!business) notFound();

  const [{ count: summaryCount }, { data: alertRows }, { data: recRows }] =
    await Promise.all([
      supabase
        .from("monthly_financial_summaries")
        .select("id", { count: "exact", head: true })
        .eq("business_id", business.id)
        .eq("user_id", user.id),
      supabase
        .from("risk_alerts")
        .select("*")
        .eq("business_id", business.id)
        .eq("user_id", user.id)
        .order("created_at", { ascending: false }),
      supabase
        .from("recommendations")
        .select("*")
        .eq("business_id", business.id)
        .eq("user_id", user.id)
        .order("created_at", { ascending: false }),
    ]);

  const recs = (recRows ?? []) as RecommendationRecord[];
  const initialReport: IntelligenceReportRecord = {
    business_id: business.id,
    risk_alerts: (alertRows ?? []) as RiskAlertRecord[],
    recommendations: recs,
    executive_summary: recs[0]?.executive_summary ?? null,
    explanation_source: recs[0]?.explanation_source ?? "deterministic",
    gemini_status: "ready",
    analyzed_at: recs[0]?.created_at ?? null,
  };

  return (
    <main>
      <Container className="py-12 sm:py-16">
        <RiskRecommendationsWorkspace
          businessId={business.id}
          businessName={business.name}
          hasProcessedData={(summaryCount ?? 0) > 0}
          initialReport={initialReport}
        />
      </Container>
    </main>
  );
}
