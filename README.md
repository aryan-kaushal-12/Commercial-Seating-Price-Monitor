# Commercial Seating Price Monitor

Commercial Seating Price Monitor is a lightweight B2B price-monitoring pipeline for procurement teams. It collects commercial seating product data from Global Industrial, stores cleaned product records plus raw snapshots in Postgres, tracks historical price changes over time, and exposes the results through a FastAPI dashboard and JSON API.

This repository is intentionally scoped for an assignment-style build: one supplier, a focused product domain, historical price tracking, and a dashboard that highlights procurement, pricing, and supply-risk signals.

## Problem Being Solved

Procurement and operations teams often need answers to questions like:

- Which products dropped in price recently?
- Which items are in stock versus delayed?
- Which categories carry the highest supply risk?
- Where are the best short-term savings opportunities?

Without a monitoring layer, teams usually answer those questions manually by revisiting supplier websites, copying prices into spreadsheets, and losing historical context between checks.

This project solves that by:

- collecting supplier catalog data automatically
- keeping both raw and cleaned records for traceability
- storing historical price snapshots for change tracking
- surfacing business-facing insights through a dashboard a non-technical user could actually use

## Business Interface

The primary business-facing interface is the FastAPI dashboard at `/`.

It is designed for a realistic business user such as a procurement analyst, sourcing lead, or operations manager. The dashboard highlights:

- savings opportunity
- stock coverage
- lead-time exposure
- category benchmarks
- product-level pricing and availability

The project also exposes supporting API endpoints:

- `GET /api/products`
- `GET /api/price-drops`
- `GET /api/pipeline-runs`
- `GET /health`

## What the Project Does

- Scrapes commercial seating category pages from Global Industrial
- Normalizes price, brand, availability, lead time, and product metadata
- Stores raw supplier payloads for auditability
- Upserts the latest product state into Postgres
- Appends historical price snapshots for change tracking
- Serves a FastAPI dashboard with business-oriented insights
- Exposes JSON endpoints for downstream consumption

## Core Data Model

The main tables are:

- `pipeline_runs`: one row per ingestion run
- `raw_product_snapshots`: immutable raw records captured from the source
- `source_products`: latest cleaned state for each tracked product
- `price_snapshots`: historical price and availability observations

## Tech Stack

- Python 3.12+
- FastAPI
- SQLAlchemy
- Postgres
- `httpx` + `BeautifulSoup`
- Playwright fallback for blocked supplier pages
- Jinja templates for the dashboard

## Prerequisites

You need:

- Python 3.12 or newer
- `uv` installed
- Postgres, either:
  - local Postgres
  - Neon Postgres
  - the included Docker Compose Postgres service

Optional but recommended for local scraping:

- Microsoft Edge or another Chromium-based browser if the supplier returns `403`

## Steps To Run The Project Locally

The simplest local path is:

1. Create `.env`
2. Point `DATABASE_URL` at Postgres
3. Install dependencies
4. Run the pipeline once
5. Start the FastAPI app

### 1. Create `.env`

Copy the example file:

```powershell
Copy-Item .env.example .env
```

### 2. Update `.env`

At minimum, set:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/seating_monitor
```

If you are using Neon, use your Neon connection string and include SSL:

```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
```

Recommended settings for the current source:

```env
ALLOW_PARTIAL_CATEGORY_PREVIEWS=true
FETCH_STRATEGY=auto
```

If you want browser fallback on Windows with Edge:

```env
BROWSER_EXECUTABLE_PATH=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
PLAYWRIGHT_HEADLESS=true
PLAYWRIGHT_WAIT_AFTER_LOAD_MS=1500
```

### 3. Install Dependencies

```powershell
uv sync --extra dev --cache-dir .uv-cache
```

### 4. Run the Pipeline

This creates tables if needed, scrapes the supplier, and writes data into the database.

```powershell
uv run --cache-dir .uv-cache python -m app.pipeline.cli
```

Expected result:

- a JSON summary printed in the terminal
- `status` should be `success` or `partial`
- product, raw snapshot, and price snapshot rows should be written to Postgres

### 5. Start the Dashboard

```powershell
uv run --cache-dir .uv-cache uvicorn app.main:create_default_app --factory --reload
```

Open:

- Dashboard: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/health`
- Products API: `http://127.0.0.1:8000/api/products`

## Docker Compose Option

If you want local Postgres plus the app in containers:

```bash
docker compose up --build
```

Then run the pipeline inside the app container:

```bash
docker compose exec app python -m app.pipeline.cli
```

Open the dashboard at:

```text
http://localhost:8000
```

## Required Environment Variables

At minimum, configure these before running the project:

- `DATABASE_URL`
- `CATEGORY_URLS_RAW`
- `ALLOW_PARTIAL_CATEGORY_PREVIEWS`
- `FETCH_STRATEGY`

For local browser fallback, you may also need:

- `BROWSER_EXECUTABLE_PATH`
- `PLAYWRIGHT_HEADLESS`
- `PLAYWRIGHT_WAIT_AFTER_LOAD_MS`

