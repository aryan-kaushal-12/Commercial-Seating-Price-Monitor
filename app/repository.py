from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import PipelineRun, PriceSnapshot, RawProductSnapshot, RunStatus, SourceProduct
from app.pipeline.normalize import NormalizedProduct, compute_price_delta
from app.time import utc_now


def create_pipeline_run(session: Session, settings: Settings) -> PipelineRun:
    run = PipelineRun(
        source_name=settings.source_name,
        status=RunStatus.RUNNING.value,
        categories_json=[category.url for category in settings.categories()],
        metadata_json={"category_names": [category.name for category in settings.categories()]},
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def finalize_pipeline_run(
    session: Session,
    run: PipelineRun,
    *,
    status: RunStatus,
    records_seen: int,
    products_upserted: int,
    snapshots_inserted: int,
    raw_snapshots_inserted: int,
    partial_category_count: int,
    errors: list[str],
) -> PipelineRun:
    run.status = status.value
    run.records_seen = records_seen
    run.products_upserted = products_upserted
    run.snapshots_inserted = snapshots_inserted
    run.raw_snapshots_inserted = raw_snapshots_inserted
    run.partial_category_count = partial_category_count
    run.error_message = "\n".join(errors) if errors else None
    run.metadata_json = {**(run.metadata_json or {}), "errors": errors}
    run.finished_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def record_raw_snapshot(
    session: Session,
    *,
    run_id: str,
    normalized: NormalizedProduct,
) -> RawProductSnapshot:
    snapshot = RawProductSnapshot(
        run_id=run_id,
        source_name=normalized.source_name,
        category_slug=normalized.source_category_slug,
        source_url=normalized.source_category_url,
        source_item_key=normalized.source_item_key,
        payload_hash=normalized.raw_payload_hash,
        payload_json=normalized.raw_payload,
        parse_status="parsed",
        scraped_at=normalized.scraped_at,
    )
    session.add(snapshot)
    return snapshot


def get_latest_price_snapshot(session: Session, product_id: int) -> PriceSnapshot | None:
    query = (
        select(PriceSnapshot)
        .where(PriceSnapshot.product_id == product_id)
        .order_by(PriceSnapshot.captured_at.desc(), PriceSnapshot.id.desc())
        .limit(1)
    )
    return session.scalar(query)


def upsert_source_product(session: Session, normalized: NormalizedProduct) -> tuple[SourceProduct, bool]:
    existing = session.scalar(
        select(SourceProduct).where(
            SourceProduct.source_name == normalized.source_name,
            SourceProduct.source_item_key == normalized.source_item_key,
        )
    )

    created = existing is None
    product = existing or SourceProduct(
        source_name=normalized.source_name,
        source_item_key=normalized.source_item_key,
        canonical_link=normalized.canonical_link,
        item_desc=normalized.item_desc,
        source_category_slug=normalized.source_category_slug,
        source_category_name=normalized.source_category_name,
        source_category_url=normalized.source_category_url,
        first_seen_at=normalized.scraped_at,
    )

    product.sku = normalized.sku
    product.manufacturer_part_number = normalized.manufacturer_part_number
    product.canonical_link = normalized.canonical_link
    product.item_desc = normalized.item_desc
    product.standard_description = normalized.standard_description
    product.brand = normalized.brand
    product.source_category_slug = normalized.source_category_slug
    product.source_category_name = normalized.source_category_name
    product.source_category_url = normalized.source_category_url
    product.product_group_desc = normalized.product_group_desc
    product.availability_status = normalized.availability_status
    product.availability_detail = normalized.availability_detail
    product.image_ref = normalized.image_ref
    product.hero_attributes_json = normalized.hero_attributes
    product.metadata_json = normalized.metadata
    product.latest_price = normalized.latest_price
    product.latest_price_original = normalized.latest_price_original
    product.latest_price_catalog = normalized.latest_price_catalog
    product.latest_price_overstock = normalized.latest_price_overstock
    product.latest_lead_time = normalized.latest_lead_time
    product.latest_availability = normalized.availability_status
    product.latest_availability_detail = normalized.availability_detail
    product.is_partial_preview = normalized.is_partial_preview
    product.last_seen_at = normalized.scraped_at
    product.last_scraped_at = normalized.scraped_at

    session.add(product)
    session.flush()
    return product, created


def add_price_snapshot(
    session: Session,
    *,
    run_id: str,
    product: SourceProduct,
    normalized: NormalizedProduct,
) -> PriceSnapshot:
    previous_snapshot = get_latest_price_snapshot(session, product.id)
    price_delta, price_delta_pct = compute_price_delta(
        previous_snapshot.price if previous_snapshot else None,
        normalized.latest_price,
    )

    snapshot = PriceSnapshot(
        run_id=run_id,
        product_id=product.id,
        raw_payload_hash=normalized.raw_payload_hash,
        price=normalized.latest_price,
        price_original=normalized.latest_price_original,
        price_catalog=normalized.latest_price_catalog,
        price_overstock=normalized.latest_price_overstock,
        price_sale=normalized.latest_price_sale,
        price_map=normalized.latest_price_map,
        availability_status=normalized.availability_status,
        availability_detail=normalized.availability_detail,
        lead_time_days=normalized.latest_lead_time,
        price_delta=price_delta,
        price_delta_pct=price_delta_pct,
        is_price_drop=bool(price_delta and price_delta < 0),
        captured_at=normalized.scraped_at,
    )
    session.add(snapshot)

    product.latest_price_delta = price_delta
    product.latest_price_delta_pct = price_delta_pct
    session.add(product)
    return snapshot


def get_dashboard_summary(session: Session) -> dict[str, Any]:
    total_products = session.scalar(select(func.count(SourceProduct.id))) or 0
    tracked_categories = session.scalar(select(func.count(func.distinct(SourceProduct.source_category_name)))) or 0
    recent_price_drops = session.scalar(
        select(func.count(PriceSnapshot.id)).where(PriceSnapshot.is_price_drop.is_(True))
    ) or 0
    preview_products = session.scalar(
        select(func.count(SourceProduct.id)).where(SourceProduct.is_partial_preview.is_(True))
    ) or 0
    in_stock_products = session.scalar(
        select(func.count(SourceProduct.id)).where(SourceProduct.latest_availability == "InStock")
    ) or 0
    priced_products = session.scalar(
        select(func.count(SourceProduct.id)).where(SourceProduct.latest_price.is_not(None))
    ) or 0
    average_price = session.scalar(select(func.avg(SourceProduct.latest_price)))
    minimum_price = session.scalar(select(func.min(SourceProduct.latest_price)))
    maximum_price = session.scalar(select(func.max(SourceProduct.latest_price)))
    average_lead_time = session.scalar(
        select(func.avg(SourceProduct.latest_lead_time)).where(SourceProduct.latest_lead_time.is_not(None))
    )
    latest_run = session.scalar(select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1))

    return {
        "total_products": total_products,
        "tracked_categories": tracked_categories,
        "recent_price_drops": recent_price_drops,
        "preview_products": preview_products,
        "in_stock_products": in_stock_products,
        "priced_products": priced_products,
        "average_price": average_price,
        "minimum_price": minimum_price,
        "maximum_price": maximum_price,
        "average_lead_time": average_lead_time,
        "latest_run": latest_run,
    }


