import json

import pytest

from modules.catalog import CatalogError, load_catalog


def write_catalog(tmp_path, *, courses=None, lessons=None):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({
        "courses": courses if courses is not None else [
            {"slug": "term1", "title": "Term 1", "term": 1, "order": 1, "published": True}
        ],
        "lessons": lessons if lessons is not None else [
            {
                "slug": "first", "title": "First", "course": "term1",
                "weeks": [1], "notebook": "notebooks/first.ipynb", "published": True,
            }
        ],
    }), encoding="utf-8")
    return path


def test_load_catalog_reads_ordered_content(tmp_path):
    notebook = tmp_path / "notebooks" / "first.ipynb"
    notebook.parent.mkdir()
    notebook.write_text("{}", encoding="utf-8")
    path = write_catalog(tmp_path)
    catalog = load_catalog(path)
    assert catalog["lessons"][0]["slug"] == "first"
    assert catalog["courses"][0]["published"] is True


def test_duplicate_slugs_are_rejected(tmp_path):
    lesson = {
        "slug": "first", "title": "First", "course": "term1",
        "weeks": [1], "notebook": "notebooks/first.ipynb", "published": False,
    }
    path = write_catalog(tmp_path, lessons=[lesson, lesson.copy()])
    with pytest.raises(CatalogError, match="Duplicate slug 'first'"):
        load_catalog(path)


def test_unknown_course_is_rejected(tmp_path):
    path = write_catalog(tmp_path, lessons=[{
        "slug": "first", "title": "First", "course": "missing",
        "weeks": [1], "notebook": "notebooks/first.ipynb", "published": False,
    }])
    with pytest.raises(CatalogError, match="Unknown course 'missing'"):
        load_catalog(path)


def test_missing_notebook_is_rejected_for_published_lesson(tmp_path):
    path = write_catalog(tmp_path)
    with pytest.raises(CatalogError, match="Notebook not found"):
        load_catalog(path)


def test_unpublished_lesson_does_not_need_a_notebook(tmp_path):
    path = write_catalog(tmp_path, lessons=[{
        "slug": "later", "title": "Later", "course": "term1",
        "weeks": [2], "notebook": "notebooks/later.ipynb", "published": False,
    }])
    assert load_catalog(path)["lessons"][0]["slug"] == "later"


def test_terms_are_validated_and_courses_must_reference_them(tmp_path):
    path = write_catalog(tmp_path)
    catalog = json.loads(path.read_text(encoding="utf-8"))
    catalog["terms"] = [
        {"slug": "one", "title": "One", "number": 1, "published": True},
        {"slug": "one", "title": "Duplicate", "number": 2, "published": False},
    ]
    path.write_text(json.dumps(catalog), encoding="utf-8")
    with pytest.raises(CatalogError, match="Duplicate term slug"):
        load_catalog(path)

    catalog["terms"] = [{"slug": "one", "title": "One"}]
    path.write_text(json.dumps(catalog), encoding="utf-8")
    with pytest.raises(CatalogError, match="Unknown term 1"):
        load_catalog(path)


def test_invalid_json_has_a_plain_error(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(CatalogError, match="Catalog is not valid JSON"):
        load_catalog(path)


def test_relative_notebook_cannot_escape_content_root(tmp_path):
    notebook = tmp_path.parent / "outside.ipynb"
    notebook.write_text("{}", encoding="utf-8")
    path = write_catalog(tmp_path, lessons=[{
        "slug": "first", "title": "First", "course": "term1",
        "weeks": [1], "notebook": "../outside.ipynb", "published": True,
    }])
    with pytest.raises(CatalogError, match="must stay inside"):
        load_catalog(path)


def test_unpublished_syllabus_lesson_may_have_no_notebook(tmp_path):
    path = write_catalog(tmp_path, lessons=[
        {"slug": "later", "title": "Later", "course": "term1", "weeks": "1–2",
         "notebook": None, "published": False},
    ])
    assert load_catalog(path)["lessons"][0]["notebook"] is None
