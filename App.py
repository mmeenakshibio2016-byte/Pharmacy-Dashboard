https://pharmacy-performance-dashboard.streamlit.app/
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from pharmacy_analytics import (
    brand_comparison,
    create_summary_pdf,
    stock_priorities,
    summarize,
    validate_sales,
)


st.set_page_config(page_title="Pharmacy Performance", page_icon="💊", layout="wide")
st.title("Pharmacy Performance Dashboard")
st.caption("Sales trends, product mix, margins, brand performance, and stock review")

sample_path = Path(__file__).parent / "pharmacy_sales_sample.csv"
uploaded = st.sidebar.file_uploader("Upload pharmacy sales CSV", type="csv")
try:
    source = pd.read_csv(uploaded) if uploaded else pd.read_csv(sample_path)
    valid, invalid = validate_sales(source)
except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as error:
    st.error(f"Could not use this dataset: {error}")
    st.stop()

if not uploaded:
    st.sidebar.info("Showing included synthetic training data.")

st.sidebar.subheader("Filters")
if valid.empty:
    st.error("No valid sales rows remain. Review the validation report and correct the source data.")
    filtered = valid
else:
    start_date = valid["date"].min().date()
    end_date = valid["date"].max().date()
    dates = st.sidebar.date_input("Date range", value=(start_date, end_date),
                                  min_value=start_date, max_value=end_date)
    if isinstance(dates, tuple) and len(dates) == 2:
        start, end = dates
    else:
        start = end = dates
    filtered = valid.loc[
        valid["date"].dt.date.between(start, end)
    ].copy()

    categories = sorted(filtered["category"].dropna().astype(str).unique())
    selected_categories = st.sidebar.multiselect("Category", categories, default=categories)
    brands = sorted(filtered["brand_type"].dropna().astype(str).unique())
    selected_brands = st.sidebar.multiselect("Brand type", brands, default=brands)
    filtered = filtered.loc[
        filtered["category"].astype(str).isin(selected_categories)
        & filtered["brand_type"].astype(str).isin(selected_brands)
    ]

if filtered.empty:
    st.warning("No valid sales records match the selected filters.")
    st.stop()

metrics = summarize(filtered)
growth_label = "N/A" if metrics["mom_growth_pct"] is None else f'{metrics["mom_growth_pct"]:+.1f}%'
margin_label = "N/A" if metrics["gross_margin_pct"] is None else f'{metrics["gross_margin_pct"]:.1f}%'

kpis = st.columns(5)
kpis[0].metric("Revenue", f'${metrics["revenue"]:,.2f}')
kpis[1].metric("Gross profit", f'${metrics["gross_profit"]:,.2f}')
kpis[2].metric("Gross margin", margin_label)
kpis[3].metric("Latest MoM growth", growth_label)
kpis[4].metric("Units sold", f'{metrics["quantity"]:,.0f}')

with st.expander("Data validation", expanded=bool(len(invalid))):
    st.write(f"Accepted **{len(valid):,}** of **{len(source):,}** rows; excluded **{len(invalid):,}** invalid rows.")
    if invalid.empty:
        st.success("All rows passed the required date, quantity, sales, cost, and category checks.")
    else:
        st.warning("Excluded rows are not included in the dashboard calculations.")
        st.dataframe(
            invalid[["_source_row", "validation_issue"]].rename(
                columns={"_source_row": "Source row", "validation_issue": "Validation issue"}
            ),
            use_container_width=True,
            hide_index=True,
        )

monthly = filtered.groupby(filtered["date"].dt.to_period("M"))["revenue"].sum().reset_index()
monthly["month"] = monthly["date"].astype(str)
category = (
    filtered.groupby("category", as_index=False)
    .agg(revenue=("revenue", "sum"), gross_profit=("gross_profit", "sum"))
    .sort_values("revenue", ascending=False)
)
category["contribution_pct"] = category["revenue"] / metrics["revenue"] * 100
brands = brand_comparison(filtered)
priorities = stock_priorities(filtered)

left, right = st.columns(2)
with left:
    st.subheader("Monthly revenue")
    st.plotly_chart(
        px.line(monthly, x="month", y="revenue", markers=True, labels={
            "month": "Month", "revenue": "Revenue ($)"
        }),
        use_container_width=True,
    )
with right:
    st.subheader("Revenue by category")
    st.plotly_chart(
        px.bar(category, x="category", y="revenue", labels={
            "category": "Category", "revenue": "Revenue ($)"
        }),
        use_container_width=True,
    )

left, right = st.columns(2)
with left:
    st.subheader("Top products by revenue contribution")
    product_table = metrics["products"].head(10).rename(columns={
        "product": "Product", "category": "Category", "revenue": "Revenue",
        "quantity": "Units", "gross_profit": "Gross profit",
        "contribution_pct": "Revenue share (%)",
    })
    st.dataframe(product_table, use_container_width=True, hide_index=True)
with right:
    st.subheader("Branded vs generic performance")
    if brands["brand_group"].isin(["Branded", "Generic"]).any():
        st.plotly_chart(
            px.bar(
                brands.loc[brands["brand_group"].isin(["Branded", "Generic"])],
                x="brand_group", y=["revenue", "gross_profit"], barmode="group",
                labels={"brand_group": "Product type", "value": "Amount ($)", "variable": "Measure"},
            ),
            use_container_width=True,
        )
    st.dataframe(brands.rename(columns={
        "brand_group": "Product type", "revenue": "Revenue", "quantity": "Units",
        "gross_profit": "Gross profit", "gross_margin_pct": "Gross margin (%)",
    }), use_container_width=True, hide_index=True)

st.subheader("Stock priorities")
if priorities is None:
    st.info("Stock review unavailable: add current_stock and reorder_level columns to your CSV.")
elif priorities.empty:
    st.success("No products are at or below their reorder level in this selection.")
else:
    st.caption("Products at or below the supplied reorder level, ranked by largest shortfall.")
    st.dataframe(
        priorities[["product", "category", "current_stock", "reorder_level", "shortfall"]]
        .rename(columns={
            "product": "Product", "category": "Category", "current_stock": "On hand",
            "reorder_level": "Reorder level", "shortfall": "Shortfall",
        }),
        use_container_width=True,
        hide_index=True,
    )

period_label = f"{start:%Y-%m-%d} to {end:%Y-%m-%d}"
pdf = create_summary_pdf(metrics, category, brands, priorities, period_label)
st.download_button(
    "Download one-page performance summary (PDF)",
    data=pdf,
    file_name="pharmacy_performance_summary.pdf",
    mime="application/pdf",
)
st.caption(
    "Synthetic training data only. Results are operational analytics, not clinical advice. "
    "Revenue/cost totals and stock snapshots should be verified against source-system definitions."
)
