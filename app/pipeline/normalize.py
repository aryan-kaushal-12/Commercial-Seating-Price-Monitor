from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.config import Settings, TrackedCategory


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = html.unescape(str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def normalize_money(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def hero_attributes_to_dict(attributes: list[dict[str, Any]] | None) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for attribute in attributes or []:
        key = clean_text(attribute.get("systemName") or attribute.get("name"))
        value = clean_text(attribute.get("value"))
        if key and value:
            normalized[key] = value
    return normalized


def split_availability(raw_payload: dict[str, Any]) -> tuple[str | None, str | None]:
    status_blob = clean_text(raw_payload.get("availability") or raw_payload.get("availabilityGTM"))
    detail = clean_text(raw_payload.get("availabilityGTM") or raw_payload.get("availbilityHoverMsg"))
    if not status_blob:
        return None, detail
    status = status_blob.split("|", 1)[0].strip()
    return status or None, detail


def compute_price_delta(
    previous_price: Decimal | None,
    current_price: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    if previous_price is None or current_price is None:
        return None, None
    delta = (current_price - previous_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if previous_price == 0:
        return delta, None
    pct = ((delta / previous_price) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return delta, pct


@dataclass
class NormalizedProduct:
    source_name: str
    source_item_key: str
    sku: str | None
    manufacturer_part_number: str | None
    canonical_link: str
    item_desc: str
    standard_description: str | None
    brand: str | None
    source_category_slug: str
    source_category_name: str
    source_category_url: str
    product_group_desc: str | None
    availability_status: str | None
    availability_detail: str | None
    image_ref: str | None
    hero_attributes: dict[str, str]
    metadata: dict[str, Any]
    latest_price: Decimal | None
    latest_price_original: Decimal | None
    latest_price_catalog: Decimal | None
    latest_price_overstock: Decimal | None
    latest_price_sale: Decimal | None
    latest_price_map: Decimal | None
    latest_lead_time: int | None
    scraped_at: datetime
    is_partial_preview: bool
    raw_payload: dict[str, Any]
    raw_payload_hash: str


def normalize_product_payload(
    settings: Settings,
    category: TrackedCategory,
    raw_payload: dict[str, Any],
    scraped_at: datetime,
    is_partial_preview: bool,
) -> NormalizedProduct:
    hero_attributes = hero_attributes_to_dict(raw_payload.get("heroAttributes"))
    availability_status, availability_detail = split_availability(raw_payload)
    brand = clean_text(raw_payload.get("brand")) or hero_attributes.get("attr_brand")

    item_desc = clean_text(raw_payload.get("itemDesc")) or clean_text(raw_payload.get("standardDescription"))
    canonical_link = clean_text(raw_payload.get("canonicalLink"))
    source_item_key = clean_text(raw_payload.get("itemKey") or raw_payload.get("sku") or canonical_link)

    if not item_desc or not canonical_link or not source_item_key:
        raise ValueError("The raw product payload is missing a required identifier or description.")

    payload_hash = hashlib.sha256(
        json.dumps(raw_payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    return NormalizedProduct(
        source_name=settings.source_name,
        source_item_key=source_item_key,
        sku=clean_text(raw_payload.get("sku")),
        manufacturer_part_number=clean_text(raw_payload.get("manufacturerPartNumber")),
        canonical_link=canonical_link,
        item_desc=item_desc,
        standard_description=clean_text(raw_payload.get("standardDescription")),
        brand=brand,
        source_category_slug=category.slug,
        source_category_name=category.name,
        source_category_url=category.url,
        product_group_desc=clean_text(raw_payload.get("prodGroupDesc")),
        availability_status=availability_status,
        availability_detail=availability_detail,
        image_ref=clean_text(raw_payload.get("image")),
        hero_attributes=hero_attributes,
        metadata=raw_payload.get("metadata") or {},
        latest_price=normalize_money(raw_payload.get("price")),
        latest_price_original=normalize_money(raw_payload.get("priceOriginal")),
        latest_price_catalog=normalize_money(raw_payload.get("priceCatalog")),
        latest_price_overstock=normalize_money(raw_payload.get("priceOverstock")),
        latest_price_sale=normalize_money(raw_payload.get("priceSale")),
        latest_price_map=normalize_money(raw_payload.get("priceMap")),
        latest_lead_time=raw_payload.get("leadTime"),
        scraped_at=scraped_at,
        is_partial_preview=is_partial_preview,
        raw_payload=raw_payload,
        raw_payload_hash=payload_hash,
    )
