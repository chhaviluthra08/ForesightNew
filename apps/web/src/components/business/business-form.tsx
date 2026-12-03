"use client";

import { useActionState } from "react";

import type { BusinessFormState } from "@/app/(workspace)/workspace/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import {
  BUSINESS_SIZE_OPTIONS,
  CURRENCY_OPTIONS,
  INDUSTRY_OPTIONS,
  REPORTING_FREQUENCY_OPTIONS,
  type BusinessRecord,
} from "@/lib/business/types";

type BusinessFormProps = {
  action: (
    prevState: BusinessFormState,
    formData: FormData,
  ) => Promise<BusinessFormState>;
  initial?: BusinessRecord;
  submitLabel: string;
  pendingLabel: string;
  onCancel?: () => void;
};

export function BusinessForm({
  action,
  initial,
  submitLabel,
  pendingLabel,
  onCancel,
}: BusinessFormProps) {
  const [state, formAction, isPending] = useActionState<
    BusinessFormState,
    FormData
  >(action, {});

  return (
    <form action={formAction} className="space-y-6">
      <div className="grid gap-6 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Label htmlFor="business-name">Business name</Label>
          <Input
            id="business-name"
            name="name"
            required
            maxLength={120}
            defaultValue={initial?.name ?? ""}
            placeholder="e.g. Northside Roasters"
            className="mt-2"
          />
          {state.fieldErrors?.name ? (
            <p className="mt-1.5 text-xs text-danger" role="alert">
              {state.fieldErrors.name}
            </p>
          ) : null}
        </div>

        <div>
          <Label htmlFor="business-industry">Industry</Label>
          <Select
            id="business-industry"
            name="industry"
            defaultValue={initial?.industry ?? ""}
            className="mt-2"
          >
            <option value="">Select industry</option>
            {INDUSTRY_OPTIONS.map((industry) => (
              <option key={industry} value={industry}>
                {industry}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <Label htmlFor="business-location">Business location</Label>
          <Input
            id="business-location"
            name="location"
            maxLength={120}
            defaultValue={initial?.location ?? ""}
            placeholder="e.g. Bengaluru, India"
            className="mt-2"
          />
        </div>

        <div>
          <Label htmlFor="business-currency">Reporting currency</Label>
          <Select
            id="business-currency"
            name="currency"
            required
            defaultValue={initial?.currency ?? "INR"}
            className="mt-2"
          >
            {CURRENCY_OPTIONS.map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </Select>
          {state.fieldErrors?.currency ? (
            <p className="mt-1.5 text-xs text-danger" role="alert">
              {state.fieldErrors.currency}
            </p>
          ) : null}
        </div>

        <div>
          <Label htmlFor="business-frequency">Reporting frequency</Label>
          <Select
            id="business-frequency"
            name="reporting_frequency"
            required
            defaultValue={initial?.reporting_frequency ?? "monthly"}
            className="mt-2"
          >
            {REPORTING_FREQUENCY_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
          {state.fieldErrors?.reporting_frequency ? (
            <p className="mt-1.5 text-xs text-danger" role="alert">
              {state.fieldErrors.reporting_frequency}
            </p>
          ) : null}
        </div>

        <div className="sm:col-span-2">
          <Label htmlFor="business-size">
            Business size <span className="font-normal text-muted">(optional)</span>
          </Label>
          <Select
            id="business-size"
            name="business_size"
            defaultValue={initial?.business_size ?? ""}
            className="mt-2"
          >
            <option value="">Prefer not to specify</option>
            {BUSINESS_SIZE_OPTIONS.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {state.error ? (
        <p className="text-sm leading-6 text-danger" role="alert">
          {state.error}
        </p>
      ) : null}

      {state.saved ? (
        <p className="text-sm leading-6 text-accent" role="status">
          Business profile updated.
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-3 pt-2">
        <Button type="submit" disabled={isPending}>
          {isPending ? pendingLabel : submitLabel}
        </Button>
        {onCancel ? (
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
    </form>
  );
}
