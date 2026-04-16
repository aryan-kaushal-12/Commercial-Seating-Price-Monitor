from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.db import Database
from app.models import RunStatus
from app.pipeline.normalize import normalize_product_payload
from app.pipeline.scraper import ScraperError, GlobalIndustrialScraper
from app.repository import (
    add_price_snapshot,
    create_pipeline_run,
    finalize_pipeline_run,
    record_raw_snapshot,
    upsert_source_product,
)


@dataclass
class PipelineExecutionResult:
    run_id: str
    status: str
    records_seen: int
    products_upserted: int
    snapshots_inserted: int
    raw_snapshots_inserted: int
    partial_category_count: int
    errors: list[str]


def run_pipeline(settings: Settings, database: Database) -> PipelineExecutionResult:
    scraper = GlobalIndustrialScraper(settings)
    session = database.session()

    records_seen = 0
    products_upserted = 0
    snapshots_inserted = 0
    raw_snapshots_inserted = 0
    partial_category_count = 0
    errors: list[str] = []

    try:
        run = create_pipeline_run(session, settings)

        for category in settings.categories():
            try:
                scrape_result = scraper.scrape_category(category)

                if scrape_result.partial_preview:
                    partial_category_count += 1
                    if not settings.allow_partial_category_previews:
                        errors.append(
                            f"{category.name} was skipped because the source page returned only a preview "
                            f"({scrape_result.preview_items}/{scrape_result.total_items} products)."
                        )
                        continue

                for raw_payload in scrape_result.products:
                    normalized = normalize_product_payload(
                        settings=settings,
                        category=category,
                        raw_payload=raw_payload,
                        scraped_at=scrape_result.fetched_at,
                        is_partial_preview=scrape_result.partial_preview,
                    )
                    record_raw_snapshot(session, run_id=run.id, normalized=normalized)
                    product, _ = upsert_source_product(session, normalized)
                    add_price_snapshot(session, run_id=run.id, product=product, normalized=normalized)

                    records_seen += 1
                    products_upserted += 1
                    snapshots_inserted += 1
                    raw_snapshots_inserted += 1

                session.commit()
            except (ScraperError, ValueError) as exc:
                session.rollback()
                errors.append(f"{category.name}: {exc}")
            except Exception as exc:  # pragma: no cover
                session.rollback()
                errors.append(f"{category.name}: unexpected error: {exc}")

        if errors and records_seen == 0 and partial_category_count == 0:
            status = RunStatus.FAILED
        elif errors:
            status = RunStatus.PARTIAL
        else:
            status = RunStatus.SUCCESS

        run = finalize_pipeline_run(
            session,
            run,
            status=status,
            records_seen=records_seen,
            products_upserted=products_upserted,
            snapshots_inserted=snapshots_inserted,
            raw_snapshots_inserted=raw_snapshots_inserted,
            partial_category_count=partial_category_count,
            errors=errors,
        )
        return PipelineExecutionResult(
            run_id=run.id,
            status=run.status,
            records_seen=records_seen,
            products_upserted=products_upserted,
            snapshots_inserted=snapshots_inserted,
            raw_snapshots_inserted=raw_snapshots_inserted,
            partial_category_count=partial_category_count,
            errors=errors,
        )
    finally:
        scraper.close()
        session.close()
