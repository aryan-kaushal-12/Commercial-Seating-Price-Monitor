from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_item_key: str
    item_desc: str
    brand: str | None
    source_category_name: str
    product_group_desc: str | None
    canonical_link: str
    latest_price: Decimal | None
    latest_price_delta: Decimal | None
    latest_price_delta_pct: Decimal | None
    latest_availability: str | None
    latest_lead_time: int | None
    is_partial_preview: bool
    last_seen_at: datetime


class ProductListOut(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[ProductOut]


class PriceDropOut(BaseModel):
    product_id: int
    item_desc: str
    brand: str | None
    source_category_name: str
    canonical_link: str
    price: Decimal | None
    price_delta: Decimal | None
    price_delta_pct: Decimal | None
    availability_status: str | None
    captured_at: datetime


class PipelineRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_name: str
    status: str
    records_seen: int
    products_upserted: int
    snapshots_inserted: int
    raw_snapshots_inserted: int
    partial_category_count: int
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


class HealthOut(BaseModel):
    status: str
    app_name: str
    database_ok: bool
