import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import nbformat
import pytest

from coursedeck import app
from modules import pages
from modules.catalog import import_catalog
from modules.content import discover
from modules.lite import prepare_contents
from modules.pages import done_slugs
from modules.progress import course_progress, mark_done, record_visit, resume_lesson
from modules.site import load_site

FIXTURES = Path(__file__).parent / "fixtures"
LITE_BASE_URL = "https://lite.localhost"


@pytest.fixture
def content_db(db, monkeypatch):
    import_catalog(db, discover(FIXTURES), FIXTURES)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(FIXTURES))
    return db


@pytest.fixture
def lite_build(tmp_path, monkeypatch):
    build = tmp_path / "build"
    prepare_contents(FIXTURES, build / "files")
    (build / "notebooks").mkdir()
    (build / "notebooks/index.html").write_text("<title>JupyterLite</title>")
    link = tmp_path / "lite-dist"
    link.symlink_to(build, target_is_directory=True)
    monkeypatch.setattr("coursedeck.config.LITE_DIR", str(link))
    monkeypatch.setattr("coursedeck.config.LITE_HOST", "lite.localhost")
    return build


def test_lite_link_precedes_colab_in_both_notebook_action_groups(
    client, content_db, lite_build, tmp_path, monkeypatch
):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    manifest = content / "site.json"
    site = json.loads(manifest.read_text())
    site["colab_repo"] = "owner/repo/main"
    manifest.write_text(json.dumps(site))
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(content))
    response = client.get("/lessons/first")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    browser_link = (
        f'href="{LITE_BASE_URL}/notebooks/index.html?path=first.ipynb" '
        'target="_blank" rel="noopener">Open in browser'
        '<span class="visually-hidden"> (opens in a new tab)</span>'
    )
    for group in ('class="overflow-menu"', 'class="notebook-files"'):
        actions = page.split(group, 1)[1].split("</div>", 1)[0]
        assert actions.index(browser_link) < actions.index("Open in Colab")


@pytest.mark.parametrize("missing", ["file", "host"])
def test_lite_link_is_hidden_without_a_file_or_host(
    client, content_db, lite_build, monkeypatch, missing
):
    if missing == "file":
        (lite_build / "files/first.ipynb").unlink()
    else:
        monkeypatch.setattr("coursedeck.config.LITE_HOST", None)
    response = client.get("/lessons/first")
    assert response.status_code == 200
    assert "Open in browser" not in response.get_data(as_text=True)


def test_lite_link_is_hidden_for_pymongo_lesson(
    client, db, lite_build, tmp_path, monkeypatch
):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    source = content / "courses/term1/lessons/02-second/lesson.ipynb"
    notebook = nbformat.read(source, as_version=4)
    notebook.cells.append(nbformat.v4.new_code_cell("from pymongo import MongoClient"))
    nbformat.write(notebook, source)
    import_catalog(db, discover(content), content)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(content))
    build = tmp_path / "pymongo-build"
    prepare_contents(content, build / "files")
    monkeypatch.setattr("coursedeck.config.LITE_DIR", str(build))

    response = client.get("/lessons/second")
    assert response.status_code == 200
    assert "Open in browser" not in response.get_data(as_text=True)
    assert "Open in browser" in client.get("/lessons/first").get_data(as_text=True)


def test_app_cookie_domains_are_unset(app):
    assert app.config.get("SESSION_COOKIE_DOMAIN") is None
    assert app.config.get("REMEMBER_COOKIE_DOMAIN") is None


def test_lite_host_serves_build_files_and_heartbeat(client, lite_build):
    root = client.get("/", base_url=LITE_BASE_URL)
    assert root.status_code == 302
    assert root.headers["Location"] == "/notebooks/index.html"

    index = client.get("/notebooks/index.html", base_url=LITE_BASE_URL)
    assert index.status_code == 200
    assert index.data == b"<title>JupyterLite</title>"

    heartbeat = client.get("/api/service-worker-heartbeat", base_url=LITE_BASE_URL)
    assert heartbeat.status_code == 200
    assert heartbeat.data == b"ok"

    for response in (root, index, heartbeat):
        assert response.headers["X-Robots-Tag"] == "noindex"
        assert "Set-Cookie" not in response.headers


