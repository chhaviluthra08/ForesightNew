"use client";

import {
  AlertTriangle,
  Lightbulb,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { analyzeIntelligence } from "@/lib/intelligence/api";
import type { IntelligenceReportRecord } from "@/lib/intelligence/types";
import { createClient } from "@/lib/supabase/client";

export function RiskRecommendationsWorkspace({
  businessId,
  businessName,
  hasProcessedData,
  initialReport,
}: {
  businessId: string;
  businessName: string;
  hasProcessedData: boolean;
  initialReport: IntelligenceReportRecord;
}) {
  const [report, setReport] = useState<IntelligenceReportRecord>(initialReport);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAnalyze() {
    setError(null);
    setRunning(true);
    try {
      const supabase = createClient();
      const { data, error: sessionErr } = await supabase.auth.getSession();
      if (sessionErr || !data.session?.access_token) {
        throw new Error("Session expired. Please sign in again.");
      }
      const next = await analyzeIntelligence(
        businessId,
        data.session.access_token,
      );
      setReport(next);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not run risk and recommendation analysis.",
      );
    } finally {
      setRunning(false);
    }
  }

  if (!hasProcessedData) {
    return (
      <section className="max-w-2xl rounded-lg border border-line bg-surface p-6 sm:p-8">
        <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
          Risk &amp; recommendations
        </p>
        <h2 className="mt-3 font-serif text-3xl tracking-tight">
          Process financial records first
        </h2>
        <p className="mt-4 text-sm leading-7 text-muted">
          Risk alerts and recommendations for {businessName} are computed
          strictly from verified ledger metrics and forecasts — never generic
          templates.
        </p>
        <div className="mt-6">
          <Button asChild>
            <Link href={`/workspace/${businessId}/upload`}>
              Go to data upload
            </Link>
          </Button>
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-10">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
            Risk intelligence &amp; guidance
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
            Identified risks &amp; evidence-backed actions
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-muted">
            Every alert includes its triggering rule and financial evidence.
            Recommendations are grounded strictly in calculated ledger figures.
          </p>
        </div>
        <Button type="button" disabled={running} onClick={() => void handleAnalyze()}>
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} />
          {running
            ? "Analyzing..."
            : report.risk_alerts.length > 0 || report.recommendations.length > 0
              ? "Refresh analysis"
              : "Analyze risks & advice"}
        </Button>
      </section>

      {error ? (
        <p
          className="rounded-md border border-danger/25 bg-danger/5 px-4 py-3 text-sm text-danger"
          role="alert"
        >
          {error}
        </p>
      ) : null}

      {report.executive_summary ? (
        <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-serif text-xl tracking-tight">
              Executive summary
            </h3>
            <Badge variant="neutral">
              {report.explanation_source === "gemini"
                ? "Narrative: Gemini (grounded in calculated JSON)"
                : "Narrative: Deterministic grounded summary"}
            </Badge>
          </div>
          <p className="mt-3 text-sm leading-7 text-foreground">
            {report.executive_summary}
          </p>
        </section>
      ) : null}

      <section className="space-y-5">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-5 w-5 text-accent" />
          <h3 className="font-serif text-2xl tracking-tight">
            Risk intelligence ({report.risk_alerts.length})
          </h3>
        </div>

        {report.risk_alerts.length === 0 ? (
          <div className="rounded-lg border border-line bg-surface p-6 text-sm text-muted">
            {report.analyzed_at
              ? "No financial risk thresholds were triggered on the processed data."
              : "Click 'Analyze risks & advice' to evaluate cash shortage, revenue, cost-spike, and seasonality rules."}
          </div>
        ) : (
          <div className="grid gap-4">
            {report.risk_alerts.map((alert, idx) => (
              <article
                key={`${alert.risk_type}-${idx}`}
                className="rounded-lg border border-line bg-surface p-6"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h4 className="font-serif text-xl tracking-tight text-foreground">
                        {alert.title}
                      </h4>
                      <Badge
                        variant={
                          alert.severity === "critical" ||
                          alert.severity === "high"
                            ? "lavender"
                            : "neutral"
                        }
                        className="uppercase"
                      >
                        {alert.severity}
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      Period: {alert.relevant_period}
                    </p>
                  </div>
                </div>

                <p className="mt-3 text-sm leading-6 text-foreground">
                  {alert.description}
                </p>

                <div className="mt-4 grid gap-4 border-t border-line pt-4 text-xs sm:grid-cols-2">
                  <div>
                    <p className="font-medium text-foreground">
                      Potential impact
                    </p>
                    <p className="mt-1 leading-5 text-muted">
                      {alert.potential_impact}
                    </p>
                  </div>
                  <div>
                    <p className="font-medium text-foreground">
                      Suggested action
                    </p>
                    <p className="mt-1 leading-5 text-muted">
                      {alert.suggested_action}
                    </p>
                  </div>
                </div>

                <details className="mt-4 border-t border-line pt-3 text-xs text-muted">
                  <summary className="cursor-pointer font-medium text-accent">
                    View rule logic &amp; financial evidence
                  </summary>
                  <p className="mt-2 leading-5">
                    <span className="font-medium text-foreground">Rule: </span>
                    {alert.rule_logic}
                  </p>
                  <pre className="mt-2 overflow-x-auto rounded bg-background p-3 text-[11px] text-foreground">
                    {JSON.stringify(alert.financial_evidence, null, 2)}
                  </pre>
                </details>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-5">
        <div className="flex items-center gap-2">
          <Lightbulb className="h-5 w-5 text-accent" />
          <h3 className="font-serif text-2xl tracking-tight">
            Actionable recommendations ({report.recommendations.length})
          </h3>
        </div>

        {report.recommendations.length === 0 ? (
          <div className="rounded-lg border border-line bg-surface p-6 text-sm text-muted">
            Run risk &amp; recommendation analysis to generate actions grounded
            in your business ledger.
          </div>
        ) : (
          <div className="grid gap-4">
            {report.recommendations.map((rec, idx) => (
              <article
                key={`${rec.title}-${idx}`}
                className="rounded-lg border border-line bg-surface p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-serif text-xl tracking-tight text-foreground">
                    {rec.title}
                  </h4>
                  <Badge
                    variant={rec.priority === "high" ? "accent" : "neutral"}
                    className="uppercase"
                  >
                    {rec.priority} priority
                  </Badge>
                </div>

                <p className="mt-3 text-sm leading-6 font-medium text-foreground">
                  {rec.action}
                </p>
                <p className="mt-2 text-sm leading-6 text-muted">
                  {rec.llm_explanation || rec.rationale}
                </p>

                <div className="mt-4 grid gap-4 border-t border-line pt-4 text-xs sm:grid-cols-2">
                  <div>
                    <p className="font-medium text-foreground">
                      Estimated impact
                    </p>
                    <p className="mt-1 leading-5 text-muted">
                      {rec.estimated_impact}
                    </p>
                  </div>
                  <div>
                    <p className="font-medium text-foreground">
                      Assumptions &amp; limitations
                    </p>
                    <p className="mt-1 leading-5 text-muted">
                      {rec.assumptions_and_limitations}
                    </p>
                  </div>
                </div>

                <details className="mt-4 border-t border-line pt-3 text-xs text-muted">
                  <summary className="cursor-pointer font-medium text-accent">
                    Supporting financial figures
                  </summary>
                  <pre className="mt-2 overflow-x-auto rounded bg-background p-3 text-[11px] text-foreground">
                    {JSON.stringify(rec.supporting_figures, null, 2)}
                  </pre>
                </details>
              </article>
            ))}
          </div>
        )}
      </section>

      <div className="flex items-start gap-2 rounded-md border border-line bg-surface px-4 py-3 text-xs text-muted">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <span>
          Foresight keeps all forecasts and numeric evidence strictly tied to
          calculated models; narrative explanations never alter calculated
          values.
        </span>
      </div>
    </div>
  );
}
