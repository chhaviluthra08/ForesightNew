import type { ReportingFrequency } from "./types.ts";

export type BusinessFormInput = {
  name: string;
  industry: string | null;
  location: string | null;
  currency: string;
  business_size: string | null;
  reporting_frequency: ReportingFrequency;
};

export type BusinessValidationResult =
  | { ok: true; data: BusinessFormInput }
  | { ok: false; fieldErrors: Record<string, string>; message: string };

const CURRENCY_RE = /^[A-Z]{3}$/;
const FREQUENCIES = new Set<ReportingFrequency>([
  "daily",
  "weekly",
  "monthly",
  "quarterly",
]);

function readOptional(value: FormDataEntryValue | null): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function validateBusinessFormData(
  formData: FormData,
): BusinessValidationResult {
  const fieldErrors: Record<string, string> = {};

  const rawName = typeof formData.get("name") === "string" ? String(formData.get("name")) : "";
  const name = rawName.trim();
  if (!name) {
    fieldErrors.name = "Enter a business name.";
  } else if (name.length > 120) {
    fieldErrors.name = "Business name must be 120 characters or fewer.";
  }

  const rawCurrency =
    typeof formData.get("currency") === "string"
      ? String(formData.get("currency")).trim().toUpperCase()
      : "";
  if (!CURRENCY_RE.test(rawCurrency)) {
    fieldErrors.currency = "Select a valid 3-letter ISO currency code.";
  }

  const rawFrequency =
    typeof formData.get("reporting_frequency") === "string"
      ? String(formData.get("reporting_frequency")).trim().toLowerCase()
      : "monthly";
  if (!FREQUENCIES.has(rawFrequency as ReportingFrequency)) {
    fieldErrors.reporting_frequency = "Select a supported reporting frequency.";
  }

  const industry = readOptional(formData.get("industry"));
  const location = readOptional(formData.get("location"));
  const business_size = readOptional(formData.get("business_size"));

  if (Object.keys(fieldErrors).length > 0) {
    return {
      ok: false,
      fieldErrors,
      message: "Check the highlighted fields before continuing.",
    };
  }

  return {
    ok: true,
    data: {
      name,
      industry,
      location,
      currency: rawCurrency,
      business_size,
      reporting_frequency: rawFrequency as ReportingFrequency,
    },
  };
}
