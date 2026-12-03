"use client";

import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Play,
  Trash2,
  UploadCloud,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { getProcessingJob, triggerFileProcessing } from "@/lib/processing/api";
import type { ProcessingJobRecord } from "@/lib/processing/types";
import { createClient } from "@/lib/supabase/client";
import {
  confirmUpload,
  deleteUpload,
  getUploadWithSignedUrl,
  updateUploadMapping,
  uploadFinancialFile,
} from "@/lib/uploads/api";
import type { ColumnMapping, UploadedFileRecord } from "@/lib/uploads/types";

const ACCEPTED_EXTENSIONS = ".csv,.xlsx,.xls,.pdf";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatMoney(amount: number | null, currency: string): string {
  if (amount === null) return "—";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

function statusLabel(status: UploadedFileRecord["status"]): string {
  switch (status) {
    case "awaiting_confirmation":
      return "Awaiting confirmation";
    case "confirmed":
      return "Confirmed";
    case "processing":
      return "Processing";
    case "processed":
      return "Processed";
    case "failed":
      return "Extraction failed";
    default:
      return "Uploaded";
  }
}

function UploadInspector({
  businessId,
  upload,
  currency,
  savingMapping,
  confirming,
  processingJob,
  startingProcess,
  onApplyMapping,
  onConfirm,
  onProcess,
}: {
  businessId: string;
  upload: UploadedFileRecord;
  currency: string;
  savingMapping: boolean;
  confirming: boolean;
  processingJob: ProcessingJobRecord | null;
  startingProcess: boolean;
  onApplyMapping: (
    sheet: string | null,
    mapping: ColumnMapping,
  ) => Promise<void>;
  onConfirm: () => Promise<void>;
  onProcess: () => Promise<void>;
}) {
  const [draftSheet, setDraftSheet] = useState<string | null>(
    upload.selected_sheet,
  );
  const [amountMode, setAmountMode] = useState<"single" | "split">(
    upload.column_mapping.inflow || upload.column_mapping.outflow
      ? "split"
      : "single",
  );
  const [draftMapping, setDraftMapping] = useState<ColumnMapping>(
    upload.column_mapping,
  );

  function submitMapping(nextSheet?: string | null) {
    const sanitized: ColumnMapping =
      amountMode === "single"
        ? { ...draftMapping, inflow: null, outflow: null }
        : { ...draftMapping, amount: null };
    return onApplyMapping(
      nextSheet !== undefined ? nextSheet : draftSheet,
      sanitized,
    );
  }

  return (
    <section className="space-y-8 rounded-lg border border-line bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
            Inspection & confirmation
          </p>
          <h3 className="mt-2 font-serif text-2xl tracking-tight">
            {upload.original_filename}
          </h3>
        </div>
        {upload.status !== "failed" ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant={
                upload.status === "confirmed" || upload.status === "processed"
                  ? "secondary"
                  : "primary"
              }
              disabled={
                confirming ||
                !upload.data_quality_report.can_confirm ||
                upload.status === "confirmed" ||
                upload.status === "processed"
              }
              onClick={() => void onConfirm()}
            >
              <CheckCircle2 className="h-4 w-4" />
              {upload.status === "confirmed" || upload.status === "processed"
                ? "Confirmed"
                : confirming
                  ? "Confirming..."
                  : "Confirm data"}
            </Button>

            {upload.status === "confirmed" || upload.status === "processed" ? (
              <Button
                type="button"
                disabled={
                  startingProcess ||
                  processingJob?.status === "queued" ||
                  processingJob?.status === "running"
                }
                onClick={() => void onProcess()}
              >
                <Play className="h-4 w-4" />
                {processingJob?.status === "queued" ||
                processingJob?.status === "running"
                  ? "Processing..."
                  : upload.status === "processed"
                    ? "Reprocess ledger"
                    : "Process into financial ledger"}
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>

      {processingJob ? (
        <div className="rounded-md border border-line bg-background/70 p-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Badge variant="accent" className="capitalize">
                Job: {processingJob.status}
              </Badge>
              <span className="text-xs text-muted">
                Attempt {processingJob.attempts} of {processingJob.max_attempts}
              </span>
            </div>
            {processingJob.status === "completed" ? (
              <Link
                href={`/workspace/${businessId}`}
                className="inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline"
              >
                View Financial Overview
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : null}
          </div>
          {processingJob.status === "completed" &&
          processingJob.result_summary ? (
            <p className="mt-2 text-xs leading-5 text-muted">
              Stored{" "}
              <span className="font-medium text-foreground">
                {processingJob.result_summary.transactions_stored ?? 0}
              </span>{" "}
              transaction(s) across{" "}
              <span className="font-medium text-foreground">
                {processingJob.result_summary.months_reconstructed ?? 0}
              </span>{" "}
              month(s). Skipped{" "}
              {processingJob.result_summary.skipped_duplicate_rows ?? 0}{" "}
              duplicate(s) and{" "}
              {processingJob.result_summary.skipped_invalid_rows ?? 0} invalid
              row(s).
            </p>
          ) : null}
          {processingJob.status === "failed" && processingJob.error_message ? (
            <p className="mt-2 text-xs text-danger">
              {processingJob.error_message}
            </p>
          ) : null}
        </div>
      ) : null}

      {upload.status === "failed" ? (
        <div className="rounded-md border border-danger/25 bg-danger/5 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-danger" />
            <div>
              <h4 className="font-medium text-foreground">
                Extraction failed — no rows were guessed or fabricated
              </h4>
              <p className="mt-1.5 text-sm leading-6 text-muted">
                {upload.error_message ??
                  "The uploaded document could not be parsed into structured financial rows."}
              </p>
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h4 className="font-serif text-xl tracking-tight">
                1. Column mapping
              </h4>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant={amountMode === "single" ? "primary" : "secondary"}
                  onClick={() => setAmountMode("single")}
                >
                  Single amount column
                </Button>
                <Button
                  type="button"
                  variant={amountMode === "split" ? "primary" : "secondary"}
                  onClick={() => setAmountMode("split")}
                >
                  Separate inflow / outflow
                </Button>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {upload.available_sheets.length > 1 ? (
                <div>
                  <Label htmlFor="map-sheet">Workbook sheet</Label>
                  <Select
                    id="map-sheet"
                    value={draftSheet ?? ""}
                    onChange={(e) => {
                      const next = e.target.value;
                      setDraftSheet(next);
                      void onApplyMapping(next, {
                        date: null,
                        amount: null,
                        inflow: null,
                        outflow: null,
                        type: null,
                        category: null,
                        description: null,
                        balance: null,
                      });
                    }}
                    className="mt-1.5"
                  >
                    {upload.available_sheets.map((sheet) => (
                      <option key={sheet} value={sheet}>
                        {sheet}
                      </option>
                    ))}
                  </Select>
                </div>
              ) : null}

              <div>
                <Label htmlFor="map-date">Date column (required)</Label>
                <Select
                  id="map-date"
                  value={draftMapping.date ?? ""}
                  onChange={(e) =>
                    setDraftMapping((m) => ({
                      ...m,
                      date: e.target.value || null,
                    }))
                  }
                  className="mt-1.5"
                >
                  <option value="">Not mapped</option>
                  {upload.detected_columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </Select>
              </div>

              {amountMode === "single" ? (
                <div>
                  <Label htmlFor="map-amount">Amount column (required)</Label>
                  <Select
                    id="map-amount"
                    value={draftMapping.amount ?? ""}
                    onChange={(e) =>
                      setDraftMapping((m) => ({
                        ...m,
                        amount: e.target.value || null,
                      }))
                    }
                    className="mt-1.5"
                  >
                    <option value="">Not mapped</option>
                    {upload.detected_columns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </Select>
                </div>
              ) : (
                <>
                  <div>
                    <Label htmlFor="map-inflow">Inflow / Credit column</Label>
                    <Select
                      id="map-inflow"
                      value={draftMapping.inflow ?? ""}
                      onChange={(e) =>
                        setDraftMapping((m) => ({
                          ...m,
                          inflow: e.target.value || null,
                        }))
                      }
                      className="mt-1.5"
                    >
                      <option value="">Not mapped</option>
                      {upload.detected_columns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label htmlFor="map-outflow">Outflow / Debit column</Label>
                    <Select
                      id="map-outflow"
                      value={draftMapping.outflow ?? ""}
                      onChange={(e) =>
                        setDraftMapping((m) => ({
                          ...m,
                          outflow: e.target.value || null,
                        }))
                      }
                      className="mt-1.5"
                    >
                      <option value="">Not mapped</option>
                      {upload.detected_columns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </Select>
                  </div>
                </>
              )}

              {amountMode === "single" ? (
                <div>
                  <Label htmlFor="map-type">Type (Income / Expense)</Label>
                  <Select
                    id="map-type"
                    value={draftMapping.type ?? ""}
                    onChange={(e) =>
                      setDraftMapping((m) => ({
                        ...m,
                        type: e.target.value || null,
                      }))
                    }
                    className="mt-1.5"
                  >
                    <option value="">Infer from sign / Cr-Dr</option>
                    {upload.detected_columns.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </Select>
                </div>
              ) : null}

              <div>
                <Label htmlFor="map-category">Category (optional)</Label>
                <Select
                  id="map-category"
                  value={draftMapping.category ?? ""}
                  onChange={(e) =>
                    setDraftMapping((m) => ({
                      ...m,
                      category: e.target.value || null,
                    }))
                  }
                  className="mt-1.5"
                >
                  <option value="">None</option>
                  {upload.detected_columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </Select>
              </div>

              <div>
                <Label htmlFor="map-description">Description (optional)</Label>
                <Select
                  id="map-description"
                  value={draftMapping.description ?? ""}
                  onChange={(e) =>
                    setDraftMapping((m) => ({
                      ...m,
                      description: e.target.value || null,
                    }))
                  }
                  className="mt-1.5"
                >
                  <option value="">None</option>
                  {upload.detected_columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </Select>
              </div>

              <div>
                <Label htmlFor="map-balance">Closing balance (optional)</Label>
                <Select
                  id="map-balance"
                  value={draftMapping.balance ?? ""}
                  onChange={(e) =>
                    setDraftMapping((m) => ({
                      ...m,
                      balance: e.target.value || null,
                    }))
                  }
                  className="mt-1.5"
                >
                  <option value="">None</option>
                  {upload.detected_columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div>
              <Button
                type="button"
                variant="secondary"
                disabled={savingMapping}
                onClick={() => void submitMapping()}
              >
                {savingMapping
                  ? "Refreshing preview..."
                  : "Apply mapping & refresh preview"}
              </Button>
            </div>
          </div>

          <div className="space-y-4 border-t border-line pt-6">
            <h4 className="font-serif text-xl tracking-tight">
              2. Data quality report
            </h4>
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              {[
                {
                  label: "Total rows",
                  value: upload.data_quality_report.total_rows,
                },
                {
                  label: "Valid rows",
                  value: upload.data_quality_report.valid_rows,
                },
                {
                  label: "Missing values",
                  value: upload.data_quality_report.missing_value_count,
                },
                {
                  label: "Invalid dates",
                  value: upload.data_quality_report.invalid_date_count,
                },
                {
                  label: "Invalid amounts",
                  value: upload.data_quality_report.invalid_amount_count,
                },
                {
                  label: "Duplicates",
                  value: upload.data_quality_report.duplicate_row_count,
                },
              ].map((metric) => (
                <div
                  key={metric.label}
                  className="rounded-md border border-line bg-background/70 px-4 py-3"
                >
                  <dt className="text-xs text-muted">{metric.label}</dt>
                  <dd className="mt-1 font-serif text-2xl text-foreground">
                    {metric.value}
                  </dd>
                </div>
              ))}
            </dl>

            {upload.data_quality_report.date_range_start ? (
              <p className="text-xs text-muted">
                Date span:{" "}
                <span className="font-medium text-foreground">
                  {upload.data_quality_report.date_range_start}
                </span>{" "}
                to{" "}
                <span className="font-medium text-foreground">
                  {upload.data_quality_report.date_range_end}
                </span>{" "}
                ({upload.data_quality_report.months_covered} month(s))
              </p>
            ) : null}

            {upload.data_quality_report.warnings.length > 0 ? (
              <ul className="space-y-2 rounded-md border border-line bg-background/70 p-4 text-sm text-muted">
                {upload.data_quality_report.warnings.map((warning) => (
                  <li key={warning} className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    <span>{warning}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>

          <div className="space-y-4 border-t border-line pt-6">
            <div className="flex items-baseline justify-between gap-4">
              <h4 className="font-serif text-xl tracking-tight">
                3. Extracted preview
              </h4>
              <span className="text-xs text-muted">
                Showing first {upload.preview_rows.length} of {upload.row_count}{" "}
                row(s)
              </span>
            </div>

            <div className="overflow-x-auto rounded-md border border-line">
              <table className="min-w-full divide-y divide-line text-left text-sm">
                <thead className="bg-background/80 text-xs uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-3">#</th>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Flow</th>
                    <th className="px-4 py-3 text-right">Amount</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Description</th>
                    <th className="px-4 py-3">Issues</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line bg-surface">
                  {upload.preview_rows.map((row) => (
                    <tr key={row.row_number}>
                      <td className="px-4 py-2.5 text-xs text-muted">
                        {row.row_number}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5">
                        {row.normalized_date ?? "—"}
                      </td>
                      <td className="px-4 py-2.5 capitalize">
                        {row.flow_type}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right font-medium">
                        {formatMoney(row.normalized_amount, currency)}
                      </td>
                      <td className="px-4 py-2.5 text-muted">
                        {row.category ?? "—"}
                      </td>
                      <td className="max-w-xs truncate px-4 py-2.5 text-muted">
                        {row.description ?? "—"}
                      </td>
                      <td className="px-4 py-2.5 text-xs text-danger">
                        {row.issues.length > 0 ? row.issues.join("; ") : "OK"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

export function UploadWorkspace({
  businessId,
  businessName,
  currency,
  initialUploads,
}: {
  businessId: string;
  businessName: string;
  currency: string;
  initialUploads: UploadedFileRecord[];
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploads, setUploads] = useState<UploadedFileRecord[]>(initialUploads);
  const [selectedId, setSelectedId] = useState<string | null>(
    initialUploads[0]?.id ?? null,
  );
  const [uploading, setUploading] = useState(false);
  const [savingMapping, setSavingMapping] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [startingProcess, setStartingProcess] = useState(false);
  const [processingJob, setProcessingJob] = useState<ProcessingJobRecord | null>(
    null,
  );
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const activeUpload = useMemo(
    () => uploads.find((u) => u.id === selectedId) ?? uploads[0] ?? null,
    [uploads, selectedId],
  );

  async function getAccessToken(): Promise<string> {
    const supabase = createClient();
    const { data, error: sessionError } = await supabase.auth.getSession();
    if (sessionError || !data.session?.access_token) {
      throw new Error("Your session expired. Sign in again to continue.");
    }
    return data.session.access_token;
  }

  async function handleFileSelected(file: File | undefined) {
    if (!file) return;
    setError(null);
    setNotice(null);
    setUploading(true);
    try {
      const token = await getAccessToken();
      const created = await uploadFinancialFile(businessId, file, token);
      setUploads((prev) => [created, ...prev]);
      setSelectedId(created.id);
      if (created.status === "failed") {
        setError(
          created.error_message ??
            "File was preserved in storage, but tabular financial rows could not be extracted.",
        );
      } else {
        setNotice(
          `Extracted ${created.row_count} row(s) from ${created.original_filename}. Review the mapping and preview below before confirming.`,
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleApplyMapping(
    selectedSheet: string | null,
    mapping: ColumnMapping,
  ) {
    if (!activeUpload) return;
    setError(null);
    setNotice(null);
    setSavingMapping(true);
    try {
      const token = await getAccessToken();
      const updated = await updateUploadMapping(
        businessId,
        activeUpload.id,
        {
          selected_sheet: selectedSheet,
          column_mapping: mapping,
        },
        token,
      );
      setUploads((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item)),
      );
      setNotice("Column mapping applied and preview updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update mapping.");
    } finally {
      setSavingMapping(false);
    }
  }

  async function handleConfirm() {
    if (!activeUpload) return;
    setError(null);
    setNotice(null);
    setConfirming(true);
    try {
      const token = await getAccessToken();
      const confirmed = await confirmUpload(businessId, activeUpload.id, token);
      setUploads((prev) =>
        prev.map((item) => (item.id === confirmed.id ? confirmed : item)),
      );
      setNotice(
        "Data confirmed. Click 'Process into financial ledger' to normalize transactions and reconstruct monthly cash flow.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not confirm upload.");
    } finally {
      setConfirming(false);
    }
  }

  async function handleProcess() {
    if (!activeUpload) return;
    setError(null);
    setNotice(null);
    setStartingProcess(true);
    try {
      const token = await getAccessToken();
      let job = await triggerFileProcessing(businessId, activeUpload.id, token);
      setProcessingJob(job);

      for (let i = 0; i < 30; i += 1) {
        if (job.status === "completed" || job.status === "failed") break;
        await new Promise((resolve) => setTimeout(resolve, 800));
        job = await getProcessingJob(businessId, job.id, token);
        setProcessingJob(job);
      }

      if (job.status === "completed") {
        setUploads((prev) =>
          prev.map((item) =>
            item.id === activeUpload.id
              ? { ...item, status: "processed" }
              : item,
          ),
        );
        setNotice(
          "Financial ledger updated. You can now open Overview to inspect historical cash flow and category breakdowns.",
        );
      } else if (job.status === "failed") {
        setError(job.error_message ?? "Financial processing failed.");
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not start processing job.",
      );
    } finally {
      setStartingProcess(false);
    }
  }

  async function handleDownloadOriginal(fileId: string) {
    setError(null);
    try {
      const token = await getAccessToken();
      const record = await getUploadWithSignedUrl(businessId, fileId, token);
      if (record.signed_url) {
        window.open(record.signed_url, "_blank", "noopener,noreferrer");
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not open original file.",
      );
    }
  }

  async function handleDelete(fileId: string) {
    setError(null);
    setNotice(null);
    try {
      const token = await getAccessToken();
      await deleteUpload(businessId, fileId, token);
      setUploads((prev) => {
        const next = prev.filter((item) => item.id !== fileId);
        if (selectedId === fileId) {
          setSelectedId(next[0]?.id ?? null);
        }
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove file.");
    }
  }

  return (
    <div className="space-y-10">
      <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
        <div>
          <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
            Financial data upload
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight">
            Bring records for {businessName}
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Upload Excel (`.xlsx`, `.xls`), CSV (`.csv`), or PDF (`.pdf`)
            exports covering up to 30 months. Foresight keeps the original file
            in private storage and asks you to verify detected columns before
            running any calculations.
          </p>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            void handleFileSelected(e.dataTransfer.files?.[0]);
          }}
          className={`mt-6 flex flex-col items-center justify-center rounded-lg border border-dashed px-6 py-10 text-center transition-colors ${
            dragActive
              ? "border-accent bg-blue-soft/35"
              : "border-line bg-background/60"
          }`}
        >
          <UploadCloud className="h-8 w-8 text-accent" />
          <p className="mt-3 text-sm font-medium text-foreground">
            {uploading
              ? "Uploading and inspecting financial tables..."
              : "Drop a spreadsheet or financial PDF here, or browse from disk"}
          </p>
          <p className="mt-1 text-xs text-muted">
            Supported: .xlsx, .xls, .csv, .pdf · Max 20 MB · Up to 30 months
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_EXTENSIONS}
            className="hidden"
            onChange={(e) => void handleFileSelected(e.target.files?.[0])}
          />
          <Button
            type="button"
            variant="secondary"
            disabled={uploading}
            className="mt-5"
            onClick={() => fileInputRef.current?.click()}
          >
            {uploading ? "Processing file..." : "Choose file"}
          </Button>
        </div>

        {error ? (
          <p
            className="mt-4 rounded-md border border-danger/25 bg-danger/5 px-4 py-3 text-sm text-danger"
            role="alert"
          >
            {error}
          </p>
        ) : null}

        {notice ? (
          <p
            className="mt-4 rounded-md border border-accent/25 bg-blue-soft/35 px-4 py-3 text-sm text-foreground"
            role="status"
          >
            {notice}
          </p>
        ) : null}
      </section>

      {uploads.length > 0 ? (
        <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <h3 className="font-serif text-2xl tracking-tight">Uploaded files</h3>
          <ul className="mt-4 divide-y divide-line border-t border-line">
            {uploads.map((item) => {
              const isSelected = activeUpload?.id === item.id;
              return (
                <li
                  key={item.id}
                  className={`flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between ${
                    isSelected ? "bg-background/55 px-3 -mx-3 rounded-md" : ""
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedId(item.id)}
                    className="flex items-start gap-3 text-left"
                  >
                    {item.file_format === "pdf" ? (
                      <FileText className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
                    ) : (
                      <FileSpreadsheet className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
                    )}
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-foreground">
                          {item.original_filename}
                        </span>
                        <Badge variant="neutral" className="uppercase">
                          {item.file_format}
                        </Badge>
                        <Badge
                          variant={
                            item.status === "confirmed" ||
                            item.status === "processed"
                              ? "accent"
                              : item.status === "failed"
                                ? "neutral"
                                : "lavender"
                          }
                        >
                          {statusLabel(item.status)}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs text-muted">
                        {formatBytes(item.file_size_bytes)} · {item.row_count}{" "}
                        row(s)
                      </p>
                    </div>
                  </button>

                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => void handleDownloadOriginal(item.id)}
                      title="Download original file"
                    >
                      <Download className="h-4 w-4" />
                      Original
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => void handleDelete(item.id)}
                      className="text-danger hover:text-danger"
                      title="Delete uploaded file"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {activeUpload ? (
        <UploadInspector
          key={`${activeUpload.id}:${activeUpload.updated_at}`}
          businessId={businessId}
          upload={activeUpload}
          currency={currency}
          savingMapping={savingMapping}
          confirming={confirming}
          processingJob={
            processingJob?.uploaded_file_id === activeUpload.id
              ? processingJob
              : null
          }
          startingProcess={startingProcess}
          onApplyMapping={handleApplyMapping}
          onConfirm={handleConfirm}
          onProcess={handleProcess}
        />
      ) : null}
    </div>
  );
}