def test_lite_host_rejects_app_routes_directories_and_path_escapes(
    protected_client, content_db, lite_build, tmp_path
):
    outside = tmp_path / "coursedeck.py"
    outside.write_text("outside the build")
    (lite_build / "escape.py").symlink_to(outside)

    for path in (
        "/login", "/lessons/first", "/notebooks", "/%2e%2e/coursedeck.py", "/escape.py",
    ):
        response = protected_client.get(path, base_url=LITE_BASE_URL)
        assert response.status_code == 404
        assert response.mimetype == "text/plain"
        assert response.headers["X-Robots-Tag"] == "noindex"
        assert "Set-Cookie" not in response.headers
    assert protected_client.post("/login", base_url=LITE_BASE_URL).status_code == 404


def test_main_host_does_not_serve_lite_build(client, lite_build):
    for path in (
        "/notebooks/index.html", "/files/first.ipynb", "/api/service-worker-heartbeat",
    ):
        assert client.get(path).status_code == 404


def test_landing_shows_open_course_and_links(client, content_db):
    response = client.get("/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Second Course Site" in page
    assert "github.com/AmirinNS/coursedeck" in page
    assert "reelhost.amirinns.site" in page
    assert "Data Wrangling" not in page


def test_catalog_shows_standalone_courses_without_archival_courses(client, content_db):
    page = client.get("/courses").get_data(as_text=True)
    assert client.get("/courses").status_code == 200
    assert "Course catalog" in page
    assert "Math for Data Science" in page
    assert "Data Wrangling" not in page
    assert "Later lesson" not in page
    assert "Term" not in page
    assert "Beginner" in page
    assert "4 hours" in page
    assert "2 lessons" in page
    assert "Vectors, matrices and probability." in page


def test_catalog_omits_missing_optional_course_metadata(client, content_db):
    content_db.courses.update_one(
        {"slug": "term1"},
        {"$unset": {"summary": "", "level": "", "hours": ""}},
    )
    page = client.get("/courses").get_data(as_text=True)
    assert "Math for Data Science" in page
    assert "2 lessons" in page
    assert "Beginner" not in page
    assert "4 hours" not in page
    assert "None" not in page


def test_course_page_shows_recommendation_only_while_target_is_published(
    client, content_db
):
    content_db.courses.update_one(
        {"slug": "term1"}, {"$set": {"recommended_next": "analytics"}}
    )
    content_db.courses.update_one(
        {"slug": "analytics"}, {"$set": {"published": True}}
    )
    page = client.get("/courses/term1").get_data(as_text=True)
    assert "Recommended next" in page
    assert 'href="/courses/analytics"' in page
    assert "4 hours" in page
    assert "Start course" in page
    content_db.courses.update_one(
        {"slug": "analytics"}, {"$set": {"published": False}}
    )
    assert "Recommended next" not in client.get("/courses/term1").get_data(
        as_text=True
    )


def test_completed_course_card_and_course_action(logged_in_client, content_db):
    user_id = content_db.users.find_one()["_id"]
    mark_done(content_db, user_id, "first")
    mark_done(content_db, user_id, "second")
    catalog = logged_in_client.get("/courses").get_data(as_text=True)
    assert "✓ Completed" in catalog
    course = logged_in_client.get("/courses/term1").get_data(as_text=True)
    assert "2 of 2 lessons done" in course
    assert "Review lessons" in course


def test_course_cards_use_catalog_order_lesson_counts_and_progress(
    logged_in_client, content_db
):
    user_id = content_db.users.find_one()["_id"]
    mark_done(content_db, user_id, "first")
    cards = pages.course_cards(content_db, user_id)
    assert [card["slug"] for card in cards] == ["term1"]
    assert cards[0]["lesson_count"] == 2
    assert cards[0]["counts"] == {"done": 1, "total": 2}
    assert pages.course_cards(content_db)[0]["lesson_count"] == 2
    assert "counts" not in pages.course_cards(content_db)[0]


def test_recommended_next_requires_a_published_target(content_db):
    course = content_db.courses.find_one({"slug": "analytics"})
    content_db.courses.update_one(
        {"slug": "term1"}, {"$set": {"recommended_next": "analytics"}}
    )
    source = content_db.courses.find_one({"slug": "term1"})
    assert pages.recommended_next(content_db, source) is None
    content_db.courses.update_one(
        {"slug": "analytics"}, {"$set": {"published": True}}
    )
    assert pages.recommended_next(content_db, source)["slug"] == "analytics"
    assert pages.recommended_next(content_db, course) is None


def test_course_lists_published_lessons_in_order(client, content_db):
    response = client.get("/courses/term1")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert page.index("First lesson") < page.index("Second lesson")
    assert "20 min" in page
    assert "25 min" in page
    assert "Weeks" not in page
    assert "Week" not in page
    assert "Later lesson" not in page


def test_course_lesson_minutes_are_optional_and_keep_quiz_best(
    logged_in_client, content_db
):
    content_db.lessons.update_one({"slug": "first"}, {"$unset": {"minutes": ""}})
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    first_row = page.split('href="/lessons/first"', 1)[1].split("</a>", 1)[0]
    assert "min" not in first_row
    assert "Weeks" not in first_row

    user_id = content_db.users.find_one()["_id"]
    content_db.quiz_results.insert_one(
        {"user_id": user_id, "lesson_slug": "first", "best": 2}
    )
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    assert "· quiz best 2" in page


def test_lesson_breadcrumb_has_courses_and_course_only(client, content_db):
    page = client.get("/lessons/first").get_data(as_text=True)
    breadcrumb = page.split('aria-label="Breadcrumb"', 1)[1].split("</nav>", 1)[0]
    assert breadcrumb.count("<a ") == 2
    assert "Courses" in breadcrumb
    assert "Math for Data Science" in breadcrumb
    assert "Week" not in breadcrumb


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
    assert "https://colab.research.google.com" not in page
    assert 'href="/lessons/second"' in page
    assert "Sign in to track progress" in page
    assert "Mark as done" not in page
    assert "katex" in page.lower()


def test_lesson_embeds_video_when_available(client, content_db, monkeypatch):
    monkeypatch.setattr(
        "modules.reelhost.embed_url",
        lambda *args: "https://video.example/embed/first",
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


def test_download_serves_notebook_from_content_root(client, content_db, monkeypatch):
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(FIXTURES))
    response = client.get("/lessons/first/notebook.ipynb")
    assert response.status_code == 200
    assert response.mimetype == "application/x-ipynb+json"
    assert (
        response.data
        == (FIXTURES / "courses/term1/lessons/01-first/lesson.ipynb").read_bytes()
    )


def test_download_refuses_stored_path_traversal(client, content_db):
    content_db.lessons.update_one(
        {"slug": "first"},
        {"$set": {"notebook_path": "../catalog.json"}},
    )
    assert client.get("/lessons/first/notebook.ipynb").status_code == 404


def test_signed_in_course_shows_done_ticks(content_db, logged_in_client):
    content_db.progress.insert_one(
        {
            "user_id": content_db.users.find_one()["_id"],
            "lesson_slug": "first",
            "done_at": datetime.now(UTC),
        }
    )
    assert "user@example.com" in logged_in_client.get("/").get_data(as_text=True)
    assert done_slugs(content_db, content_db.users.find_one()["_id"]) == {"first"}
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    tick_lines = [
        line.strip()
        for line in page.splitlines()
        if "tick" in line or "lessons done" in line
    ]
    assert 'aria-label="Done"' in page, tick_lines
    assert "1 of 2 lessons done" in page


def test_progress_routes_require_login(client, content_db):
    assert content_db.progress.count_documents({}) == 0
    assert client.post("/lessons/first/done").status_code == 302
    assert client.post("/lessons/first/undone").status_code == 302


def test_done_visit_progress_and_resume(logged_in_client, content_db, monkeypatch):
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    user_id = content_db.users.find_one()["_id"]
    assert logged_in_client.get("/lessons/second").status_code == 200
    assert done_slugs(content_db, user_id) == set()
    response = logged_in_client.post("/lessons/second/done")
    assert response.status_code == 200
    assert response.get_json()["done"] is True
    page = logged_in_client.get("/courses/term1").get_data(as_text=True)
    assert "1 of 2 lessons done" in page
    assert "Continue: Second lesson" in page
    assert 'aria-valuenow="50"' in page
    revisit = logged_in_client.get("/lessons/second").get_data(as_text=True)
    assert 'action="/lessons/second/undone"' in revisit
    assert 'aria-pressed="true"' in revisit
    logged_in_client.post("/lessons/second/undone")
    assert done_slugs(content_db, user_id) == set()
    assert content_db.progress.find_one({"lesson_slug": "second"})["last_visit_at"]
    assert "Continue: Second lesson" in logged_in_client.get("/").get_data(as_text=True)


def test_progress_post_rejects_unknown_lesson(logged_in_client, content_db):
    assert logged_in_client.post("/lessons/missing/done").status_code == 404


def test_quiz_answers_hidden_then_graded_and_best_kept(
    client, logged_in_client, content_db, monkeypatch
):
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    before = client.get("/lessons/first").get_data(as_text=True)
    assert "Check your understanding" in before
    assert "Squaring multiplies x by itself" not in before
    assert '"answer"' not in before
    answers = {"answer_0": "1", "answer_1": "0", "answer_2": "2"}
    result = logged_in_client.post("/lessons/first/quiz", data=answers).get_data(
        as_text=True
    )
    assert "3 / 3" in result
    assert "Squaring multiplies x by itself" in result
    result = logged_in_client.post(
        "/lessons/first/quiz", data={"answer_0": "99"}
    ).get_data(as_text=True)
    assert "0 / 3" in result
    saved = content_db.quiz_results.find_one({"lesson_slug": "first"})
    assert saved["best"] == 3
    assert saved["attempts"] == 2
    assert "Check your understanding" not in client.get("/lessons/second").get_data(
        as_text=True
    )


def test_visitor_can_submit_quiz_without_saving(client, content_db, monkeypatch):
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


def test_assets_and_data_use_bucket_rules(client, content_db):
    image = client.get("/courses/term1/assets/diagram.png")
    assert image.status_code == 200
    assert image.mimetype == "image/png"
    assert "attachment" not in image.headers["Content-Disposition"]
    text = client.get("/courses/term1/assets/notes.txt")
    assert text.status_code == 200
    assert "attachment" in text.headers["Content-Disposition"]
    data = client.get("/courses/term1/data/sample.csv")
    assert data.status_code == 200
    assert "attachment" in data.headers["Content-Disposition"]
    assert b"value" in data.data
    assert client.get("/courses/analytics/data/sample.csv").status_code == 404
    assert client.get("/courses/missing/data/sample.csv").status_code == 404


def test_asset_routes_reject_traversal_and_absolute_paths(client, content_db):
    assert client.get("/courses/term1/assets/..%2Fdata%2Fsample.csv").status_code == 404
    assert (
        client.get(
            "/courses/term1/assets/%2Fetc%2Fpasswd",
            follow_redirects=True,
        ).status_code
        == 404
    )
    assert (
        client.get("/courses/term1/data/..%2Fassets%2Fdiagram.png").status_code == 404
    )


def test_asset_file_symlink_escape_is_rejected(client, content_db, tmp_path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"outside")
    link = FIXTURES / "courses/term1/assets/escape.png"
    link.symlink_to(outside)
    try:
        assert client.get("/courses/term1/assets/escape.png").status_code == 404
    finally:
        link.unlink()


def test_bucket_symlink_to_another_course_is_rejected(
    client,
    content_db,
    tmp_path,
    monkeypatch,
):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    shutil.rmtree(content / "courses/term1/data")
    (content / "courses/term1/data").symlink_to(
        content / "courses/analytics/assets", target_is_directory=True
    )
    (content / "courses/analytics/assets").mkdir()
    shutil.copy(
        FIXTURES / "courses/term1/assets/diagram.png",
        content / "courses/analytics/assets/other.png",
    )
    import_catalog(content_db, discover(content), content)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(content))
    assert client.get("/courses/term1/data/other.png").status_code == 404