## Environment Variables

| Variable | Description |
| --- | --- |
| `APP_NAME` | Dashboard title |
| `ENVIRONMENT` | Environment label, default `development` |
| `DISPLAY_TIMEZONE` | User-facing dashboard timezone, default `Asia/Kolkata` |
| `DATABASE_URL` | Postgres connection string |
| `SOURCE_NAME` | Supplier identifier stored in warehouse tables |
| `CATEGORY_URLS_RAW` | Comma-separated category URLs to scrape |
| `REQUEST_TIMEOUT_SECONDS` | HTTP timeout per request |
| `SCRAPE_PAGE_SIZE` | Pagination size hint |
| `DASHBOARD_PAGE_SIZE` | Number of products shown per page |
| `AUTO_CREATE_TABLES` | Create tables on startup if `true` |
| `ALLOW_PARTIAL_CATEGORY_PREVIEWS` | Accept preview-only category pages when `true` |
| `FETCH_STRATEGY` | `auto`, `http`, or `browser` |
| `BROWSER_EXECUTABLE_PATH` | Local Chromium/Edge executable path for browser fallback |
| `PLAYWRIGHT_HEADLESS` | Run browser fallback headlessly when `true` |
| `PLAYWRIGHT_WAIT_AFTER_LOAD_MS` | Extra wait time after page load before parsing |
| `USER_AGENT` | Browser-style user agent used by the scraper |

## Recommended Defaults

For the current supplier behavior, these settings are the most practical:

```env
DISPLAY_TIMEZONE=Asia/Kolkata
ALLOW_PARTIAL_CATEGORY_PREVIEWS=true
FETCH_STRATEGY=auto
```

Why:

- some Global Industrial category pages expose only preview data
- the app flags these rows as preview-derived instead of pretending they are complete
- `auto` allows the scraper to fall back to a real browser if plain HTTP requests are blocked

## API Endpoints

- `GET /api/products?category=&brand=&availability=&page=`
- `GET /api/price-drops?lookback_days=7&min_drop_pct=5`
- `GET /api/pipeline-runs`
- `GET /health`

## Dashboard Features

The dashboard includes:

- procurement KPI cards
- executive brief insights
- category stock coverage
- lead time exposure
- category benchmark table
- product-level catalog explorer
- price distribution and savings charts
- pipeline health and run history

## Project Structure

```text
app/
  config.py
  db.py
  main.py
  models.py
  repository.py
  schemas.py
  templates/
  static/
  pipeline/
    cli.py
    normalize.py
    scraper.py
    service.py
tests/
.env.example
docker-compose.yml
Dockerfile
```

## Troubleshooting

### 1. `ModuleNotFoundError: No module named 'psycopg2'`

If your `DATABASE_URL` starts with `postgresql://` or `postgres://`, this project normalizes it internally to `postgresql+psycopg://`. Pull the latest code and rerun.

### 2. Pipeline returns `403`

The supplier may block plain HTTP requests. Use:

```env
FETCH_STRATEGY=auto
BROWSER_EXECUTABLE_PATH=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
```

Then rerun:

```powershell
uv run --cache-dir .uv-cache python -m app.pipeline.cli
```

### 3. Pipeline fails with preview-only category errors

Set:

```env
ALLOW_PARTIAL_CATEGORY_PREVIEWS=true
```

Then rerun the pipeline.

### 4. Dashboard is empty

The dashboard only shows data after at least one successful pipeline run. Run:

```powershell
uv run --cache-dir .uv-cache python -m app.pipeline.cli
```

### 5. Latest price change is `N/A`

That is expected on the first successful run. Price deltas need at least two snapshots for comparison.

## Deployment

This repository is prepared for deployment with Render using the included [render.yaml](</C:/Users/ARYAN/Documents/New project/render.yaml>).

Recommended deployment model:

- Render for the web dashboard
- Neon for Postgres
- GitHub Actions for scheduled pipeline refreshes

Files related to deployment:

- [render.yaml](</C:/Users/ARYAN/Documents/New project/render.yaml>) for Render service configuration
- [Dockerfile](</C:/Users/ARYAN/Documents/New project/Dockerfile>) for containerized app startup
- [.github/workflows/daily-refresh.yml](</C:/Users/ARYAN/Documents/New project/.github/workflows/daily-refresh.yml>) for scheduled data refreshes

For deployment, the main interface to expose is:

- `/` for the business-facing dashboard

And the main operational endpoint is:

- `/health`

## Running Tests

```powershell
uv run --cache-dir .uv-cache pytest
```

The test suite covers:

- scraper parsing
- preview detection
- normalization and delta logic
- pipeline behavior
- dashboard/API smoke tests

## Notes

- This implementation is intentionally narrow and realistic rather than overbuilt.
- The source is not perfectly structured, so the pipeline stores raw snapshots for traceability.
- Preview-derived products are explicitly flagged in both the database and the UI.
- Historical price tracking is append-only so price movement remains measurable over time.
