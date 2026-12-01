"""Server-side reelhost signed links, cached in Mongo. Never raises."""
import json
import logging
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from sources import config
from sources.functions import utcnow

logger = logging.getLogger(__name__)
REQUEST_TIMEOUT = 5
CACHE_MARGIN = timedelta(minutes=10)


def _valid_cache(db, video_id):
    cached = db.video_links.find_one({"video_id": video_id})
    if cached and isinstance(cached.get("expires_at"), datetime):
        expires_at = cached["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at > utcnow() + CACHE_MARGIN and isinstance(cached.get("url"), str):
            return cached["url"]
    return None


def embed_url(db, video_id, opener=urlopen):
    """Return a signed embed URL, or None with one log line on failure."""
    if not video_id or not config.REELHOST_API_KEY:
        logger.warning("Video unavailable: missing video id or REELHOST_API_KEY")
        return None
    db.video_links.create_index("video_id", unique=True)
    cached = _valid_cache(db, video_id)
    if cached:
        return cached
    request = Request(
        f"{config.REELHOST_URL.rstrip('/')}/api/v1/videos/{quote(str(video_id), safe='')}/links",
        data=json.dumps({"expires_in": 7200}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config.REELHOST_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with opener(request, timeout=REQUEST_TIMEOUT) as response:
            payload = json.load(response)
        url = payload["embed_url"]
        if not isinstance(url, str) or not url:
            raise ValueError("missing embed_url")
        db.video_links.update_one(
            {"video_id": video_id},
            {"$set": {
                "video_id": video_id,
                "url": url,
                "expires_at": utcnow() + timedelta(seconds=7200),
            }},
            upsert=True,
        )
        return url
    except (OSError, URLError, HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Video %s unavailable: %s", video_id, exc)
        return None
