export type FileFormat = "csv" | "xlsx" | "xls" | "pdf";

export type UploadStatus =
  | "uploaded"
  | "awaiting_confirmation"
  | "confirmed"
  | "processing"
  | "processed"
  | "failed";

export type ColumnMapping = {
  date: string | null;
  amount: string | null;
  inflow: string | null;
  outflow: string | null;
  type: string | null;
  category: string | null;
  description: string | null;
  balance: string | null;
};

export type PreviewRow = {
  row_number: number;
  raw: Record<string, string | null>;
  normalized_date: string | null;
  normalized_amount: number | null;
  flow_type: "income" | "expense" | "unknown";
  category: string | null;
  description: string | null;
  balance: number | null;
  issues: string[];
};

export type DataQualityReport = {
  total_rows: number;
  valid_rows: number;
  missing_value_count: number;
  invalid_date_count: number;
  invalid_amount_count: number;
  duplicate_row_count: number;
  inconsistent_date_formats: boolean;
  detected_date_styles: string[];
  date_range_start: string | null;
  date_range_end: string | null;
  months_covered: number;
  exceeds_30_months: boolean;
  warnings: string[];
  can_confirm: boolean;
};

export type UploadedFileRecord = {
  id: string;
  business_id: string;
  user_id: string;
  original_filename: string;
  file_format: FileFormat;
  mime_type: string;
  file_size_bytes: number;
  storage_bucket: string;
  storage_path: string;
  status: UploadStatus;
  available_sheets: string[];
  selected_sheet: string | null;
  detected_columns: string[];
  column_mapping: ColumnMapping;
  data_quality_report: DataQualityReport;
  preview_rows: PreviewRow[];
  row_count: number;
  error_message: string | null;
  signed_url: string | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
};
