from datetime import datetime

from app.config import Settings, TrackedCategory
from app.db import Database
from app.pipeline.scraper import CategoryScrapeResult
from app.pipeline.service import run_pipeline


def test_preview_only_category_is_reported_as_partial_not_failed(monkeypatch) -> None:
    settings = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        category_urls_raw="https://example.com/categories/cleanroom-chairs",
        allow_partial_category_previews=False,
    )
    database = Database(settings.database_url)
    database.create_all()

    category = TrackedCategory(
        slug="cleanroom-chairs",
        name="Cleanroom Chairs",
        url="https://example.com/categories/cleanroom-chairs",
    )

    def fake_scrape_category(self, incoming_category):  # noqa: ANN001
        assert incoming_category == category
        return CategoryScrapeResult(
            category=category,
            source_url=category.url,
            fetched_at=datetime(2026, 4, 16, 10, 0, 0),
            html_hash="hash",
            products=[],
            total_items=45,
            preview_items=32,
            less_than_50=True,
            show_more=False,
            partial_preview=True,
            truncated_groups=[],
            page_offsets=[0],
        )

    monkeypatch.setattr("app.pipeline.scraper.GlobalIndustrialScraper.scrape_category", fake_scrape_category)

    result = run_pipeline(settings, database)

    assert result.status == "partial"
    assert result.records_seen == 0
    assert result.partial_category_count == 1
    assert "preview (32/45 products)" in result.errors[0]
