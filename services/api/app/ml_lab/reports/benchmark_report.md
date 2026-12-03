# Foresight ML Forecasting Benchmark Report

- Generated at: `2026-12-03T09:48:24.090181+00:00`
- Base seed: `42` | Months per scenario: `30`
- Backtest strategy: `chronological_expanding_window`
- Disclaimer: Evaluated on seeded synthetic SME scenarios to verify leakage-free backtesting and model selection. Synthetic performance does not establish real-world generalization.

## Monthly Revenue Backtest Summary (Out-of-Sample)

| Scenario | Selected Model | MA WAPE | Holt-Winters WAPE | SARIMAX WAPE | XGBoost WAPE |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `normal_operations` | `holt_winters` | 17.04% | 9.98% | 10.79% | 10.24% |
| `business_growth` | `holt_winters` | 17.46% | 9.31% | 9.41% | 14.60% |
| `declining_revenue` | `sarimax` | 15.58% | 13.06% | 11.77% | 12.61% |
| `delayed_customer_payments` | `moving_average` | 18.34% | 23.49% | 33.71% | 20.82% |
| `increasing_expenditure` | `holt_winters` | 17.66% | 10.56% | 10.93% | 10.65% |
| `seasonality` | `xgboost` | 30.98% | 10.47% | 10.10% | 10.09% |
| `cash_flow_crisis` | `holt_winters` | 19.50% | 12.26% | 15.80% | 21.84% |
