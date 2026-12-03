import { redirect } from "next/navigation";

import { createBusinessAction } from "@/app/(workspace)/workspace/actions";
import { BusinessForm } from "@/components/business/business-form";
import { WorkspaceBusinesses } from "@/components/business/workspace-businesses";
import { Container } from "@/components/layout/container";
import type { BusinessRecord } from "@/lib/business/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function WorkspacePage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const supabase = await createClient();
  const { data, error } = await supabase
    .from("businesses")
    .select(
      "id, user_id, name, industry, location, currency, business_size, reporting_frequency, created_at, updated_at",
    )
    .order("created_at", { ascending: true });

  const businesses = (data ?? []) as BusinessRecord[];

  return (
    <main>
      <Container className="py-16 sm:py-24">
        <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
          Workspace
        </p>
        <h1 className="mt-4 max-w-2xl font-serif text-4xl tracking-tight sm:text-5xl">
          {user.email ?? "Signed in"}
        </h1>
        <p className="mt-5 max-w-xl text-base leading-7 text-muted">
          Every business profile below belongs only to this account. Nothing is
          forecast until you bring your own financial records.
        </p>

        {error ? (
          <p
            className="mt-12 max-w-xl border-t border-line pt-8 text-sm leading-6 text-danger"
            role="alert"
          >
            The business list could not be read. Apply the Phase 1 migration in
            Supabase, then refresh. {error.message}
          </p>
        ) : businesses.length === 0 ? (
          <div className="mt-12 grid gap-12 border-t border-line pt-12 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
            <div>
              <h2 className="font-serif text-3xl tracking-tight">
                Create your first business profile
              </h2>
              <p className="mt-3 max-w-md text-sm leading-6 text-muted">
                Tell Foresight which currency and reporting cadence your books
                follow. You can add additional businesses anytime from this
                workspace.
              </p>
            </div>
            <div className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <BusinessForm
                action={createBusinessAction}
                submitLabel="Create business"
                pendingLabel="Creating business..."
              />
            </div>
          </div>
        ) : (
          <WorkspaceBusinesses businesses={businesses} />
        )}
      </Container>
    </main>
  );
}
