import { notFound, redirect } from "next/navigation";

import { SimulatorWorkspace } from "@/components/intelligence/simulator-workspace";
import { Container } from "@/components/layout/container";
import type { ScenarioRecord } from "@/lib/intelligence/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function BusinessSimulatorPage({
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

  const [{ data: forecastRows }, { data: scenarioRows }] = await Promise.all([
    supabase
      .from("forecasts")
      .select("id, status")
      .eq("business_id", business.id)
      .eq("user_id", user.id)
      .eq("status", "completed")
      .order("created_at", { ascending: false })
      .limit(1),
    supabase
      .from("scenario_runs")
      .select(
        "id, business_id, name, assumptions, baseline_summary, comparison_points, methodology_notes, created_at",
      )
      .eq("business_id", business.id)
      .eq("user_id", user.id)
      .order("created_at", { ascending: false })
      .limit(10),
  ]);

  return (
    <main>
      <Container className="py-12 sm:py-16">
        <SimulatorWorkspace
          businessId={business.id}
          businessName={business.name}
          currency={business.currency ?? "USD"}
          hasBaselineForecast={(forecastRows?.length ?? 0) > 0}
          initialScenarios={(scenarioRows ?? []) as ScenarioRecord[]}
        />
      </Container>
    </main>
  );
}
