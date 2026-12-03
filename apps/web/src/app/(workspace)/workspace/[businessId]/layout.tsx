import { ChevronLeft } from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import type { ReactNode } from "react";

import { BusinessNav } from "@/components/business/business-nav";
import { Container } from "@/components/layout/container";
import { Badge } from "@/components/ui/badge";
import type { BusinessRecord } from "@/lib/business/types";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export default async function BusinessLayout({
  children,
  params,
}: {
  children: ReactNode;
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

  if (!data) {
    notFound();
  }

  const business = data as BusinessRecord;

  return (
    <div>
      <div className="border-b border-line bg-surface/80">
        <Container className="pt-5">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4">
            <div className="flex flex-wrap items-center gap-3">
              <Link
                href="/workspace"
                className="inline-flex items-center gap-1 text-xs font-medium tracking-wide text-muted transition-colors hover:text-foreground"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Businesses
              </Link>
              <span className="text-line">/</span>
              <h1 className="font-serif text-2xl tracking-tight text-foreground">
                {business.name}
              </h1>
              {business.currency ? (
                <Badge variant="accent">{business.currency}</Badge>
              ) : null}
              {business.reporting_frequency ? (
                <Badge variant="neutral" className="capitalize">
                  {business.reporting_frequency}
                </Badge>
              ) : null}
            </div>
          </div>
          <BusinessNav businessId={business.id} />
        </Container>
      </div>
      {children}
    </div>
  );
}
