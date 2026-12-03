# Public Financial & Retail Benchmark Datasets

Foresight **never** trains a general-purpose financial model on small mock CSVs, and **never** ships bundled fake datasets in production. For academic benchmarking and external validation alongside Foresight's reproducible synthetic SME generator, the following publicly available datasets are documented with their sources, licenses, and permitted usage:

| Dataset | Source | License / Permitted Usage | Relevance to Foresight |
| :--- | :--- | :--- | :--- |
| **Online Retail II** | UCI Machine Learning Repository (`doi:10.24432/C5CG6D`) | CC BY 4.0 (academic & commercial with attribution) | Multi-year transaction-level retail revenue, seasonality, returns, and customer payment cadence. |
| **Store Sales – Time Series Forecasting (Corporación Favorita)** | Kaggle / Favorita public competition archive | Competition / Research use (non-commercial academic evaluation) | Daily multi-store revenue series with holiday/payday seasonality and promotional spikes. |
| **U.S. Census Monthly Retail Trade & Food Services (`MRTSSM44X72USS`)** | Federal Reserve Economic Data (FRED), St. Louis Fed | Public Domain (U.S. Government data) | Macroeconomic monthly retail inflow benchmarks and multi-year seasonal indices. |
| **Bank Marketing & SME Cash-Flow / Treasury Benchmarks** | UCI / OpenML public repositories | CC BY 4.0 / OpenML terms | Auxiliary validation of tabular payment delays and expenditure ratios. |

## Important Scope & Generalization Boundary

1. **Per-Business Fitting**: In production, Foresight fits models **strictly per authenticated business** using that business's own confirmed historical ledger — never pooling one customer's private financials to predict another's.
2. **Synthetic vs. Real-World Separation**: The companion synthetic generator in `synthetic_generator.py` produces controlled, labeled stress scenarios (e.g., delayed customer payments, cash-flow crises) to verify out-of-sample backtesting behavior, leakage prevention, and model selection logic. **Synthetic evaluation demonstrates algorithmic correctness under controlled assumptions, not real-world generalization.**
