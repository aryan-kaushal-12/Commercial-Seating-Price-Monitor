from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import Settings, TrackedCategory
from app.time import utc_now


class ScraperError(Exception):
    pass


class FetchError(ScraperError):
    pass


class ParseError(ScraperError):
    pass


@dataclass
class CategoryScrapeResult:
    category: TrackedCategory
    source_url: str
    fetched_at: datetime
    html_hash: str
    products: list[dict[str, Any]]
    total_items: int
    preview_items: int
    less_than_50: bool
    show_more: bool
    partial_preview: bool
    truncated_groups: list[dict[str, Any]]
    page_offsets: list[int]


def build_page_offsets(total_items: int, page_size: int) -> list[int]:
    if total_items <= 0:
        return [0]
    return list(range(0, total_items, page_size))


class GlobalIndustrialScraper:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = httpx.Client(
            follow_redirects=True,
            timeout=settings.request_timeout_seconds,
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
        )

    def close(self) -> None:
        self.client.close()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type((httpx.HTTPError, FetchError)),
        reraise=True,
    )
    def _fetch_html_http(self, url: str) -> str:
        response = self.client.get(url)
        if response.status_code >= 400:
            raise FetchError(f"Fetch failed with status {response.status_code} for {url}")
        return response.text

    def _candidate_browser_paths(self) -> list[str]:
        configured = self.settings.browser_executable_path
        candidates = [
            configured,
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        ]
        return [path for path in candidates if path]

    def _resolve_browser_executable(self) -> str | None:
        for path in self._candidate_browser_paths():
            if os.path.exists(path):
                return path
        return None

    def _fetch_html_browser(self, url: str) -> str:
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - depends on local install
            raise FetchError(
                "HTTP scraping was blocked and browser fallback is unavailable. "
                "Run `uv sync --extra dev --cache-dir .uv-cache` to install Playwright."
            ) from exc

        executable_path = self._resolve_browser_executable()

        try:
            with sync_playwright() as playwright:
                launch_kwargs: dict[str, Any] = {"headless": self.settings.playwright_headless}
                if executable_path:
                    launch_kwargs["executable_path"] = executable_path

                browser = playwright.chromium.launch(**launch_kwargs)
                try:
                    context = browser.new_context(
                        user_agent=self.settings.user_agent,
                        locale="en-US",
                        viewport={"width": 1440, "height": 1024},
                        extra_http_headers={
                            "Accept-Language": "en-US,en;q=0.9",
                            "Cache-Control": "no-cache",
                            "Pragma": "no-cache",
                        },
                    )
                    page = context.new_page()
                    page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=int(self.settings.request_timeout_seconds * 1000),
                    )
                    page.locator("script#__NEXT_DATA__").wait_for(
                        state="attached",
                        timeout=int(self.settings.request_timeout_seconds * 1000)
                    )
                    page.wait_for_function(
                        "() => { const el = document.querySelector('script#__NEXT_DATA__'); return !!(el && el.textContent && el.textContent.trim().length > 0); }",
                        timeout=int(self.settings.request_timeout_seconds * 1000),
                    )
                    page.wait_for_timeout(self.settings.playwright_wait_after_load_ms)
                    return page.content()
                finally:
                    browser.close()
        except (PlaywrightError, PlaywrightTimeoutError) as exc:
            browser_hint = (
                f" using browser at {executable_path}"
                if executable_path
                else " using Playwright's default Chromium"
            )
            raise FetchError(f"Browser fallback failed for {url}{browser_hint}: {exc}") from exc

    def fetch_html(self, url: str) -> str:
        strategy = self.settings.fetch_strategy.lower().strip()

        if strategy == "http":
            return self._fetch_html_http(url)

        if strategy in {"browser", "playwright"}:
            return self._fetch_html_browser(url)

        if strategy != "auto":
            raise FetchError(
                f"Unsupported FETCH_STRATEGY '{self.settings.fetch_strategy}'. "
                "Use one of: auto, http, browser."
            )

        try:
            return self._fetch_html_http(url)
        except FetchError as exc:
            return self._fetch_html_browser(url)

    def extract_next_data(self, html: str) -> dict[str, Any]:
        soup = BeautifulSoup(html, "html.parser")
        script = soup.find("script", {"id": "__NEXT_DATA__"})
        if script is None or not script.string:
            raise ParseError("Embedded __NEXT_DATA__ payload was not found in the category page.")
        return json.loads(script.string)

    def _flatten_products(
        self,
        category_details: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        flattened: list[dict[str, Any]] = []
        truncated_groups: list[dict[str, Any]] = []
        seen: set[str] = set()

        direct_products = category_details.get("products") or []
        for record in direct_products:
            item_key = str(record.get("itemKey") or record.get("sku") or record.get("canonicalLink"))
            if item_key and item_key not in seen:
                seen.add(item_key)
                flattened.append(record)

        product_by_groups = category_details.get("productByGroups") or {}
        for group in category_details.get("pgList") or []:
            group_key = str(group.get("productGroupKey"))
            payload_records = product_by_groups.get(group_key) or []
            declared_count = int(group.get("count") or len(payload_records))

            if declared_count > len(payload_records):
                truncated_groups.append(
                    {
                        "group_key": group_key,
                        "group_name": group.get("heading"),
                        "declared_count": declared_count,
                        "payload_count": len(payload_records),
                    }
                )

            for record in payload_records:
                item_key = str(record.get("itemKey") or record.get("sku") or record.get("canonicalLink"))
                if item_key and item_key not in seen:
                    seen.add(item_key)
                    flattened.append(record)

        return flattened, truncated_groups

    def parse_category_page(self, category: TrackedCategory, html: str) -> CategoryScrapeResult:
        next_data = self.extract_next_data(html)
        page_props = next_data["props"]["pageProps"]
        category_details = page_props["categoryDetails"]

        products, truncated_groups = self._flatten_products(category_details)
        total_items = int(category_details.get("totalItems") or len(products))
        preview_items = len(products)
        show_more = bool(category_details.get("showMore"))
        less_than_50 = bool(category_details.get("lessThan50"))
        partial_preview = bool(truncated_groups) or (show_more and preview_items < total_items)

        return CategoryScrapeResult(
            category=category,
            source_url=page_props.get("refUrl") or category.url,
            fetched_at=utc_now(),
            html_hash=hashlib.sha256(html.encode("utf-8")).hexdigest(),
            products=products,
            total_items=total_items,
            preview_items=preview_items,
            less_than_50=less_than_50,
            show_more=show_more,
            partial_preview=partial_preview,
            truncated_groups=truncated_groups,
            page_offsets=build_page_offsets(total_items, self.settings.scrape_page_size),
        )

    def scrape_category(self, category: TrackedCategory) -> CategoryScrapeResult:
        html = self.fetch_html(category.url)
        return self.parse_category_page(category, html)
