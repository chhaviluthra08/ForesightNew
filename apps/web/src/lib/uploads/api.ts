import { apiFetch } from "@/lib/api";
import { apiUrl } from "@/lib/env";

import type { ColumnMapping, UploadedFileRecord } from "./types";

export function listUploads(
  businessId: string,
  token: string,
): Promise<UploadedFileRecord[]> {
  return apiFetch<UploadedFileRecord[]>(
    `/api/v1/businesses/${businessId}/uploads`,
    { token },
  );
}

export async function uploadFinancialFile(
  businessId: string,
  file: File,
  token: string,
): Promise<UploadedFileRecord> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${apiUrl()}/api/v1/businesses/${businessId}/uploads`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      body: formData,
    },
  );

  if (!response.ok) {
    let detail = `Upload failed (${response.status}).`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // Keep status fallback
    }
    throw new Error(detail);
  }

  return response.json() as Promise<UploadedFileRecord>;
}

export function updateUploadMapping(
  businessId: string,
  fileId: string,
  payload: { selected_sheet: string | null; column_mapping: ColumnMapping },
  token: string,
): Promise<UploadedFileRecord> {
  return apiFetch<UploadedFileRecord>(
    `/api/v1/businesses/${businessId}/uploads/${fileId}/mapping`,
    {
      token,
      method: "PATCH",
      body: payload,
    },
  );
}

export function confirmUpload(
  businessId: string,
  fileId: string,
  token: string,
): Promise<UploadedFileRecord> {
  return apiFetch<UploadedFileRecord>(
    `/api/v1/businesses/${businessId}/uploads/${fileId}/confirm`,
    {
      token,
      method: "POST",
    },
  );
}

export function getUploadWithSignedUrl(
  businessId: string,
  fileId: string,
  token: string,
): Promise<UploadedFileRecord> {
  return apiFetch<UploadedFileRecord>(
    `/api/v1/businesses/${businessId}/uploads/${fileId}?signed_url=true`,
    { token },
  );
}

export function deleteUpload(
  businessId: string,
  fileId: string,
  token: string,
): Promise<void> {
  return apiFetch<void>(
    `/api/v1/businesses/${businessId}/uploads/${fileId}`,
    {
      token,
      method: "DELETE",
    },
  );
}
