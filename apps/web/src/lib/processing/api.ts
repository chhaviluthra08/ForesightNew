import { apiFetch } from "@/lib/api";

import type { ProcessingJobRecord } from "./types";

export function triggerFileProcessing(
  businessId: string,
  fileId: string,
  token: string,
): Promise<ProcessingJobRecord> {
  return apiFetch<ProcessingJobRecord>(
    `/api/v1/businesses/${businessId}/uploads/${fileId}/process`,
    {
      token,
      method: "POST",
    },
  );
}

export function getProcessingJob(
  businessId: string,
  jobId: string,
  token: string,
): Promise<ProcessingJobRecord> {
  return apiFetch<ProcessingJobRecord>(
    `/api/v1/businesses/${businessId}/jobs/${jobId}`,
    { token },
  );
}
