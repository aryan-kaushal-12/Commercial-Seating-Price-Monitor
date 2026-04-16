from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import Database
from app.repository import (
    get_business_overview,
    get_dashboard_summary,
    list_availability_insights,
    list_brand_insights,
    list_business_insight_cards,
    list_category_benchmarks,
    list_category_stock_coverage,
    list_discount_opportunities,
    list_filter_values,
    list_lead_time_distribution,
    list_pipeline_runs,
    list_price_histogram,
    list_price_drops,
    list_products,
    list_product_group_insights,
    list_run_volume_history,
    list_top_priced_products,
)
from app.schemas import HealthOut, PipelineRunOut, PriceDropOut, ProductListOut, ProductOut
from app.time import format_display_time


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    database = Database(settings.database_url)
    if settings.auto_create_tables:
        database.create_all()

    templates.env.filters["format_local_dt"] = (
        lambda value: format_display_time(value, settings.display_timezone)
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            database.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    app.state.settings = settings
    app.state.db = database

    def get_db(request: Request) -> Session:
        session = request.app.state.db.session()
        try:
            yield session
        finally:
            session.close()

    @app.get("/", response_class=HTMLResponse)
    def dashboard(
        request: Request,
        page: int = Query(default=1, ge=1),
        category: str | None = Query(default=None),
        brand: str | None = Query(default=None),
        availability: str | None = Query(default=None),
        session: Session = Depends(get_db),
    ) -> HTMLResponse:
        summary = get_dashboard_summary(session)
        total, products = list_products(
            session,
            page=page,
            page_size=settings.dashboard_page_size,
            category=category,
            brand=brand,
            availability=availability,
        )
        price_drops = list_price_drops(session, lookback_days=30, min_drop_pct=Decimal("5.00"), limit=10)
        pipeline_runs = list_pipeline_runs(session, limit=5)
        filters = list_filter_values(session)
        brand_insights = list_brand_insights(session, limit=5)
        availability_insights = list_availability_insights(session)
        product_group_insights = list_product_group_insights(session, limit=5)
        business_overview = get_business_overview(session)
        business_insight_cards = list_business_insight_cards(session)
        category_benchmarks = list_category_benchmarks(session, limit=10)
        category_stock_coverage = list_category_stock_coverage(session, limit=6)
        lead_time_distribution = list_lead_time_distribution(session)
        price_histogram = list_price_histogram(session, bucket_count=6)
        run_volume_history = list_run_volume_history(session, limit=7)
        top_priced_products = list_top_priced_products(session, limit=6)
        discount_opportunities = list_discount_opportunities(session, limit=6)

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "request": request,
                "settings": settings,
                "summary": summary,
                "products": products,
                "products_total": total,
                "price_drops": price_drops,
                "pipeline_runs": pipeline_runs,
                "filters": filters,
                "brand_insights": brand_insights,
                "availability_insights": availability_insights,
                "product_group_insights": product_group_insights,
                "business_overview": business_overview,
                "business_insight_cards": business_insight_cards,
                "category_benchmarks": category_benchmarks,
                "category_stock_coverage": category_stock_coverage,
                "lead_time_distribution": lead_time_distribution,
                "price_histogram": price_histogram,
                "run_volume_history": run_volume_history,
                "top_priced_products": top_priced_products,
                "discount_opportunities": discount_opportunities,
                "selected_filters": {
                    "category": category or "",
                    "brand": brand or "",
                    "availability": availability or "",
                },
                "page": page,
                "page_size": settings.dashboard_page_size,
            },
        )

    @app.get("/api/products", response_model=ProductListOut)
    def api_products(
        page: int = Query(default=1, ge=1),
        category: str | None = Query(default=None),
        brand: str | None = Query(default=None),
        availability: str | None = Query(default=None),
        session: Session = Depends(get_db),
    ) -> ProductListOut:
        total, items = list_products(
            session,
            page=page,
            page_size=settings.dashboard_page_size,
            category=category,
            brand=brand,
            availability=availability,
        )
        return ProductListOut(
            page=page,
            page_size=settings.dashboard_page_size,
            total=total,
            items=[ProductOut.model_validate(item) for item in items],
        )

    @app.get("/api/price-drops", response_model=list[PriceDropOut])
    def api_price_drops(
        lookback_days: int = Query(default=7, ge=1, le=90),
        min_drop_pct: Decimal = Query(default=Decimal("5.00")),
        session: Session = Depends(get_db),
    ) -> list[PriceDropOut]:
        items = list_price_drops(
            session,
            lookback_days=lookback_days,
            min_drop_pct=min_drop_pct,
            limit=50,
        )
        return [PriceDropOut.model_validate(item) for item in items]

    @app.get("/api/pipeline-runs", response_model=list[PipelineRunOut])
    def api_pipeline_runs(
        limit: int = Query(default=20, ge=1, le=100),
        session: Session = Depends(get_db),
    ) -> list[PipelineRunOut]:
        return [PipelineRunOut.model_validate(run) for run in list_pipeline_runs(session, limit=limit)]

    @app.get("/health", response_model=HealthOut)
    def health(session: Session = Depends(get_db)) -> HealthOut:
        database_ok = bool(session.execute(text("SELECT 1")).scalar())
        return HealthOut(status="ok", app_name=settings.app_name, database_ok=database_ok)

    return app


def create_default_app() -> FastAPI:
    return create_app()