def test_course_root_symlink_escape_is_rejected(
    client,
    content_db,
    tmp_path,
    monkeypatch,
):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    outside = tmp_path / "outside"
    shutil.copytree(content / "courses/term1", outside)
    shutil.rmtree(content / "courses/term1")
    (content / "courses/term1").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(content))
    assert client.get("/courses/term1/assets/diagram.png").status_code == 404
    assert client.get("/courses/term1/data/sample.csv").status_code == 404


def test_site_logo_and_accent_render(client, content_db):
    page = client.get("/").get_data(as_text=True)
    assert 'src="/site-assets/logo.svg"' in page
    assert page.index("--cd-accent: #8a5300") > page.index("/static/css/theme.css")
    assert client.get("/site-assets/logo.svg").status_code == 200
    assert client.get("/site-assets/..%2Fcourse.json").status_code == 404


def test_navbar_shows_site_name_when_no_logo_is_configured(client, tmp_path, monkeypatch):
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(tmp_path))
    monkeypatch.setattr("coursedeck.config.SITE_NAME", "Learning Lab")
    page = client.get("/").get_data(as_text=True)
    navbar = page.split('aria-label="Main">', 1)[1].split("</nav>", 1)[0]
    assert "Learning Lab" in navbar


def test_unpublished_course_hides_published_lesson_and_all_post_routes(
    logged_in_client,
    content_db,
    monkeypatch,
):
    content_db.lessons.update_one(
        {"slug": "later"},
        {"$set": {"published": True, "notebook_path": None}},
    )
    user_id = content_db.users.find_one()["_id"]
    record_visit(content_db, user_id, "later")
    mark_done(content_db, user_id, "later")
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    assert logged_in_client.get("/lessons/later").status_code == 404
    assert logged_in_client.post("/lessons/later/done").status_code == 404
    assert logged_in_client.post("/lessons/later/undone").status_code == 404
    assert logged_in_client.post("/lessons/later/quiz", data={}).status_code == 404
    assert content_db.quiz_results.count_documents({}) == 0
    for path in ("/", "/courses"):
        page = logged_in_client.get(path).get_data(as_text=True)
        assert "/courses/analytics" not in page
        assert "/lessons/later" not in page
    assert pages.open_courses(content_db) == [
        content_db.courses.find_one({"slug": "term1"}),
    ]
    assert resume_lesson(content_db, user_id)["slug"] == "first"
    assert course_progress(content_db, user_id, "analytics") == {"done": 0, "total": 0}


