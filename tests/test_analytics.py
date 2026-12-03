import pandas as pd
import pytest

from pharmacy_analytics import (
    brand_comparison,
    stock_priorities,
    summarize,
    validate_sales,
)


def test_validation_calculates_unit_totals_and_excludes_invalid_records():
    source = pd.DataFrame(
        {
            "sale_date": ["2026-01-03", "not-a-date", "2026-01-05"],
            "qty": [2, 1, 0],
            "selling_price": [10, 10, 10],
            "cost_per_unit": [4, 4, 4],
            "product_category": ["Pain relief", "Pain relief", "Pain relief"],
        }
    )

    valid, invalid = validate_sales(source)

    assert len(valid) == 1
    assert valid.iloc[0]["revenue"] == 20
    assert valid.iloc[0]["cost"] == 8
    assert valid.iloc[0]["gross_profit"] == 12
    assert len(invalid) == 2
    assert invalid["validation_issue"].str.contains("date|quantity").all()


def test_validation_requires_cost_and_category_fields():
    source = pd.DataFrame({"date": ["2026-01-01"], "quantity": [1], "revenue": [5]})

    with pytest.raises(ValueError, match="cost or unit_cost"):
        validate_sales(source)


def test_summary_growth_product_contribution_and_brand_comparison():
    valid, invalid = validate_sales(pd.DataFrame(
        {
            "date": ["2026-01-10", "2026-02-10"],
            "product": ["Generic A", "Brand B"],
            "category": ["A", "B"],
            "brand_type": ["Generic", "Branded"],
            "quantity": [2, 1],
            "revenue": [20, 40],
            "cost": [10, 24],
        }
    ))

    metrics = summarize(valid)
    brands = brand_comparison(valid).set_index("brand_group")

    assert invalid.empty
    assert metrics["revenue"] == 60
    assert metrics["gross_profit"] == 26
    assert metrics["mom_growth_pct"] == 100
    assert metrics["products"]["contribution_pct"].sum() == pytest.approx(100)
    assert brands.loc["Generic", "gross_profit"] == 10
    assert brands.loc["Branded", "gross_margin_pct"] == 40


def test_stock_priorities_use_latest_snapshot_once_per_product():
    valid, _ = validate_sales(pd.DataFrame(
        {
            "date": ["2026-01-01", "2026-02-01", "2026-02-01"],
            "product": ["A", "A", "B"],
            "category": ["C", "C", "C"],
            "quantity": [1, 1, 1],
            "revenue": [5, 5, 5],
            "cost": [2, 2, 2],
            "current_stock": [2, 3, 0],
            "reorder_level": [4, 4, 5],
        }
    ))

    priorities = stock_priorities(valid)

    assert priorities["product"].tolist() == ["B", "A"]
    assert priorities["current_stock"].tolist() == [0, 3]
