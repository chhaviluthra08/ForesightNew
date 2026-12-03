"use client";

import { ArrowRight, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { createBusinessAction } from "@/app/(workspace)/workspace/actions";
import { BusinessForm } from "@/components/business/business-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { BusinessRecord } from "@/lib/business/types";

export function WorkspaceBusinesses({
  businesses,
}: {
  businesses: BusinessRecord[];
}) {
  const [showCreateForm, setShowCreateForm] = useState(false);

  return (
    <div className="mt-12 space-y-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="font-serif text-2xl tracking-tight">Your businesses</h2>
          <p className="mt-1 text-sm text-muted">
            Select a business to review records, upload files, or configure its profile.
          </p>
        </div>
        {!showCreateForm ? (
          <Button
            type="button"
            variant="secondary"
            onClick={() => setShowCreateForm(true)}
          >
            <Plus className="h-4 w-4" />
            Add business
          </Button>
        ) : null}
      </div>

      {showCreateForm ? (
        <div className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <div className="mb-6">
            <h3 className="font-serif text-2xl tracking-tight">
              New business profile
            </h3>
            <p className="mt-1 text-sm text-muted">
              Financial uploads, forecasts, and risk alerts stay isolated to this business.
            </p>
          </div>
          <BusinessForm
            action={createBusinessAction}
            submitLabel="Create business"
            pendingLabel="Creating business..."
            onCancel={() => setShowCreateForm(false)}
          />
        </div>
      ) : null}

      <ul className="divide-y divide-line border-y border-line">
        {businesses.map((business) => (
          <li key={business.id}>
            <Link
              href={`/workspace/${business.id}`}
              className="group flex flex-col gap-3 py-6 transition-colors hover:bg-surface/70 sm:flex-row sm:items-center sm:justify-between sm:px-3"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="text-lg font-medium tracking-tight text-foreground">
                    {business.name}
                  </span>
                  {business.currency ? (
                    <Badge variant="accent">{business.currency}</Badge>
                  ) : null}
                  {business.reporting_frequency ? (
                    <Badge variant="neutral" className="capitalize">
                      {business.reporting_frequency}
                    </Badge>
                  ) : null}
                </div>
                <p className="mt-1.5 text-sm text-muted">
                  {[business.industry, business.location, business.business_size]
                    .filter(Boolean)
                    .join(" · ") || "Profile created"}
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 text-sm font-medium text-accent transition-transform group-hover:translate-x-0.5">
                Open workspace
                <ArrowRight className="h-4 w-4" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
