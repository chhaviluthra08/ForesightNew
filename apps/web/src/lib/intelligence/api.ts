import { apiFetch } from "@/lib/api";

import type {
  ForecastRecord,
  IntelligenceReportRecord,
  ScenarioAssumptions,
  ScenarioRecord,
} from "./types";

export function generateForecast(
  businessId: string,
  token: string,
  horizonDays: 30 | 60 | 90 = 90,
): Promise<ForecastRecord> {
  return apiFetch<ForecastRecord>(
    `/api/v1/businesses/${businessId}/forecasts?horizon_days=${horizonDays}`,
    {
      token,
      method: "POST",
    },
  );
}

export function analyzeIntelligence(
  businessId: string,
  token: string,
): Promise<IntelligenceReportRecord> {
  return apiFetch<IntelligenceReportRecord>(
    `/api/v1/businesses/${businessId}/intelligence/analyze`,
    {
      token,
      method: "POST",
    },
  );
}

export function simulateScenario(
  businessId: string,
  payload: ScenarioAssumptions,
  token: string,
  horizonDays: 30 | 60 | 90 = 90,
): Promise<ScenarioRecord> {
  return apiFetch<ScenarioRecord>(
    `/api/v1/businesses/${businessId}/scenarios/simulate?horizon_days=${horizonDays}`,
    {
      token,
      method: "POST",
      body: payload,
    },
  );
}
