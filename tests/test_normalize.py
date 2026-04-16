from datetime import datetime
from decimal import Decimal

from app.config import Settings, TrackedCategory
from app.pipeline.normalize import compute_price_delta, normalize_product_payload


def test_normalize_product_payload_handles_missing_brand_and_unescapes_text() -> None:
    settings = Settings(database_url="sqlite+pysqlite:///:memory:")
    category = TrackedCategory(
        slug="cleanroom-chairs",
        name="Cleanroom Chairs",
        url="https://example.com/categories/cleanroom-chairs",
    )
    raw_payload = {
        "itemKey": 99,
        "sku": "SKU-99",
        "canonicalLink": "https://example.com/p/99",
        "itemDesc": "Chair &quot;Alpha&quot;",
        "brand": None,
        "price": 100,
        "priceOriginal": 120,
        "priceCatalog": 100,
        "priceOverstock": 80,
        "availability": "InStock|",
        "availabilityGTM": "InStock|Ships in 2 Business Days",
        "leadTime": 2,
        "heroAttributes": [{"systemName": "attr_seatmaterial", "value": "Vinyl"}],
        "metadata": {"title": "Chair Alpha"},
    }

    normalized = normalize_product_payload(
        settings=settings,
        category=category,
        raw_payload=raw_payload,
        scraped_at=datetime(2026, 4, 16, 10, 0, 0),
        is_partial_preview=False,
    )

    assert normalized.item_desc == 'Chair "Alpha"'
    assert normalized.brand is None
    assert normalized.availability_status == "InStock"
    assert normalized.latest_price == Decimal("100.00")


def test_compute_price_delta_calculates_percent_change() -> None:
    delta, pct = compute_price_delta(Decimal("100.00"), Decimal("85.00"))
    assert delta == Decimal("-15.00")
    assert pct == Decimal("-15.00")
