# Pharmacy Performance Dashboard

An interactive Streamlit dashboard for reviewing pharmacy sales trends, product mix,
gross margin, branded/generic performance, and stock reorder priorities.

## Run locally

1. Install Python 3.10 or later.
2. Install dependencies: `pip install -r requirements.txt`.
3. Start the dashboard: `streamlit run app.py`.
4. Explore the included synthetic data or upload a pharmacy sales CSV.
5. Use **Download one-page performance summary (PDF)** to export a report for the
   currently selected filters.

`pharmacy_performance_summary.pdf` is the included one-page report generated
from the sample dataset.

## Data fields

Required: date, quantity, category, sales/revenue or unit price, and cost or unit
cost. Product and brand type are recommended. For stock review, provide both
current stock and reorder level. Common column aliases are recognized in
`pharmacy_analytics.py`.

Invalid rows (missing/unparseable dates, non-positive quantities, negative or
missing sales/cost values, or missing categories) are identified and excluded
from calculations. The validation panel reports source row numbers and reasons.

## KPI definitions

- Revenue: sum of provided line revenue, otherwise quantity × unit price.
- Cost: sum of provided line cost, otherwise quantity × unit cost.
- Gross profit: revenue − cost.
- Gross margin: gross profit / revenue × 100.
- Product contribution: product revenue / filtered total revenue × 100.
- Month-over-month growth: latest represented calendar month's revenue compared
  with the previous represented calendar month.
- Stock priority: a supplied stock quantity at or below its reorder level;
  results are ranked by shortfall.

## Governance and interpretation

- `pharmacy_sales_sample.csv` contains synthetic training data only. Do not upload
  patient-identifiable or other sensitive data.
- This dashboard is for operational analysis only; it does not provide diagnosis,
  medical advice, treatment recommendations, or clinical causality claims.
- Verify that source revenue/cost values are line totals or unit values as
  expected. Provided line totals take precedence; missing line totals may be
  derived from available unit values.
- Stock priority depends on an accurate stock snapshot and reorder level. It is
  not, by itself, a confirmed stockout or a purchasing recommendation.
