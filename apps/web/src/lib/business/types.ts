export type ReportingFrequency = "daily" | "weekly" | "monthly" | "quarterly";

export type BusinessRecord = {
  id: string;
  user_id: string;
  name: string;
  industry: string | null;
  location: string | null;
  currency: string | null;
  business_size: string | null;
  reporting_frequency: string | null;
  created_at: string;
  updated_at: string;
};

export const INDUSTRY_OPTIONS = [
  "Retail & E-commerce",
  "Food & Hospitality",
  "Professional Services",
  "Manufacturing & Wholesale",
  "Healthcare & Clinics",
  "Technology & SaaS",
  "Construction & Trades",
  "Logistics & Transport",
  "Other",
] as const;

export const CURRENCY_OPTIONS = [
  { code: "INR", label: "INR · Indian Rupee" },
  { code: "USD", label: "USD · US Dollar" },
  { code: "EUR", label: "EUR · Euro" },
  { code: "GBP", label: "GBP · British Pound" },
  { code: "AED", label: "AED · UAE Dirham" },
  { code: "SGD", label: "SGD · Singapore Dollar" },
  { code: "CAD", label: "CAD · Canadian Dollar" },
  { code: "AUD", label: "AUD · Australian Dollar" },
] as const;

export const BUSINESS_SIZE_OPTIONS = [
  "Solo / Micro (1-10)",
  "Small (11-50)",
  "Medium (51-250)",
] as const;

export const REPORTING_FREQUENCY_OPTIONS: {
  value: ReportingFrequency;
  label: string;
}[] = [
  { value: "monthly", label: "Monthly" },
  { value: "weekly", label: "Weekly" },
  { value: "quarterly", label: "Quarterly" },
  { value: "daily", label: "Daily / Continuous" },
];
