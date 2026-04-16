from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, JSON, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.time import utc_now


class RunStatus(str, enum.Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    RUNNING = "running"


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=RunStatus.RUNNING.value)
    categories_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    records_seen: Mapped[int] = mapped_column(nullable=False, default=0)
    products_upserted: Mapped[int] = mapped_column(nullable=False, default=0)
    snapshots_inserted: Mapped[int] = mapped_column(nullable=False, default=0)
    raw_snapshots_inserted: Mapped[int] = mapped_column(nullable=False, default=0)
    partial_category_count: Mapped[int] = mapped_column(nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))


class RawProductSnapshot(Base):
    __tablename__ = "raw_product_snapshots"
    __table_args__ = (UniqueConstraint("run_id", "source_item_key", name="uq_raw_snapshot_run_item"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("pipeline_runs.id"), nullable=False)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    category_slug: Mapped[str] = mapped_column(String(128), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_item_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    parse_status: Mapped[str] = mapped_column(String(24), nullable=False, default="parsed")
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)


class SourceProduct(Base):
    __tablename__ = "source_products"
    __table_args__ = (UniqueConstraint("source_name", "source_item_key", name="uq_source_product_key"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_item_key: Mapped[str] = mapped_column(String(128), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(128))
    manufacturer_part_number: Mapped[str | None] = mapped_column(String(128))
    canonical_link: Mapped[str] = mapped_column(Text, nullable=False)
    item_desc: Mapped[str] = mapped_column(Text, nullable=False)
    standard_description: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(String(128))
    source_category_slug: Mapped[str] = mapped_column(String(128), nullable=False)
    source_category_name: Mapped[str] = mapped_column(String(256), nullable=False)
    source_category_url: Mapped[str] = mapped_column(Text, nullable=False)
    product_group_desc: Mapped[str | None] = mapped_column(String(256))
    availability_status: Mapped[str | None] = mapped_column(String(64))
    availability_detail: Mapped[str | None] = mapped_column(Text)
    image_ref: Mapped[str | None] = mapped_column(String(256))
    hero_attributes_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    latest_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latest_price_original: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latest_price_catalog: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latest_price_overstock: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latest_price_delta: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    latest_price_delta_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    latest_lead_time: Mapped[int | None]
    latest_availability: Mapped[str | None] = mapped_column(String(64))
    latest_availability_detail: Mapped[str | None] = mapped_column(Text)
    is_partial_preview: Mapped[bool] = mapped_column(nullable=False, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    last_scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"
    __table_args__ = (UniqueConstraint("product_id", "run_id", name="uq_price_snapshot_product_run"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("source_products.id"), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("pipeline_runs.id"), nullable=False)
    raw_payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_original: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_catalog: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_overstock: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_sale: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_map: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    availability_status: Mapped[str | None] = mapped_column(String(64))
    availability_detail: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None]
    price_delta: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_delta_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    is_price_drop: Mapped[bool] = mapped_column(nullable=False, default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False, server_default=func.now())
