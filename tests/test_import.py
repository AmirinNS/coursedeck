import json
import shutil
from pathlib import Path

import pytest

from modules.catalog import (
    CatalogError,
    content_tree_hash,
    import_catalog,
    import_if_changed,
)
from modules.content import discover

FIXTURES = Path(__file__).parent / "fixtures"


def import_fixture(db, root=FIXTURES):
    return import_catalog(db, discover(root), root)


def test_import_creates_documents_and_skips_unchanged(db):
    assert import_fixture(db) == {"created": 2, "updated": 0, "unchanged": 0}
    assert db.courses.count_documents({}) == 2
    assert db.terms.count_documents({}) == 2
    assert db.terms.find_one({"slug": "analytics"})["published"] is False
    assert db.lessons.count_documents({}) == 3

    first = db.lessons.find_one({"slug": "first"})
    assert first["title"] == "First lesson"
    assert first["course_slug"] == "term1"
    assert first["order"] == 1
    assert first["notebook_path"] == "courses/term1/lessons/01-first/lesson.ipynb"
    assert first["reelhost_video_id"] == "video-first"
    assert first["code"] == "M1"
    assert "First lesson" in first["html"]
    assert "highlight" in first["html"]
    assert "$x^2$" in first["html"]
    assert 'src="/courses/term1/assets/diagram.png"' in first["html"]
    assert len(first["content_hash"]) == 64

    later = db.lessons.find_one({"slug": "later"})
    assert later["published"] is False
    assert "html" not in later
    assert import_fixture(db) == {"created": 0, "updated": 0, "unchanged": 2}


def test_import_if_changed_uses_the_whole_tree(db, monkeypatch):
    assert import_if_changed(db, FIXTURES) == {
        "created": 2,
        "updated": 0,
        "unchanged": 0,
    }

    def fail_import(*args, **kwargs):
        raise AssertionError("unchanged content was imported again")

    monkeypatch.setattr("modules.catalog.import_catalog", fail_import)
    assert import_if_changed(db, FIXTURES) is None


def test_tree_hash_includes_paths_and_bytes_and_is_deterministic(tmp_path):
    write = tmp_path / "a.txt"
    write.write_text("one", encoding="utf-8")
    before = content_tree_hash(tmp_path)
    assert before == content_tree_hash(tmp_path)
    write.rename(tmp_path / "b.txt")
    assert content_tree_hash(tmp_path) != before
    (tmp_path / "b.txt").write_text("two", encoding="utf-8")
    assert content_tree_hash(tmp_path) != before


def test_import_if_changed_imports_metadata_and_notebook_changes(db, tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    import_if_changed(db, content)
    path = content / "courses/term1/lessons/01-first/lesson.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["title"] = "Renamed"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert import_if_changed(db, content) == {
        "created": 0,
        "updated": 1,
        "unchanged": 1,
    }
    assert db.lessons.find_one({"slug": "first"})["title"] == "Renamed"

    notebook = content / "courses/term1/lessons/01-first/lesson.ipynb"
    data = json.loads(notebook.read_text(encoding="utf-8"))
    data["cells"][0]["source"] = ["# Changed lesson\n", "New formula $y^3$."]
    notebook.write_text(json.dumps(data), encoding="utf-8")
    assert import_if_changed(db, content)["updated"] == 1
    after = db.lessons.find_one({"slug": "first"})
    assert "Changed lesson" in after["html"]
    assert "$y^3$" in after["html"]


def test_metadata_only_replacement_preserves_html_and_removes_stale_keys(db):
    import_fixture(db)
    before = db.lessons.find_one({"slug": "first"})
    db.lessons.update_one({"_id": before["_id"]}, {"$set": {"stale": True}})
    catalog = discover(FIXTURES)
    first = next(lesson for lesson in catalog["lessons"] if lesson["slug"] == "first")
    first["title"] = "Renamed"
    first.pop("code")
    import_catalog(db, catalog, FIXTURES)
    after = db.lessons.find_one({"slug": "first"})
    assert after["title"] == "Renamed"
    assert after["html"] == before["html"]
    assert after["content_hash"] == before["content_hash"]
    assert "stale" not in after
    assert "code" not in after
    assert after["_id"] == before["_id"]


