from __future__ import annotations

from io import BytesIO
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ALIASES = {
    "date": ("date", "sale_date", "transaction_date", "order_date"),
    "quantity": ("quantity", "qty", "units_sold", "units"),
    "revenue": ("revenue", "sales", "total_revenue", "line_revenue", "total_sales", "sales_amount"),
    "unit_price": ("unit_price", "selling_price", "unit_selling_price", "price_per_unit", "price"),
    "cost": ("cost", "total_cost", "line_cost", "cogs", "purchase_cost"),
    "unit_cost": ("unit_cost", "cost_per_unit", "purchase_price"),
    "category": ("category", "product_category", "class"),
    "product": ("product", "product_name", "medicine", "item"),
    "brand_type": ("brand_type", "brand", "product_type", "brand_status", "brand_generic"),
    "current_stock": ("current_stock", "stock_on_hand", "stock", "stock_quantity"),
    "reorder_level": ("reorder_level", "reorder_point", "minimum_stock"),
}


def _column_lookup(columns: list[Any]) -> dict[str, Any]:
    return {str(column).strip().lower().replace(" ", "_"): column for column in columns}


def standardize_columns(data: pd.DataFrame) -> pd.DataFrame:
    lookup = _column_lookup(list(data.columns))
    renamed = {}
    for canonical, aliases in ALIASES.items():
        match = next((lookup[name] for name in aliases if name in lookup), None)
        if match is not None:
            renamed[match] = canonical
    return data.rename(columns=renamed).copy()


