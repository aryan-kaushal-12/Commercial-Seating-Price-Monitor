from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_CATEGORY_URLS = [
    "https://www.globalindustrial.com/c/office/seating/task_desk_chairs_1/special_purpose_chairs/cleanroom_chairs",
]


@dataclass(frozen=True)
class TrackedCategory:
    slug: str
    name: str
    url: str


def _slug_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1].replace("_", "-")


def _title_from_slug(slug: str) -> str:
    return slug.replace("-", " ").title()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Commercial Seating Price Monitor"
    environment: str = "development"
    display_timezone: str = "Asia/Kolkata"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/seating_monitor"
    source_name: str = "global_industrial"
    category_urls_raw: str = ",".join(DEFAULT_CATEGORY_URLS)
    request_timeout_seconds: float = 30.0
    scrape_page_size: int = 48
    dashboard_page_size: int = 25
    auto_create_tables: bool = True
    allow_partial_category_previews: bool = True
    fetch_strategy: str = "auto"
    browser_executable_path: str | None = None
    playwright_headless: bool = True
    playwright_wait_after_load_ms: int = 1500
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
    )

    def categories(self) -> list[TrackedCategory]:
        categories: list[TrackedCategory] = []
        for raw_url in self.category_urls_raw.split(","):
            url = raw_url.strip()
            if not url:
                continue
            slug = _slug_from_url(url)
            categories.append(TrackedCategory(slug=slug, name=_title_from_slug(slug), url=url))
        return categories


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
