# Shared helper functions. Pure, stateless, imported wherever needed.
from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def utcnow():
    """Timezone-aware current UTC timestamp."""
    return datetime.now(UTC)


def local_date(value, timezone_name):
    """Convert a stored UTC datetime to the site's time zone."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(ZoneInfo(timezone_name))
