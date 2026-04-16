from datetime import datetime
from decimal import Decimal
from pathlib import Path
import uuid

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models import PipelineRun, PriceSnapshot, SourceProduct


def test_api_endpoints_return_live_database_content() -> None:
    temp_root = Path(".test-workdir")
    temp_root.mkdir(exist_ok=True)
    database_path = temp_root / f"api_test_{uuid.uuid4().hex}.db"
    settings = Settings(
        database_url=f"sqlite+pysqlite:///{database_path.as_posix()}",
        auto_create_tables=True,
    )
    app = create_app(settings)

    with app.state.db.session() as session:
        run = PipelineRun(
            source_name="global_industrial",
            status="success",
            categories_json=["https://example.com/categories/cleanroom-chairs"],
            records_seen=1,
            products_upserted=1,
            snapshots_inserted=1,
            raw_snapshots_inserted=1,
            partial_category_count=0,
            started_at=datetime(2026, 4, 16, 10, 0, 0),
            finished_at=datetime(2026, 4, 16, 10, 5, 0),
            metadata_json={},
        )
        session.add(run)
        session.flush()

        product = SourceProduct(
            source_name="global_industrial",
            source_item_key="SKU-1",
            sku="SKU-1",
            manufacturer_part_number="MPN-1",
            canonical_link="https://example.com/p/1",
            item_desc="Cleanroom Chair One",
            standard_description="Cleanroom Chair One",
            brand="Acme",
            source_category_slug="cleanroom-chairs",
            source_category_name="Cleanroom Chairs",
            source_category_url="https://example.com/categories/cleanroom-chairs",
            product_group_desc="Lab Chairs",
            availability_status="InStock",
            availability_detail="Ships tomorrow",
            image_ref="img-1",
            hero_attributes_json={"attr_seatmaterial": "Vinyl"},
            metadata_json={"title": "Cleanroom Chair One"},
            latest_price=Decimal("95.00"),
            latest_price_original=Decimal("100.00"),
            latest_price_catalog=Decimal("95.00"),
            latest_price_overstock=Decimal("80.00"),
            latest_price_delta=Decimal("-10.00"),
            latest_price_delta_pct=Decimal("-9.52"),
            latest_lead_time=1,
            latest_availability="InStock",
            latest_availability_detail="Ships tomorrow",
            is_partial_preview=False,
            first_seen_at=datetime(2026, 4, 15, 10, 0, 0),
            last_seen_at=datetime(2026, 4, 16, 10, 0, 0),
            last_scraped_at=datetime(2026, 4, 16, 10, 0, 0),
            created_at=datetime(2026, 4, 15, 10, 0, 0),
            updated_at=datetime(2026, 4, 16, 10, 0, 0),
        )
        session.add(product)
        session.flush()

        snapshot = PriceSnapshot(
            run_id=run.id,
            product_id=product.id,
            raw_payload_hash="hash-1",
            price=Decimal("95.00"),
            price_original=Decimal("100.00"),
            price_catalog=Decimal("95.00"),
            price_overstock=Decimal("80.00"),
            price_sale=Decimal("0.00"),
            price_map=Decimal("0.00"),
            availability_status="InStock",
            availability_detail="Ships tomorrow",
            lead_time_days=1,
            price_delta=Decimal("-10.00"),
            price_delta_pct=Decimal("-9.52"),
            is_price_drop=True,
            captured_at=datetime(2026, 4, 16, 10, 0, 0),
        )
        session.add(snapshot)
        session.commit()

    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database_ok"] is True

    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "Commercial Seating Price Monitor" in dashboard.text
    assert "IST" in dashboard.text
    assert "Brand Mix" in dashboard.text
    assert "Executive Brief" in dashboard.text
    assert "Category Benchmark Table" in dashboard.text
    assert "Lead Time Exposure" in dashboard.text
    assert "Price Distribution" in dashboard.text
    assert "Run Volume Trend" in dashboard.text
    assert "Top Priced Products" in dashboard.text
    assert "Best Savings Graph" in dashboard.text

    products = client.get("/api/products")
    assert products.status_code == 200
    assert products.json()["total"] == 1
    assert products.json()["items"][0]["item_desc"] == "Cleanroom Chair One"

    drops = client.get("/api/price-drops", params={"lookback_days": 30, "min_drop_pct": 5})
    assert drops.status_code == 200
    assert len(drops.json()) == 1

    runs = client.get("/api/pipeline-runs")
    assert runs.status_code == 200
    assert runs.json()[0]["status"] == "success"
