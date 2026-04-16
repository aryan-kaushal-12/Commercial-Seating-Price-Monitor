from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def to_timezone(value: datetime | None, timezone_name: str) -> datetime | None:
    if value is None:
        return None

    timezone = ZoneInfo(timezone_name)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(timezone)


def format_display_time(value: datetime | None, timezone_name: str) -> str:
    localized = to_timezone(value, timezone_name)
    if localized is None:
        return "N/A"
    return localized.strftime("%Y-%m-%d %I:%M %p %Z")
