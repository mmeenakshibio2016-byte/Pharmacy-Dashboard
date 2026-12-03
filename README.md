# Pharmacy-Dashboard
Healthcare Analytics Governance Pack
 Pharmacy Performance Dashboard

Interactive Streamlit dashboard for the supplied **synthetic** pharmacy sales dataset.

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run `pip install -r requirements.txt`.
4. Run `streamlit run app.py`.
5. Upload `pharmacy_sales_sample.csv` in the app.

## Expected source fields
Required: date, quantity, revenue or unit price, cost or unit cost.
Recommended: product, category, brand type (branded/generic).
Optional for stock review: current stock and reorder level.
The app recognises common field-name variants. If your CSV uses different names,
rename columns or extend `ALIASES` in `app.py`.

## KPI definitions
- Revenue: sum of line revenue, or quantity × unit selling price.
- Cost: sum of line cost, or quantity × unit cost.
- Gross profit: revenue − cost.
- Gross margin: gross profit / revenue × 100.
- Revenue contribution: product revenue / total revenue × 100.
- Month-over-month growth: (current month revenue − prior month revenue) / prior month revenue × 100.

## Governance
- Synthetic training data only; do not add real patient or identifiable data.
- No diagnosis, medical advice, treatment recommendations, or clinical causality claims.
- Invalid records are flagged and excluded from KPI calculations, not silently deleted.
- Stock priorities require reliable stock and reorder data; sales volume alone is not a stockout signal.
- Confirm whether source revenue/cost values are per unit or per transaction before interpreting results.

## Submission
Deploy the app using Streamlit Community Cloud or another approved hosting service.
Keep the source CSV, app, README, and generated one-page summary together in one public
or view-only project location. Do not publish private credentials or real operational data.

