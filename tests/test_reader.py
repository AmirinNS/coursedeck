import re
from pathlib import Path

import pytest

from modules.catalog import import_catalog
from modules.content import discover

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def reader_db(db, monkeypatch):
    import_catalog(db, discover(FIXTURES), FIXTURES)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(FIXTURES))
    monkeypatch.setattr("modules.reelhost.embed_url", lambda *args: None)
    return db


def test_first_paint_theme_and_compact_navigation(client, reader_db):
    page = client.get("/").get_data(as_text=True)
    assert 'name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"' in page
    assert page.index('localStorage.getItem("coursedeck-theme")') < page.index("theme.css")
    assert 'class="skip-link" href="#main-content"' in page
    assert 'id="main-content" tabindex="-1"' in page
    assert 'data-bs-toggle="collapse"' not in page
    assert 'data-bs-toggle="dropdown"' in page
    assert 'data-theme-choice="system"' in page
    assert 'aria-label="Account"' in page
    assert "My progress" not in page


def test_registration_restriction_is_preserved(client, reader_db, monkeypatch):
    monkeypatch.setattr("coursedeck.config.REGISTRATION_OPEN", False)
    page = client.get("/").get_data(as_text=True)
    account_menu = page.split('aria-label="Account"', 1)[1].split("</nav>", 1)[0]
    assert "Sign in" in account_menu
    assert "Register" not in account_menu
    assert client.get("/register").status_code == 404


def test_lesson_has_one_modal_outline_and_stable_reader_slots(client, reader_db):
    page = client.get("/lessons/first").get_data(as_text=True)
    assert page.count('id="course-outline"') == 1
    assert len(re.findall(r'id="([^"]+)"', page)) == len(set(re.findall(r'id="([^"]+)"', page)))
    outline = page.split('id="course-outline"', 1)[1].split("</aside>", 1)[0]
    assert 'data-bs-backdrop="true"' in outline
    assert 'data-bs-scroll="true"' in outline
    assert 'data-bs-keyboard="true"' in outline
    assert 'data-bs-dismiss="offcanvas" aria-label="Close course outline"' in outline
    assert 'aria-current="page"' in outline
    assert "outline-toggle" in page
    assert "reader-bar" in page
    assert page.count(">Previous</a>") == 0
    assert '<span class="inactive" aria-disabled="true"><strong aria-hidden="true">←</strong>Previous</span>' in page
    assert 'href="/lessons/second">' in page
    assert "data-jump-quiz" in page
    assert 'id="lesson-quiz" tabindex="-1"' in page


def test_last_quizless_lesson_omits_quiz_slot_and_disables_next(client, reader_db):
    page = client.get("/lessons/second").get_data(as_text=True)
    assert 'href="/lessons/first">' in page
    assert '<span class="inactive" aria-disabled="true"><strong aria-hidden="true">→</strong>Next</span>' in page
    assert "data-jump-quiz" not in page
    assert 'id="lesson-quiz"' not in page
    assert "Mark as done" not in page
    assert "Sign in to track progress" in page


def test_signed_in_last_lesson_shows_async_progress_control(logged_in_client, reader_db):
    signed_in = logged_in_client.get("/lessons/second").get_data(as_text=True)
    assert "Mark as done" in signed_in
    assert 'action="/lessons/second/done"' in signed_in
    assert "0/2 done" in signed_in


def test_notebook_actions_have_inline_and_overflow_paths(client, reader_db):
    page = client.get("/lessons/first").get_data(as_text=True)
    assert page.count('href="/lessons/first/notebook.ipynb"') == 2
    assert page.count('class="notebook-overflow"') == 1
    assert 'class="notebook-files"' in page


def test_catalog_cards_use_mobile_first_columns(client, reader_db):
    home = client.get("/").get_data(as_text=True)
    catalog = client.get("/courses").get_data(as_text=True)
    assert 'class="col-md-6"' in home
    assert 'class="col-md-6 col-xl-4"' in catalog
    assert 'class="col-12' not in home + catalog


def test_reader_styles_cover_breakpoints_safe_area_and_dark_surfaces():
    css = (Path(__file__).parent.parent / "static/css/theme.css").read_text()
    dark = css.split('[data-bs-theme="dark"]', 1)[1].split("}", 1)[0]
    assert "--cd-code-bg: #0b1220" in dark
    assert "--cd-output: #202d40" in dark
    assert "@media (min-width: 768px)" in css
    assert "@media (min-width: 992px)" in css
    assert "env(safe-area-inset-bottom)" in css
    assert ".reader-bar { display: none; }" in css
    assert "272px minmax(0, 760px)" in css