def test_builtin_colab_url_matches_the_relocated_path():
    root = Path(__file__).resolve().parent.parent / "content"
    lesson = next(
        lesson
        for lesson in discover(root)["lessons"]
        if lesson["slug"] == "m1-vectors-and-matrices"
    )
    persisted_lesson = {**lesson, "notebook_path": lesson["notebook"]}
    assert pages.colab_url(persisted_lesson, load_site(root)) == (
        "https://colab.research.google.com/github/AmirinNS/coursedeck/blob/main/"
        "content/courses/term1-math/lessons/01-m1-vectors-and-matrices/lesson.ipynb"
    )


def test_branding_route_serves_only_the_configured_logo_with_sandbox(
    client, content_db
):
    assert (
        client.get("/site-assets/courses/term1/assets/diagram.png").status_code == 404
    )
    response = client.get("/site-assets/logo.svg")
    assert response.status_code == 200
    assert response.headers["Content-Security-Policy"].startswith("sandbox;")
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("alias", ["courses", "course", "assets", "data", "loop"])
def test_structural_symlink_aliases_and_loops_are_not_served(
    client,
    content_db,
    tmp_path,
    monkeypatch,
    alias,
):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    course = content / "courses/term1"
    target = None
    if alias == "courses":
        target = content / "alternate-courses"
        (content / "courses").rename(target)
        (content / "courses").symlink_to(target, target_is_directory=True)
        relative = "assets/diagram.png"
    elif alias == "course":
        target = content / "alternate-course"
        course.rename(target)
        course.symlink_to(target, target_is_directory=True)
        relative = "assets/diagram.png"
    elif alias == "assets":
        shutil.rmtree(course / "assets")
        (course / "assets").symlink_to(course / "data", target_is_directory=True)
        relative = "assets/sample.csv"
    elif alias == "data":
        shutil.rmtree(course / "data")
        (course / "data").symlink_to(course / "assets", target_is_directory=True)
        relative = "data/diagram.png"
    else:
        shutil.rmtree(course / "assets")
        (course / "assets").symlink_to(course / "assets", target_is_directory=True)
        relative = "assets/diagram.png"
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(content))
    assert client.get(f"/courses/term1/{relative}").status_code == 404


def test_inline_course_svg_is_sandboxed(client, content_db):
    response = client.get("/courses/term1/assets/diagram.svg")
    assert response.status_code == 200
    assert response.headers["Content-Security-Policy"].startswith("sandbox;")
