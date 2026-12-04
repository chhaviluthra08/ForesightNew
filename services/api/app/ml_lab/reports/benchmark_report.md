# Foresight ML Forecasting Benchmark Report

- Generated at: `2026-12-04T13:03:33.163974+00:00`
- Base seed: `42` | Months per scenario: `30`
- Backtest strategy: `chronological_4way_train_val_cal_test`
- Conformal method: `split_conformal_horizon_aware` (nominal 90%)
- Disclaimer: Evaluated on seeded synthetic SME scenarios to verify leakage-free validation, out-of-sample conformal calibration, and untouched test evaluation. Synthetic performance does not establish real-world generalization.

## Monthly Revenue Validation Model Selection

| Scenario | Selected Model | MA Val WAPE | HW Val WAPE | SARIMAX Val WAPE | XGBoost Val WAPE | Untouched Test WAPE | Conformal Coverage (Width) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `normal_operations` | `sarimax` | 9.57% | 10.52% | 8.32% | 10.33% | 14.09% | 75.0% (width 19,440) |
| `business_growth` | `sarimax` | 13.00% | 8.44% | 6.97% | 9.87% | 13.69% | 75.0% (width 26,414) |
| `declining_revenue` | `moving_average` | 6.23% | 14.82% | 7.53% | 12.22% | 19.19% | 75.0% (width 25,622) |
| `delayed_customer_payments` | `moving_average` | 17.91% | 21.33% | 17.99% | 37.98% | 22.95% | 75.0% (width 25,627) |
| `increasing_expenditure` | `xgboost` | 10.26% | 13.22% | 7.08% | 4.70% | 14.70% | 75.0% (width 5,557) |
| `seasonality` | `sarimax` | 25.01% | 19.30% | 11.25% | 19.19% | 14.02% | 75.0% (width 40,157) |
| `cash_flow_crisis` | `xgboost` | 9.02% | 12.21% | 6.27% | 5.62% | 41.73% | 75.0% (width 17,370) |

## Daily Revenue Conformal Calibration & Untouched Test Evaluation (360 days)

| Scenario | Selected Model | Untouched Test WAPE | Conformal Available | 30d/60d/90d n_cal | Empirical Coverage | Avg Interval Width |
| :--- | :--- | ---: | :--- | :--- | ---: | ---: |
| `normal_operations` | `holt_winters` | 9.02% | Yes | 23/18/14 | 98.2% | 657 |
| `business_growth` | `holt_winters` | 7.14% | Yes | 23/18/14 | 94.4% | 953 |
| `declining_revenue` | `holt_winters` | 8.15% | Yes | 23/18/14 | 94.4% | 439 |
| `delayed_customer_payments` | `holt_winters` | 9.47% | Yes | 23/18/14 | 100.0% | 879 |
| `increasing_expenditure` | `xgboost` | 8.87% | Yes | 23/18/14 | 98.2% | 1,121 |
| `seasonality` | `holt_winters` | 9.94% | Yes | 23/18/14 | 94.4% | 996 |
| `cash_flow_crisis` | `holt_winters` | 9.98% | Yes | 23/18/14 | 100.0% | 427 |
