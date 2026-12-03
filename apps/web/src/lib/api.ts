import { apiUrl } from "@/lib/env";

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  environment: string;
};

export async function getApiHealth(): Promise<HealthResponse> {
  const response = await fetch(`${apiUrl()}/health`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Foresight API health check failed (${response.status}).`);
  }
  return response.json() as Promise<HealthResponse>;
}

export async function apiFetch<T>(
  path: string,
  options: {
    token: string;
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
  },
): Promise<T> {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${options.token}`,
  };
  let payload: BodyInit | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(options.body);
  }

  const response = await fetch(`${apiUrl()}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: payload,
    cache: "no-store",
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (errorBody?.detail) detail = errorBody.detail;
    } catch {
      // Keep status-based fallback message.
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}