def get_business_overview(session: Session) -> dict[str, Any]:
    products = session.scalars(select(SourceProduct)).all()
    total_products = len(products)
    priced_products = [product for product in products if product.latest_price is not None]
    lead_time_products = [product for product in products if product.latest_lead_time is not None]
    discounted_products = [
        product
        for product in priced_products
        if product.latest_price_original is not None and product.latest_price_original > product.latest_price
    ]

    catalog_value = sum(
        ((product.latest_price or Decimal("0.00")) for product in priced_products),
        Decimal("0.00"),
    )
    potential_savings = sum(
        (
            (product.latest_price_original or Decimal("0.00")) - (product.latest_price or Decimal("0.00"))
            for product in discounted_products
            if product.latest_price_original is not None and product.latest_price is not None
        ),
        Decimal("0.00"),
    )
    in_stock_products = sum(1 for product in products if product.latest_availability == "InStock")
    long_lead_products = sum(1 for product in lead_time_products if (product.latest_lead_time or 0) >= 7)
    stock_coverage_pct = round((in_stock_products / total_products) * 100, 1) if total_products else 0.0
    discount_coverage_pct = round((len(discounted_products) / len(priced_products)) * 100, 1) if priced_products else 0.0
    long_lead_share_pct = round((long_lead_products / total_products) * 100, 1) if total_products else 0.0
    average_discount_pct = 0.0
    if discounted_products:
        total_discount_pct = sum(
            (
                (
                    ((product.latest_price_original or Decimal("0.00")) - (product.latest_price or Decimal("0.00")))
                    / (product.latest_price_original or Decimal("1.00"))
                    * 100
                )
                for product in discounted_products
                if product.latest_price_original is not None
            ),
            Decimal("0.00"),
        )
        average_discount_pct = round(float(total_discount_pct / Decimal(len(discounted_products))), 1)

    brand_counts: dict[str, int] = {}
    for product in products:
        brand = product.brand or "Unknown"
        brand_counts[brand] = brand_counts.get(brand, 0) + 1
    top_brand_name = None
    top_brand_share_pct = 0.0
    if brand_counts:
        top_brand_name, top_brand_count = max(brand_counts.items(), key=lambda item: (item[1], item[0]))
        top_brand_share_pct = round((top_brand_count / total_products) * 100, 1) if total_products else 0.0

    return {
        "catalog_value": catalog_value,
        "potential_savings": potential_savings,
        "stock_coverage_pct": stock_coverage_pct,
        "discount_coverage_pct": discount_coverage_pct,
        "long_lead_products": long_lead_products,
        "long_lead_share_pct": long_lead_share_pct,
        "average_discount_pct": average_discount_pct,
        "top_brand_name": top_brand_name,
        "top_brand_share_pct": top_brand_share_pct,
    }