def test_changed_notebook_updates_html(db, tmp_path, monkeypatch):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    import_fixture(db, content)
    before = db.lessons.find_one({"slug": "first"})
    notebook = content / "courses/term1/lessons/01-first/lesson.ipynb"
    data = json.loads(notebook.read_text(encoding="utf-8"))
    data["cells"][0]["source"] = ["# Changed lesson\n", "New formula $y^3$."]
    notebook.write_text(json.dumps(data), encoding="utf-8")
    import_fixture(db, content)
    after = db.lessons.find_one({"slug": "first"})
    assert "Changed lesson" in after["html"]
    assert "$y^3$" in after["html"]
    assert after["content_hash"] != before["content_hash"]

    def fail_render(*args, **kwargs):
        raise AssertionError("unchanged notebook was rendered again")

    monkeypatch.setattr("modules.catalog.render_html", fail_render)
    assert import_fixture(db, content)["unchanged"] == 2


def test_missing_content_unpublishes_without_deleting_learner_records(db, tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    import_fixture(db, content)
    db.progress.insert_one(
        {"user_id": "learner", "lesson_slug": "first", "done_at": None}
    )
    db.quiz_results.insert_one(
        {"user_id": "learner", "lesson_slug": "first", "best": 3}
    )
    historical_id = db.courses.find_one({"slug": "analytics"})["_id"]
    later_id = db.lessons.find_one({"slug": "later"})["_id"]
    shutil.rmtree(content / "courses/analytics")
    import_fixture(db, content)
    assert db.courses.find_one({"_id": historical_id})["published"] is False
    assert db.lessons.find_one({"_id": later_id})["published"] is False
    assert db.progress.count_documents({}) == 1
    assert db.quiz_results.count_documents({}) == 1


def test_notebook_symlink_escape_is_rejected(db, tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    notebook = content / "courses/term1/lessons/01-first/lesson.ipynb"
    notebook.unlink()
    notebook.symlink_to(tmp_path / "outside.ipynb")
    with pytest.raises(CatalogError, match="must stay inside"):
        import_fixture(db, content)


def test_unpublished_hash_without_html_survives_reimport_and_publish(db, tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    import_fixture(db, content)
    path = content / "courses/term1/lessons/01-first/lesson.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["published"] = False
    path.write_text(json.dumps(data), encoding="utf-8")
    db.lessons.update_one(
        {"slug": "first"},
        {"$set": {"published": False}, "$unset": {"html": ""}},
    )
    before = db.lessons.find_one({"slug": "first"})
    assert before["content_hash"] and "html" not in before
    assert import_fixture(db, content) == {"created": 0, "updated": 0, "unchanged": 1}
    assert "html" not in db.lessons.find_one({"slug": "first"})
    data["published"] = True
    path.write_text(json.dumps(data), encoding="utf-8")
    assert import_fixture(db, content) == {"created": 0, "updated": 1, "unchanged": 1}
    after = db.lessons.find_one({"slug": "first"})
    assert after["content_hash"] == before["content_hash"]
    assert "First lesson" in after["html"]


def test_rendered_asset_links_preserve_percent_escapes_and_serve(
    db, client, monkeypatch
):
    import_fixture(db)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(FIXTURES))
    lesson = db.lessons.find_one({"slug": "first"})
    assert 'src="/courses/term1/assets/report%20chart.png"' in lesson["html"]
    assert "%2520" not in lesson["html"]
    response = client.get("/lessons/first")
    assert response.status_code == 200
    assert "report%20chart.png" in response.get_data(as_text=True)
    assert client.get("/courses/term1/assets/report%20chart.png").status_code == 200
