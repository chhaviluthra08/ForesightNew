import { notFound, redirect } from "next/navigation";

import { updateBusinessAction } from "@/app/(workspace)/workspace/actions";
import { BusinessForm } from "@/components/business/business-form";
import { DeleteBusinessSection } from "@/components/business/delete-business-section";
import { Container } from "@/components/layout/container";
import type { BusinessRecord } from "@/lib/business/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function BusinessSettingsPage({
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

  const boundUpdate = updateBusinessAction.bind(null, business.id);

  return (
    <main>
      <Container className="py-12 sm:py-16">
        <div className="max-w-3xl space-y-10">
          <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
            <h2 className="font-serif text-2xl tracking-tight">
              Business profile
            </h2>
            <p className="mt-2 mb-8 text-sm text-muted">
              Keep currency and reporting cadence accurate so uploaded records and
              forecasts align with how you close the books.
            </p>
            <BusinessForm
              action={boundUpdate}
              initial={business}
              submitLabel="Save changes"
              pendingLabel="Saving..."
            />
          </section>

          <DeleteBusinessSection
            businessId={business.id}
            businessName={business.name}
          />
        </div>
      </Container>
    </main>
  );
}
