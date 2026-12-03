export type JobStatus = "queued" | "running" | "completed" | "failed";
export type Granularity = "daily_transactions" | "monthly_summary";

export type ProcessingJobRecord = {
  id: string;
  business_id: string;
  user_id: string;
  uploaded_file_id: string | null;
  job_type: "financial_processing" | "forecast_generation" | "full_pipeline";
  status: JobStatus;
  attempts: number;
  max_attempts: number;
  result_summary: {
    transactions_stored?: number;
    skipped_invalid_rows?: number;
    skipped_duplicate_rows?: number;
    months_reconstructed?: number;
    has_balance_data?: boolean;
    granularity?: Granularity;
  };
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type MonthlySummaryRow = {
  period_month: string;
  total_revenue: number;
  total_expenses: number;
  net_cash_flow: number;
  closing_cash_balance: number | null;
  transaction_count: number;
  income_count: number;
  expense_count: number;
  expense_breakdown: Record<string, number>;
  income_breakdown: Record<string, number>;
  has_balance_data: boolean;
  granularity: Granularity;
};
