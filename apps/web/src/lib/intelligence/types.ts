export type ForecastStatus = "completed" | "insufficient_data" | "failed";
export type ForecastGranularity = "daily" | "monthly";
export type IntervalType = "statistical" | "heuristic";

export type BacktestMetricRow = {
  model_name: string;
  display_name: string;
  eligible: boolean;
  ineligible_reason: string | null;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  forecast_bias: number | null;
  validation_points: number;
  selected: boolean;
};

export type ForecastPoint = {
  period_label: string;
  period_date: string;
  revenue: number;
  revenue_lower: number;
  revenue_upper: number;
  expenses: number;
  expenses_lower: number;
  expenses_upper: number;
  net_cash_flow: number;
  net_cash_flow_lower: number;
  net_cash_flow_upper: number;
  cash_balance: number | null;
  cash_balance_lower: number | null;
  cash_balance_upper: number | null;
  interval_type: IntervalType;
};

export type HorizonSummary = {
  horizon_days: number;
  projected_revenue: number;
  projected_expenses: number;
  projected_net_cash_flow: number;
  projected_ending_cash_balance: number | null;
  cash_shortage_projected: boolean;
  interval_type: IntervalType;
};

export type ShapFeatureAttribution = {
  target: "revenue" | "expenses";
  model_name: string;
  feature: string;
  feature_value: number;
  shap_value: number;
  direction: "increases" | "decreases";
};

export type ForecastRecord = {
  id: string;
  business_id: string;
  user_id: string;
  status: ForecastStatus;
  granularity: ForecastGranularity;
  horizon_days: number;
  selected_models: Record<string, string>;
  backtest_metrics: Record<string, BacktestMetricRow[]>;
  forecast_points: ForecastPoint[];
  horizon_summaries: Record<string, HorizonSummary>;
  shap_explanations: ShapFeatureAttribution[];
  limitations: string[];
  insufficiency_reason: string | null;
  observations_used: number;
  created_at: string;
  updated_at: string;
};

export type RiskSeverity = "low" | "medium" | "high" | "critical";
export type RecommendationPriority = "high" | "medium" | "low";
export type ExplanationSource = "gemini" | "deterministic";

export type RiskAlertRecord = {
  id?: string;
  risk_type: string;
  title: string;
  description: string;
  severity: RiskSeverity;
  financial_evidence: Record<string, unknown>;
  relevant_period: string;
  potential_impact: string;
  suggested_action: string;
  rule_logic: string;
  created_at?: string;
};

export type RecommendationRecord = {
  id?: string;
  priority: RecommendationPriority;
  title: string;
  action: string;
  rationale: string;
  supporting_figures: Record<string, unknown>;
  estimated_impact: string;
  assumptions_and_limitations: string;
  llm_explanation: string | null;
  explanation_source: ExplanationSource;
  executive_summary?: string | null;
  created_at?: string;
};

export type IntelligenceReportRecord = {
  business_id: string;
  risk_alerts: RiskAlertRecord[];
  recommendations: RecommendationRecord[];
  executive_summary: string | null;
  explanation_source: ExplanationSource;
  gemini_status: string;
  analyzed_at: string | null;
};

export type ScenarioAssumptions = {
  name: string;
  revenue_change_pct: number;
  expense_change_pct: number;
  customer_payment_delay_days: number;
  supplier_payment_reschedule_days: number;
  save_run: boolean;
};

export type ScenarioComparisonPoint = {
  period_label: string;
  period_date: string;
  baseline_revenue: number;
  simulated_revenue: number;
  baseline_expenses: number;
  simulated_expenses: number;
  baseline_net_cash_flow: number;
  simulated_net_cash_flow: number;
  baseline_cash_balance: number | null;
  simulated_cash_balance: number | null;
};

export type ScenarioHorizonComparison = {
  horizon_days: number;
  baseline_net_cash_flow: number;
  simulated_net_cash_flow: number;
  net_cash_flow_delta: number;
  baseline_ending_cash_balance: number | null;
  simulated_ending_cash_balance: number | null;
  cash_balance_delta: number | null;
  baseline_shortage: boolean;
  simulated_shortage: boolean;
};

export type ScenarioRecord = {
  id?: string | null;
  business_id: string;
  name: string;
  assumptions: ScenarioAssumptions;
  baseline_summary: Record<string, ScenarioHorizonComparison>;
  comparison_points: ScenarioComparisonPoint[];
  methodology_notes: string[];
  created_at?: string | null;
};
