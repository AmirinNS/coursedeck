from datetime import UTC, datetime
from pathlib import Path

import pytest

from modules.catalog import import_catalog, load_catalog
from modules.pages import done_slugs

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def content_db(db):
    import_catalog(db, load_catalog(FIXTURES / "catalog.json"), FIXTURES)
    return db


def test_landing_shows_open_course_and_links(client, content_db):
    response = client.get("/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Math for Data Science" in page
    assert "github.com/AmirinNS/coursedeck" in page
    assert "reelhost.amirinns.site" in page
    assert "Data Wrangling" not in page


def test_catalog_shows_terms_and_syllabus(client, content_db):
    page = client.get("/courses").get_data(as_text=True)
    assert client.get("/courses").status_code == 200
    assert "Data Science Curriculum" in page
    assert "Foundations" in page
    assert "Data Analytics" in page
    assert "Later lesson" in page
    assert "Coming later" in page


def test_course_lists_published_lessons_in_order(client, content_db):
    response = client.get("/courses/term1")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert page.index("First lesson") < page.index("Second lesson")
    assert "Weeks 1–2" in page
    assert "Later lesson" not in page


def test_unknown_course_and_later_course_return_404(client, content_db):
    assert client.get("/courses/missing").status_code == 404
    assert client.get("/courses/analytics").status_code == 404


def test_lesson_shows_notebook_actions_and_navigation(client, content_db, monkeypatch):
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    response = client.get("/lessons/first")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "First lesson" in page
    assert "$x^2$" in page
    assert "The lesson video is unavailable" in page
    assert 'href="/lessons/first/notebook.ipynb"' in page
    assert "https://colab.research.google.com/github/AmirinNS/coursedeck/blob/main/content/notebooks/first.ipynb" in page
    assert 'href="/lessons/second"' in page
    assert "Sign in to track progress" in page
    assert "Mark as done" not in page
    assert "katex" in page.lower()


def test_lesson_embeds_video_when_available(client, content_db, monkeypatch):
    monkeypatch.setattr(
        "modules.reelhost.embed_url", lambda *args: "https://video.example/embed/first",
    )
    page = client.get("/lessons/first").get_data(as_text=True)
    assert '<iframe src="https://video.example/embed/first"' in page
    assert "The lesson video is unavailable" not in page


def test_unpublished_or_unknown_lesson_returns_404(client, content_db):
    assert client.get("/lessons/later").status_code == 404
    assert client.get("/lessons/missing").status_code == 404


def test_download_refuses_unknown_or_unpublished_lessons(client, content_db):
    assert client.get("/lessons/missing/notebook.ipynb").status_code == 404
    assert client.get("/lessons/later/notebook.ipynb").status_code == 404
    assert client.get("/lessons/first/notebook.ipynb").status_code == 404


def test_download_serves_notebook_from_content_root(client, content_db, monkeypatch):
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(FIXTURES))
    response = client.get("/lessons/first/notebook.ipynb")
    assert response.status_code == 200
    assert response.mimetype == "application/x-ipynb+json"
    assert response.data == (FIXTURES / "notebooks/first.ipynb").read_bytes()


def test_download_refuses_stored_path_traversal(client, content_db):
    content_db.lessons.update_one(
        {"slug": "first"}, {"$set": {"notebook_path": "../catalog.json"}},
    )
    assert client.get("/lessons/first/notebook.ipynb").status_code == 404


def test_signed_in_course_shows_done_ticks(content_db, logged_in_client):
    content_db.progress.insert_one({
        "user_id": content_db.users.find_one()["_id"],
        "lesson_slug": "first", "done_at": datetime.now(UTC),
    })
    assert "user@example.com" in logged_in_client.get("/").get_data(as_text=True)
    assert done_slugs(content_db, content_db.users.find_one()["_id"]) == {"first"}
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    tick_lines = [line.strip() for line in page.splitlines() if "tick" in line or "lessons done" in line]
    assert 'aria-label="Done"' in page, tick_lines
    assert "1 of 2 lessons done" in page
