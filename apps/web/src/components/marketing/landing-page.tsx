import {
  Activity,
  ArrowRight,
  BarChart3,
  FileSpreadsheet,
  Lightbulb,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import Link from "next/link";

import { Container } from "@/components/layout/container";
import { HeroVisual } from "@/components/marketing/hero-visual";
import { Reveal } from "@/components/motion/reveal";
import { Button } from "@/components/ui/button";

const howItWorksSteps = [
  {
    step: "01",
    title: "Upload financial records",
    body: "Bring Excel workbooks, CSV exports, or financial PDFs covering up to 30 months. Foresight inspects columns, flags missing or duplicate entries, and preserves your original file securely.",
  },
  {
    step: "02",
    title: "Analyze historical patterns",
    body: "Transactions are normalized chronologically with inflows and outflows kept strictly separate from accounting profit, surfacing category trends and missing calendar periods.",
  },
  {
    step: "03",
    title: "Forecast future performance",
    body: "Time-series models are compared via chronological expanding-window backtesting before generating 30, 60, and 90-day projections with uncertainty bounds.",
  },
  {
    step: "04",
    title: "Receive actionable recommendations",
    body: "Rule-documented risk alerts identify potential cash shortages or cost spikes alongside prioritized, evidence-backed steps you can test in the scenario simulator.",
  },
];

const features = [
  {
    icon: BarChart3,
    title: "Financial forecasting",
    body: "Projects revenue, expenses, net cash flow, and cash balance (where opening balances exist) over 30, 60, and 90-day horizons at daily or monthly granularity.",
  },
  {
    icon: ShieldAlert,
    title: "Cash-flow risk detection",
    body: "Flags projected cash shortfalls, tightening liquidity runway, declining inflows, expense anomalies, and seasonal swings with the exact rule and evidence attached.",
  },
  {
    icon: FileSpreadsheet,
    title: "Business intelligence",
    body: "Transforms raw, inconsistent spreadsheets into clean monthly ledgers and category breakdowns while withholding any metric your uploaded data cannot support.",
  },
  {
    icon: SlidersHorizontal,
    title: "Scenario simulation",
    body: "Model revenue shifts, cost increases, delayed customer collections, or rescheduled supplier payments by recalculating projections from modified underlying inputs.",
  },
  {
    icon: Lightbulb,
    title: "Explainable recommendations",
    body: "Every action lists why it was triggered, the supporting financial figures, SHAP model drivers where applicable, and clear assumptions and limitations.",
  },
];

export function LandingPage() {
  return (
    <main className="overflow-x-clip">
      {/* Hero */}
      <section className="hero-wash border-b border-line">
        <Container className="grid grid-cols-1 items-center gap-12 py-14 sm:py-20 lg:grid-cols-[minmax(0,1.02fr)_minmax(0,0.98fr)] lg:gap-16 lg:py-24">
          <Reveal className="min-w-0">
            <div className="inline-flex items-center gap-2 rounded-full border border-line bg-surface/90 px-3.5 py-1.5 text-xs font-medium tracking-wide text-accent shadow-2xs">
              <Sparkles className="h-3.5 w-3.5" />
              <span>AI Financial Intelligence</span>
            </div>

            <h1 className="mt-6 font-serif text-4xl leading-[1.06] tracking-tight text-foreground sm:mt-7 sm:text-6xl lg:text-[4.15rem]">
              Know what&apos;s coming.
              <span className="mt-1.5 block text-foreground/75">
                Stay ahead of it.
              </span>
            </h1>

            <p className="mt-6 max-w-xl text-base leading-7 text-muted sm:text-lg sm:leading-8">
              Foresight analyzes your business&apos;s historical financial
              records, selects the strongest forecasting model through backtesting,
              and warns you before a cash shortage arrives.
            </p>

            <div className="mt-9 flex flex-col gap-3 sm:flex-row sm:items-center">
              <Button asChild size="lg">
                <Link href="/login">
                  Get Started
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg">
                <Link href="/#features">Explore Features</Link>
              </Button>
            </div>

            <div className="mt-10 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line/80 pt-6 text-xs text-muted">
              <span>Excel, CSV &amp; PDF ingestion</span>
              <span aria-hidden="true" className="hidden text-line sm:inline">
                •
              </span>
              <span>30 / 60 / 90-day horizons</span>
              <span aria-hidden="true" className="hidden text-line sm:inline">
                •
              </span>
              <span>Private Google-authenticated workspaces</span>
            </div>
          </Reveal>

          <Reveal delay={0.1} className="min-w-0">
            <HeroVisual />
          </Reveal>
        </Container>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="border-b border-line bg-surface">
        <Container className="py-20 sm:py-24 lg:py-28">
          <Reveal>
            <div className="max-w-2xl">
              <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
                How it works
              </p>
              <h2 className="mt-3 font-serif text-3xl tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                From your existing spreadsheets to a forecast you can verify.
              </h2>
              <p className="mt-4 text-base leading-7 text-muted">
                Four transparent stages turn raw bookkeeping exports into
                defensible projections without locking you into a rigid template.
              </p>
            </div>
          </Reveal>

          <div className="mt-14 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {howItWorksSteps.map((item, idx) => (
              <Reveal key={item.step} delay={idx * 0.06}>
                <div className="flex h-full flex-col justify-between rounded-xl border border-line bg-background/60 p-6 transition-colors hover:bg-background">
                  <div>
                    <span className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-line bg-surface font-serif text-sm text-accent">
                      {item.step}
                    </span>
                    <h3 className="mt-5 text-lg font-medium tracking-tight text-foreground">
                      {item.title}
                    </h3>
                    <p className="mt-3 text-sm leading-6 text-muted">
                      {item.body}
                    </p>
                  </div>
                </div>
              </Reveal>
            ))}
          </div>
        </Container>
      </section>

      {/* Features */}
      <section id="features" className="border-b border-line bg-background">
        <Container className="py-20 sm:py-24 lg:py-28">
          <Reveal>
            <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
              <div className="max-w-2xl">
                <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
                  Features
                </p>
                <h2 className="mt-3 font-serif text-3xl tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                  Built for cash-flow clarity, not generic charts.
                </h2>
              </div>
              <p className="max-w-md text-sm leading-6 text-muted">
                Every number is traced to uploaded records, backtested errors, and
                explicitly documented rules.
              </p>
            </div>
          </Reveal>

          <div className="mt-14 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {features.map((feature, idx) => {
              const Icon = feature.icon;
              return (
                <Reveal key={feature.title} delay={idx * 0.05}>
                  <article className="h-full rounded-xl border border-line bg-surface p-7 shadow-[0_14px_32px_-28px_rgba(18,26,43,0.45)]">
                    <div className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-line bg-gradient-to-br from-blue-soft/75 to-lavender/75 text-foreground">
                      <Icon className="h-5 w-5 text-accent" />
                    </div>
                    <h3 className="mt-5 text-lg font-medium tracking-tight text-foreground">
                      {feature.title}
                    </h3>
                    <p className="mt-2.5 text-sm leading-6 text-muted">
                      {feature.body}
                    </p>
                  </article>
                </Reveal>
              );
            })}

            <Reveal delay={0.25}>
              <article className="flex h-full flex-col justify-between rounded-xl border border-line bg-gradient-to-br from-[#eef3fb] via-[#f4f1fc] to-surface p-7">
                <div>
                  <div className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-line bg-surface text-accent">
                    <Activity className="h-5 w-5" />
                  </div>
                  <h3 className="mt-5 text-lg font-medium tracking-tight text-foreground">
                    Honest data boundaries
                  </h3>
                  <p className="mt-2.5 text-sm leading-6 text-muted">
                    If history is too short or a PDF cannot be parsed, Foresight
                    reports the limitation directly instead of fabricating
                    projections.
                  </p>
                </div>
                <div className="mt-6">
                  <Link
                    href="/login"
                    className="inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline"
                  >
                    Start your workspace
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              </article>
            </Reveal>
          </div>
        </Container>
      </section>

      {/* About */}
      <section id="about" className="border-b border-line bg-surface">
        <Container className="grid grid-cols-1 gap-12 py-20 sm:py-24 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:py-28">
          <Reveal>
            <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
              About Foresight
            </p>
            <h2 className="mt-3 font-serif text-3xl tracking-tight text-foreground sm:text-4xl">
              Financial discipline for owners running without a dedicated
              finance team.
            </h2>
          </Reveal>

          <Reveal delay={0.08}>
            <div className="space-y-5 text-base leading-7 text-muted">
              <p>
                Small and medium-sized businesses rarely fail from a lack of
                effort — they run into trouble when cash timing slips faster than
                a spreadsheet catches it. Profit on paper does not pay Friday&apos;s
                invoices if customer collections lag behind supplier outlays.
              </p>
              <p>
                Foresight pairs statistical and machine-learning forecasting with
                transparent risk rules and grounded natural-language explanations,
                keeping each business isolated in its own authenticated
                workspace.
              </p>
            </div>
          </Reveal>
        </Container>
      </section>

      {/* Final CTA */}
      <section className="bg-background py-16 sm:py-24">
        <Container>
          <Reveal>
            <div className="cta-wash rounded-2xl border border-line px-6 py-12 shadow-[0_24px_60px_-42px_rgba(18,26,43,0.45)] sm:px-12 sm:py-16">
              <div className="flex flex-col items-start justify-between gap-8 lg:flex-row lg:items-center">
                <div className="max-w-2xl">
                  <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
                    Private workspace
                  </p>
                  <h2 className="mt-3 font-serif text-3xl tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                    See your next 90 days clearly.
                  </h2>
                  <p className="mt-4 text-base leading-7 text-muted">
                    Sign in with Google, add your business profile, and bring your
                    existing spreadsheets or financial PDFs.
                  </p>
                </div>
                <div className="flex flex-wrap gap-3">
                  <Button asChild size="lg">
                    <Link href="/login">
                      Get Started
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </Button>
                  <Button asChild variant="secondary" size="lg">
                    <Link href="/login">Sign in</Link>
                  </Button>
                </div>
              </div>
            </div>
          </Reveal>
        </Container>
      </section>
    </main>
  );
}
