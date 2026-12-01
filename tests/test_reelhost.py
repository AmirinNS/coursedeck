import json
from datetime import UTC, datetime, timedelta

import pytest

from modules import reelhost


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_embed_url_posts_signed_link_and_caches(db, monkeypatch, caplog):
    monkeypatch.setattr(reelhost.config, "REELHOST_API_KEY", "test-key")
    monkeypatch.setattr(reelhost.config, "REELHOST_URL", "https://video.example")
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return FakeResponse({"embed_url": "https://video.example/embed/first"})

    url = reelhost.embed_url(db, "first", opener=opener)
    assert url == "https://video.example/embed/first"
    request, timeout = calls[0]
    assert request.full_url == "https://video.example/api/v1/videos/first/links"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer test-key"
    assert json.loads(request.data) == {"expires_in": 7200}
    assert timeout == 5
    assert db.video_links.index_information()["video_id_1"]["unique"] is True
    cached = db.video_links.find_one({"video_id": "first"})
    assert cached["url"] == url
    expires_at = cached["expires_at"].replace(tzinfo=UTC)
    assert expires_at > datetime.now(UTC) + timedelta(hours=1)

    assert reelhost.embed_url(db, "first", opener=opener) == url
    assert len(calls) == 1
    assert not caplog.records


def test_cache_refreshes_ten_minutes_before_expiry(db, monkeypatch):
    monkeypatch.setattr(reelhost.config, "REELHOST_API_KEY", "test-key")
    now = datetime(2026, 12, 1, tzinfo=UTC)
    monkeypatch.setattr(reelhost, "utcnow", lambda: now)
    db.video_links.insert_one({
        "video_id": "first", "url": "https://video.example/old",
        "expires_at": now + timedelta(minutes=9),
    })
    calls = []

    def opener(request, timeout):
        calls.append(request)
        return FakeResponse({"embed_url": "https://video.example/new"})

    assert reelhost.embed_url(db, "first", opener=opener) == "https://video.example/new"
    assert len(calls) == 1


@pytest.mark.parametrize("video_id,key", [(None, "key"), ("", "key"), ("first", None)])
def test_missing_video_or_key_returns_none(db, monkeypatch, caplog, video_id, key):
    monkeypatch.setattr(reelhost.config, "REELHOST_API_KEY", key)

    def opener(request, timeout):
        raise AssertionError("HTTP should not be called")

    assert reelhost.embed_url(db, video_id, opener=opener) is None
    assert len(caplog.records) == 1
    assert db.video_links.count_documents({}) == 0


@pytest.mark.parametrize("failure", ["timeout", "unreachable", "bad_json", "bad_response"])
def test_reelhost_failures_return_none_and_log_once(db, monkeypatch, caplog, failure):
    monkeypatch.setattr(reelhost.config, "REELHOST_API_KEY", "test-key")

    def opener(request, timeout):
        if failure == "timeout":
            raise TimeoutError("timed out")
        if failure == "unreachable":
            raise OSError("connection refused")
        if failure == "bad_json":
            return FakeResponse({})
        return FakeResponse({"embed_url": ""})

    assert reelhost.embed_url(db, "first", opener=opener) is None
    assert len(caplog.records) == 1
    assert db.video_links.count_documents({}) == 0