def _apply_product_filters(
    query: Select,
    *,
    category: str | None,
    brand: str | None,
    availability: str | None,
) -> Select:
    if category:
        query = query.where(SourceProduct.source_category_name == category)
    if brand:
        query = query.where(SourceProduct.brand == brand)
    if availability:
        query = query.where(SourceProduct.latest_availability == availability)
    return query


def list_products(
    session: Session,
    *,
    page: int,
    page_size: int,
    category: str | None = None,
    brand: str | None = None,
    availability: str | None = None,
) -> tuple[int, list[SourceProduct]]:
    base_query = _apply_product_filters(select(SourceProduct), category=category, brand=brand, availability=availability)
    count_query = _apply_product_filters(
        select(func.count(SourceProduct.id)),
        category=category,
        brand=brand,
        availability=availability,
    )
    total = session.scalar(count_query) or 0
    items = session.scalars(
        base_query.order_by(SourceProduct.last_seen_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, items


def list_price_drops(
    session: Session,
    *,
    lookback_days: int,
    min_drop_pct: Decimal,
    limit: int = 50,
) -> list[dict[str, Any]]:
    cutoff = utc_now() - timedelta(days=lookback_days)
    threshold = -abs(min_drop_pct)
    query = (
        select(PriceSnapshot, SourceProduct)
        .join(SourceProduct, SourceProduct.id == PriceSnapshot.product_id)
        .where(
            PriceSnapshot.captured_at >= cutoff,
            PriceSnapshot.price_delta_pct.is_not(None),
            PriceSnapshot.price_delta_pct <= threshold,
        )
        .order_by(PriceSnapshot.captured_at.desc())
        .limit(limit)
    )

    rows = []
    for snapshot, product in session.execute(query).all():
        rows.append(
            {
                "product_id": product.id,
                "item_desc": product.item_desc,
                "brand": product.brand,
                "source_category_name": product.source_category_name,
                "canonical_link": product.canonical_link,
                "price": snapshot.price,
                "price_delta": snapshot.price_delta,
                "price_delta_pct": snapshot.price_delta_pct,
                "availability_status": snapshot.availability_status,
                "captured_at": snapshot.captured_at,
            }
        )
    return rows


def list_pipeline_runs(session: Session, *, limit: int = 25) -> list[PipelineRun]:
    return session.scalars(select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit)).all()


def list_filter_values(session: Session) -> dict[str, list[str]]:
    categories = [
        row[0]
        for row in session.execute(
            select(SourceProduct.source_category_name)
            .where(SourceProduct.source_category_name.is_not(None))
            .distinct()
            .order_by(SourceProduct.source_category_name.asc())
        ).all()
    ]
    brands = [
        row[0]
        for row in session.execute(
            select(SourceProduct.brand)
            .where(SourceProduct.brand.is_not(None))
            .distinct()
            .order_by(SourceProduct.brand.asc())
        ).all()
    ]
    availabilities = [
        row[0]
        for row in session.execute(
            select(SourceProduct.latest_availability)
            .where(SourceProduct.latest_availability.is_not(None))
            .distinct()
            .order_by(SourceProduct.latest_availability.asc())
        ).all()
    ]
    return {"categories": categories, "brands": brands, "availabilities": availabilities}


def list_brand_insights(session: Session, *, limit: int = 5) -> list[dict[str, Any]]:
    query = (
        select(SourceProduct.brand, func.count(SourceProduct.id))
        .where(SourceProduct.brand.is_not(None))
        .group_by(SourceProduct.brand)
        .order_by(func.count(SourceProduct.id).desc(), SourceProduct.brand.asc())
        .limit(limit)
    )
    return [{"label": brand, "count": count} for brand, count in session.execute(query).all()]


def list_availability_insights(session: Session) -> list[dict[str, Any]]:
    query = (
        select(SourceProduct.latest_availability, func.count(SourceProduct.id))
        .where(SourceProduct.latest_availability.is_not(None))
        .group_by(SourceProduct.latest_availability)
        .order_by(func.count(SourceProduct.id).desc(), SourceProduct.latest_availability.asc())
    )
    return [{"label": availability, "count": count} for availability, count in session.execute(query).all()]


def list_product_group_insights(session: Session, *, limit: int = 5) -> list[dict[str, Any]]:
    query = (
        select(SourceProduct.product_group_desc, func.count(SourceProduct.id))
        .where(SourceProduct.product_group_desc.is_not(None))
        .group_by(SourceProduct.product_group_desc)
        .order_by(func.count(SourceProduct.id).desc(), SourceProduct.product_group_desc.asc())
        .limit(limit)
    )
    return [{"label": group, "count": count} for group, count in session.execute(query).all()]


def list_price_histogram(session: Session, *, bucket_count: int = 6) -> list[dict[str, Any]]:
    prices = [
        price
        for price in session.scalars(
            select(SourceProduct.latest_price)
            .where(SourceProduct.latest_price.is_not(None))
            .order_by(SourceProduct.latest_price.asc())
        ).all()
        if price is not None
    ]
    if not prices:
        return []

    minimum = prices[0]
    maximum = prices[-1]
    total = len(prices)
    if minimum == maximum:
        return [
            {
                "label": f"${minimum:,.2f}",
                "count": total,
                "share_pct": 100.0,
                "width_pct": 100.0,
            }
        ]

    bucket_span = (maximum - minimum) / Decimal(bucket_count)
    buckets: list[dict[str, Any]] = []
    for index in range(bucket_count):
        lower = minimum + (bucket_span * index)
        upper = maximum if index == bucket_count - 1 else minimum + (bucket_span * (index + 1))
        if index == bucket_count - 1:
            count = sum(1 for price in prices if lower <= price <= upper)
        else:
            count = sum(1 for price in prices if lower <= price < upper)
        buckets.append(
            {
                "label": f"${lower:,.0f} - ${upper:,.0f}",
                "count": count,
                "share_pct": round((count / total) * 100, 1),
            }
        )

    max_count = max(bucket["count"] for bucket in buckets) or 1
    for bucket in buckets:
        bucket["width_pct"] = round((bucket["count"] / max_count) * 100, 1)
    return buckets


def list_run_volume_history(session: Session, *, limit: int = 7) -> list[dict[str, Any]]:
    runs = list(reversed(list_pipeline_runs(session, limit=limit)))
    if not runs:
        return []

    max_records = max(run.records_seen for run in runs) or 1
    return [
        {
            "label": run.started_at.strftime("%b %d"),
            "count": run.records_seen,
            "status": run.status,
            "width_pct": round((run.records_seen / max_records) * 100, 1) if max_records else 0.0,
        }
        for run in runs
    ]


def list_top_priced_products(session: Session, *, limit: int = 6) -> list[dict[str, Any]]:
    products = session.scalars(
        select(SourceProduct)
        .where(SourceProduct.latest_price.is_not(None))
        .order_by(SourceProduct.latest_price.desc(), SourceProduct.item_desc.asc())
        .limit(limit)
    ).all()
    if not products:
        return []

    max_price = max((product.latest_price or Decimal("0.00")) for product in products) or Decimal("1.00")
    rows = []
    for product in products:
        price = product.latest_price or Decimal("0.00")
        rows.append(
            {
                "label": product.item_desc,
                "sub_label": product.brand or product.source_category_name,
                "value": price,
                "width_pct": round(float((price / max_price) * 100), 1) if max_price else 0.0,
            }
        )
    return rows


def list_discount_opportunities(session: Session, *, limit: int = 6) -> list[dict[str, Any]]:
    products = session.scalars(
        select(SourceProduct)
        .where(
            SourceProduct.latest_price.is_not(None),
            SourceProduct.latest_price_original.is_not(None),
            SourceProduct.latest_price_original > SourceProduct.latest_price,
        )
        .order_by((SourceProduct.latest_price_original - SourceProduct.latest_price).desc(), SourceProduct.item_desc.asc())
        .limit(limit)
    ).all()
    if not products:
        return []

    rows: list[dict[str, Any]] = []
    max_savings = Decimal("0.00")
    for product in products:
        savings = (product.latest_price_original or Decimal("0.00")) - (product.latest_price or Decimal("0.00"))
        if savings > max_savings:
            max_savings = savings
        savings_pct = (savings / product.latest_price_original * 100) if product.latest_price_original else Decimal("0.00")
        rows.append(
            {
                "label": product.item_desc,
                "sub_label": product.brand or product.source_category_name,
                "value": savings,
                "value_pct": round(float(savings_pct), 1),
            }
        )

    max_savings = max_savings or Decimal("1.00")
    for row in rows:
        row["width_pct"] = round(float((row["value"] / max_savings) * 100), 1) if max_savings else 0.0
    return rows


def list_category_benchmarks(session: Session, *, limit: int = 10) -> list[dict[str, Any]]:
    products = session.scalars(select(SourceProduct)).all()
    groups: dict[str, list[SourceProduct]] = {}
    for product in products:
        groups.setdefault(product.source_category_name, []).append(product)

    rows: list[dict[str, Any]] = []
    for category, items in groups.items():
        priced = [item for item in items if item.latest_price is not None]
        lead_times = [item.latest_lead_time for item in items if item.latest_lead_time is not None]
        in_stock = sum(1 for item in items if item.latest_availability == "InStock")
        savings = sum(
            (
                ((item.latest_price_original or Decimal("0.00")) - (item.latest_price or Decimal("0.00")))
                for item in items
                if item.latest_price is not None
                and item.latest_price_original is not None
                and item.latest_price_original > item.latest_price
            ),
            Decimal("0.00"),
        )
        rows.append(
            {
                "category": category,
                "product_count": len(items),
                "average_price": (
                    sum(((item.latest_price or Decimal("0.00")) for item in priced), Decimal("0.00"))
                    / Decimal(len(priced))
                    if priced
                    else None
                ),
                "stock_rate_pct": round((in_stock / len(items)) * 100, 1) if items else 0.0,
                "average_lead_time": (sum(lead_times) / len(lead_times)) if lead_times else None,
                "savings_opportunity": savings,
            }
        )

    rows.sort(key=lambda item: (item["product_count"], item["category"]), reverse=True)
    return rows[:limit]


def list_category_stock_coverage(session: Session, *, limit: int = 6) -> list[dict[str, Any]]:
    rows = list_category_benchmarks(session, limit=limit)
    return [
        {
            "label": row["category"],
            "count": row["product_count"],
            "stock_rate_pct": row["stock_rate_pct"],
            "width_pct": row["stock_rate_pct"],
        }
        for row in rows
    ]


def list_lead_time_distribution(session: Session) -> list[dict[str, Any]]:
    products = session.scalars(select(SourceProduct).where(SourceProduct.latest_lead_time.is_not(None))).all()
    if not products:
        return []

    bands = [
        ("0-2 days", lambda days: days <= 2),
        ("3-7 days", lambda days: 3 <= days <= 7),
        ("8-14 days", lambda days: 8 <= days <= 14),
        ("15+ days", lambda days: days >= 15),
    ]
    total = len(products)
    rows: list[dict[str, Any]] = []
    max_count = 1
    for label, matcher in bands:
        count = sum(1 for product in products if product.latest_lead_time is not None and matcher(product.latest_lead_time))
        max_count = max(max_count, count)
        rows.append({"label": label, "count": count, "share_pct": round((count / total) * 100, 1)})

    for row in rows:
        row["width_pct"] = round((row["count"] / max_count) * 100, 1) if max_count else 0.0
    return rows


def list_business_insight_cards(session: Session) -> list[dict[str, str]]:
    overview = get_business_overview(session)
    benchmarks = list_category_benchmarks(session, limit=3)
    cards: list[dict[str, str]] = []

    cards.append(
        {
            "title": "Savings Signal",
            "body": (
                f"${overview['potential_savings']:,.2f} in observable savings is currently available, "
                f"with {overview['discount_coverage_pct']:.1f}% of priced products trading below original list."
            ),
        }
    )
    cards.append(
        {
            "title": "Supply Coverage",
            "body": (
                f"{overview['stock_coverage_pct']:.1f}% of tracked products are currently marked in stock, "
                f"while {overview['long_lead_products']} items show lead times of seven days or more."
            ),
        }
    )
    if overview["top_brand_name"]:
        cards.append(
            {
                "title": "Supplier Concentration",
                "body": (
                    f"{overview['top_brand_name']} represents {overview['top_brand_share_pct']:.1f}% of the observed catalog, "
                    "which is useful for spotting concentration risk or negotiating leverage."
                ),
            }
        )
    if benchmarks:
        top_category = benchmarks[0]
        cards.append(
            {
                "title": "Category Benchmark",
                "body": (
                    f"{top_category['category']} is currently the largest tracked segment with {top_category['product_count']} products "
                    f"and a {top_category['stock_rate_pct']:.1f}% in-stock rate."
                ),
            }
        )
    return cards[:4]
