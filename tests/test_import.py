import json
import shutil
from pathlib import Path

from modules.catalog import import_catalog, load_catalog

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture_catalog():
    return load_catalog(FIXTURES / "catalog.json")


def test_import_creates_documents_and_skips_unchanged(db):
    catalog = load_fixture_catalog()
    assert import_catalog(db, catalog, FIXTURES) == {
        "created": 2, "updated": 0, "unchanged": 0,
    }
    assert db.courses.count_documents({}) == 1
    assert db.lessons.count_documents({}) == 3

    first = db.lessons.find_one({"slug": "first"})
    assert first["title"] == "First lesson"
    assert first["course_slug"] == "term1"
    assert first["order"] == 1
    assert first["notebook_path"] == "notebooks/first.ipynb"
    assert first["reelhost_video_id"] == "video-first"
    assert "First lesson" in first["html"]
    assert "highlight" in first["html"]
    assert "$x^2$" in first["html"]
    assert len(first["content_hash"]) == 64

    later = db.lessons.find_one({"slug": "later"})
    assert later["published"] is False
    assert "html" not in later

    assert import_catalog(db, catalog, FIXTURES) == {
        "created": 0, "updated": 0, "unchanged": 2,
    }


def test_changed_notebook_updates_html(db, tmp_path, monkeypatch):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    catalog = load_catalog(content / "catalog.json")
    import_catalog(db, catalog, content)
    before = db.lessons.find_one({"slug": "first"})

    notebook_path = content / "notebooks" / "first.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    notebook["cells"][0]["source"] = ["# Changed lesson\n", "New formula $y^3$."]
    notebook_path.write_text(json.dumps(notebook), encoding="utf-8")

    import_catalog(db, load_catalog(content / "catalog.json"), content)
    after = db.lessons.find_one({"slug": "first"})
    assert "Changed lesson" in after["html"]
    assert "$y^3$" in after["html"]
    assert after["content_hash"] != before["content_hash"]

    def fail_render(path):
        raise AssertionError("unchanged notebook was rendered again")

    monkeypatch.setattr("modules.catalog._render_notebook", fail_render)
    assert import_catalog(db, load_catalog(content / "catalog.json"), content)["unchanged"] == 2


def test_metadata_change_updates_without_duplicate(db):
    catalog = load_fixture_catalog()
    import_catalog(db, catalog, FIXTURES)
    catalog["lessons"][0]["title"] = "Renamed"
    import_catalog(db, catalog, FIXTURES)
    assert db.lessons.count_documents({}) == 3
    assert db.lessons.find_one({"slug": "first"})["title"] == "Renamed"
    assert db.courses.index_information()["slug_1"]["unique"] is True
    assert db.lessons.index_information()["slug_1"]["unique"] is True