def validate_sales(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return accepted records with calculated values and rejected rows with reasons."""
    frame = standardize_columns(data)
    required_groups = {
        "date": "date",
        "quantity": "quantity",
        "revenue or unit_price": "revenue",
        "cost or unit_cost": "cost",
        "category": "category",
    }
    missing = [
        label
        for label, field in required_groups.items()
        if field not in frame
        and not (
            field == "revenue"
            and "unit_price" in frame
            or field == "cost"
            and "unit_cost" in frame
        )
    ]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")

    frame["_source_row"] = range(2, len(frame) + 2)
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["quantity"] = pd.to_numeric(frame["quantity"], errors="coerce")
    if "unit_price" in frame:
        frame["unit_price"] = pd.to_numeric(frame["unit_price"], errors="coerce")
    if "revenue" in frame:
        frame["revenue"] = pd.to_numeric(frame["revenue"], errors="coerce")
    if "unit_cost" in frame:
        frame["unit_cost"] = pd.to_numeric(frame["unit_cost"], errors="coerce")
    if "cost" in frame:
        frame["cost"] = pd.to_numeric(frame["cost"], errors="coerce")

    reasons = pd.Series("", index=frame.index, dtype="object")

    def flag(mask: pd.Series, message: str) -> None:
        nonlocal reasons
        reasons.loc[mask] = reasons.loc[mask].map(
            lambda current: f"{current}; {message}" if current else message
        )

    flag(frame["date"].isna(), "invalid or missing date")
    flag(frame["quantity"].isna() | (frame["quantity"] <= 0), "quantity must be positive")
    flag(frame["category"].isna() | (frame["category"].astype(str).str.strip() == ""),
         "missing category")
    if "unit_price" in frame:
        flag(frame["unit_price"].isna() | (frame["unit_price"] < 0),
             "invalid or missing unit price")
    if "unit_cost" in frame:
        flag(frame["unit_cost"].isna() | (frame["unit_cost"] < 0),
             "invalid or missing unit cost")

    if "revenue" in frame:
        revenue = frame["revenue"]
        if "unit_price" in frame:
            revenue = revenue.fillna(frame["quantity"] * frame["unit_price"])
        flag(revenue.isna() | (revenue < 0), "invalid or missing sales/revenue")
    else:
        revenue = frame["quantity"] * frame["unit_price"]
        flag(frame["unit_price"].isna() | (frame["unit_price"] < 0),
             "invalid or missing unit price")

    if "cost" in frame:
        cost = frame["cost"]
        if "unit_cost" in frame:
            cost = cost.fillna(frame["quantity"] * frame["unit_cost"])
        flag(cost.isna() | (cost < 0), "invalid or missing cost")
    else:
        cost = frame["quantity"] * frame["unit_cost"]
        flag(frame["unit_cost"].isna() | (frame["unit_cost"] < 0),
             "invalid or missing unit cost")

    frame["revenue"] = revenue
    frame["cost"] = cost
    frame["gross_profit"] = frame["revenue"] - frame["cost"]
    frame["gross_margin_pct"] = (
        frame["gross_profit"].div(frame["revenue"].where(frame["revenue"] != 0)) * 100
    )
    frame["product"] = (
        frame["product"].fillna("Unspecified").astype(str)
        if "product" in frame
        else "Unspecified"
    )
    frame["brand_type"] = (
        frame["brand_type"].fillna("Unclassified").astype(str)
        if "brand_type" in frame
        else "Unclassified"
    )

    invalid = frame.loc[reasons != ""].copy()
    invalid["validation_issue"] = reasons.loc[reasons != ""]
    valid = frame.loc[reasons == ""].copy()
    return valid, invalid


def summarize(data: pd.DataFrame) -> dict[str, Any]:
    revenue = float(data["revenue"].sum())
    cost = float(data["cost"].sum())
    profit = revenue - cost
    months = data.groupby(data["date"].dt.to_period("M"))["revenue"].sum().sort_index()
    growth = None
    if len(months) >= 2 and months.iloc[-2] != 0:
        growth = float((months.iloc[-1] - months.iloc[-2]) / months.iloc[-2] * 100)

    products = (
        data.groupby(["product", "category"], as_index=False)
        .agg(revenue=("revenue", "sum"), quantity=("quantity", "sum"),
             gross_profit=("gross_profit", "sum"))
        .sort_values("revenue", ascending=False)
    )
    if revenue:
        products["contribution_pct"] = products["revenue"] / revenue * 100
    else:
        products["contribution_pct"] = 0.0
    return {
        "revenue": revenue,
        "cost": cost,
        "gross_profit": profit,
        "gross_margin_pct": profit / revenue * 100 if revenue else None,
        "mom_growth_pct": growth,
        "quantity": float(data["quantity"].sum()),
        "products": products,
    }


def brand_comparison(data: pd.DataFrame) -> pd.DataFrame:
    frame = data.copy()
    normalized = frame["brand_type"].str.strip().str.lower()
    frame["brand_group"] = normalized.map(
        lambda value: "Generic" if "generic" in value else (
            "Branded" if "brand" in value and "unbrand" not in value else "Unclassified"
        )
    )
    return (
        frame.groupby("brand_group", as_index=False)
        .agg(revenue=("revenue", "sum"), quantity=("quantity", "sum"),
             gross_profit=("gross_profit", "sum"))
        .assign(
            gross_margin_pct=lambda result: result["gross_profit"].div(
                result["revenue"].where(result["revenue"] != 0)
            ) * 100
        )
    )


def stock_priorities(data: pd.DataFrame) -> pd.DataFrame | None:
    if "current_stock" not in data or "reorder_level" not in data:
        return None
    frame = data.copy()
    frame["current_stock"] = pd.to_numeric(frame["current_stock"], errors="coerce")
    frame["reorder_level"] = pd.to_numeric(frame["reorder_level"], errors="coerce")
    frame = frame.dropna(subset=["current_stock", "reorder_level"])
    frame = frame.sort_values("date").drop_duplicates("product", keep="last")
    frame = frame.loc[frame["current_stock"] <= frame["reorder_level"]].copy()
    if frame.empty:
        return frame
    frame["shortfall"] = frame["reorder_level"] - frame["current_stock"]
    return frame.sort_values(["shortfall", "reorder_level"], ascending=False)


def create_summary_pdf(
    metrics: dict[str, Any],
    categories: pd.DataFrame,
    brands: pd.DataFrame,
    priorities: pd.DataFrame | None,
    date_label: str,
) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=letter, rightMargin=0.55 * inch, leftMargin=0.55 * inch,
        topMargin=0.45 * inch, bottomMargin=0.45 * inch,
    )
    styles = getSampleStyleSheet()
    styles["Title"].fontSize = 19
    styles["Title"].leading = 22
    styles["Normal"].fontSize = 9
    styles["Normal"].leading = 12
    styles["Heading2"].fontSize = 12
    styles["Heading2"].leading = 14
    story = [
        Paragraph("Pharmacy Performance Summary", styles["Title"]),
        Paragraph(f"Reporting period: {date_label} · Generated from validated sales records", styles["Normal"]),
        Spacer(1, 8),
    ]

    growth = "N/A" if metrics["mom_growth_pct"] is None else f'{metrics["mom_growth_pct"]:+.1f}%'
    margin = "N/A" if metrics["gross_margin_pct"] is None else f'{metrics["gross_margin_pct"]:.1f}%'
    kpi_rows = [
        ["Revenue", "Gross profit", "Gross margin", "Latest MoM growth", "Units sold"],
        [
            f'${metrics["revenue"]:,.2f}',
            f'${metrics["gross_profit"]:,.2f}',
            margin,
            growth,
            f'{metrics["quantity"]:,.0f}',
        ],
    ]
    kpis = Table(kpi_rows, colWidths=[1.43 * inch] * 5)
    kpis.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183153")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#edf3f8")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#d4dee8")),
    ]))
    story += [kpis, Spacer(1, 8), Paragraph("Category and product mix", styles["Heading2"])]

    category_rows = [["Category", "Revenue", "Share", "Gross profit"]]
    for row in categories.head(5).itertuples():
        category_rows.append([
            str(row.category)[:32], f"${row.revenue:,.2f}",
            f"{row.contribution_pct:.1f}%", f"${row.gross_profit:,.2f}",
        ])
    if len(category_rows) == 1:
        category_rows.append(["No sales records in selected period", "", "", ""])
    category_table = Table(category_rows, colWidths=[2.5 * inch, 1.35 * inch, 1.0 * inch, 1.65 * inch])
    category_table.setStyle(_report_table_style())
    story += [category_table, Spacer(1, 8), Paragraph("Branded vs generic", styles["Heading2"])]

    brand_rows = [["Type", "Revenue", "Units", "Gross profit", "Margin"]]
    for row in brands.itertuples():
        margin_value = "N/A" if pd.isna(row.gross_margin_pct) else f"{row.gross_margin_pct:.1f}%"
        brand_rows.append([
            str(row.brand_group), f"${row.revenue:,.2f}", f"{row.quantity:,.0f}",
            f"${row.gross_profit:,.2f}", margin_value,
        ])
    if len(brand_rows) == 1:
        brand_rows.append(["No classification data", "", "", "", ""])
    brand_table = Table(brand_rows, colWidths=[1.4 * inch, 1.4 * inch, 1.0 * inch, 1.55 * inch, 1.15 * inch])
    brand_table.setStyle(_report_table_style())
    story += [brand_table, Spacer(1, 8), Paragraph("Stock priorities", styles["Heading2"])]

    if priorities is None:
        story.append(Paragraph("Not assessed: include current_stock and reorder_level fields in the source.", styles["Normal"]))
    elif priorities.empty:
        story.append(Paragraph("No products are at or below their reorder level in the selected records.", styles["Normal"]))
    else:
        stock_rows = [["Product", "Category", "On hand", "Reorder at", "Shortfall"]]
        for row in priorities.head(4).itertuples():
            stock_rows.append([
                str(row.product)[:25], str(row.category)[:20], f"{row.current_stock:g}",
                f"{row.reorder_level:g}", f"{row.shortfall:g}",
            ])
        stock_table = Table(stock_rows, colWidths=[1.7 * inch, 1.7 * inch, 1.0 * inch, 1.05 * inch, 1.05 * inch])
        stock_table.setStyle(_report_table_style())
        story.append(stock_table)

    story += [
        Spacer(1, 8),
        Paragraph(
            "Interpretation: Revenue and cost use provided line totals when available; otherwise "
            "they are derived from quantity × unit price/unit cost. Month-over-month growth compares "
            "the last two calendar months represented in this selection. Stock flags are a screening "
            "aid based on supplied stock snapshots, not a confirmed stockout or purchase recommendation.",
            styles["Normal"],
        ),
    ]
    document.build(story)
    return output.getvalue()


def _report_table_style() -> TableStyle:
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce8f1")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#c8d3dd")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ])
