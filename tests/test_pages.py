from datetime import UTC, datetime
from pathlib import Path

import pytest

from coursedeck import app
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


def test_progress_routes_require_login(client, content_db):
    assert content_db.progress.count_documents({}) == 0
    assert client.post("/lessons/first/done").status_code == 302
    assert client.post("/lessons/first/undone").status_code == 302


def test_done_visit_progress_and_resume(logged_in_client, content_db, monkeypatch):
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    monkeypatch.setattr("coursedeck.config.QUIZ_DIR", str(FIXTURES / "quizzes"))
    user_id = content_db.users.find_one()["_id"]
    assert logged_in_client.get("/lessons/second").status_code == 200
    assert done_slugs(content_db, user_id) == set()
    response = logged_in_client.post("/lessons/second/done")
    assert response.status_code == 200
    assert response.get_json()["done"] is True
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    assert "1 of 2 lessons done" in page
    assert "Continue: Second lesson" in page
    assert "aria-valuenow=\"50\"" in page
    revisit = logged_in_client.get("/lessons/second").get_data(as_text=True)
    assert 'action="/lessons/second/undone"' in revisit
    assert 'aria-pressed="true"' in revisit
    logged_in_client.post("/lessons/second/undone")
    assert done_slugs(content_db, user_id) == set()
    assert content_db.progress.find_one({"lesson_slug": "second"})["last_visit_at"]
    assert "Continue: Second lesson" in logged_in_client.get("/").get_data(as_text=True)


def test_progress_post_rejects_unknown_lesson(logged_in_client, content_db):
    assert logged_in_client.post("/lessons/missing/done").status_code == 404


def test_quiz_answers_hidden_then_graded_and_best_kept(client, logged_in_client, content_db, monkeypatch):
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    monkeypatch.setattr("coursedeck.config.QUIZ_DIR", str(FIXTURES / "quizzes"))
    before = client.get("/lessons/first").get_data(as_text=True)
    assert "Check your understanding" in before
    assert "Squaring multiplies x by itself" not in before
    assert '"answer"' not in before
    answers = {"answer_0": "1", "answer_1": "0", "answer_2": "2"}
    result = logged_in_client.post("/lessons/first/quiz", data=answers).get_data(as_text=True)
    assert "3 / 3" in result
    assert "Squaring multiplies x by itself" in result
    result = logged_in_client.post("/lessons/first/quiz", data={"answer_0": "99"}).get_data(as_text=True)
    assert "0 / 3" in result
    saved = content_db.quiz_results.find_one({"lesson_slug": "first"})
    assert saved["best"] == 3
    assert saved["attempts"] == 2
    assert "Check your understanding" not in client.get("/lessons/second").get_data(as_text=True)


def test_visitor_can_submit_quiz_without_saving(client, content_db, monkeypatch):
    monkeypatch.setattr("coursedeck.config.QUIZ_DIR", str(FIXTURES / "quizzes"))
    page = client.post(
        "/lessons/first/quiz",
        data={"answer_0": "1", "answer_1": "0", "answer_2": "2"},
    ).get_data(as_text=True)
    assert "3 / 3" in page
    assert "Sign in to keep your best score" in page
    assert content_db.quiz_results.count_documents({}) == 0


def test_progress_post_requires_csrf(db, content_db):
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        with app.test_client() as csrf_client:
            page = csrf_client.get("/login").get_data(as_text=True)
            assert 'name="csrf_token"' in page
            assert csrf_client.post("/lessons/first/done").status_code == 400
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
