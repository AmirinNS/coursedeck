import json
import shutil

import pytest

from modules.catalog import CatalogError
from modules.content import discover


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def course(root, slug="alpha", **changes):
    data = {"title": "Alpha", "published": True}
    data.update(changes)
    write_json(root / "courses" / slug / "course.json", data)
    (root / "courses" / slug / "lessons").mkdir(parents=True, exist_ok=True)


def lesson(root, slug="first", course_slug="alpha", number=1, **changes):
    data = {"title": "First", "published": True}
    data.update(changes)
    folder = root / "courses" / course_slug / "lessons" / f"{number:02d}-{slug}"
    write_json(folder / "lesson.json", data)
    write_json(
        folder / "lesson.ipynb",
        {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5},
    )
    return folder


def test_discovery_orders_courses_and_numbered_lessons(tmp_path):
    course(tmp_path, "zeta", order=2)
    course(tmp_path, "beta", order=1)
    course(tmp_path, "alpha", order=1)
    lesson(tmp_path, "later", "alpha", 10)
    lesson(tmp_path, "early", "alpha", 2)
    catalog = discover(tmp_path)
    assert [item["slug"] for item in catalog["courses"]] == ["alpha", "beta", "zeta"]
    assert [item["slug"] for item in catalog["lessons"]] == ["early", "later"]
    assert catalog["lessons"][0]["order"] == 2
    assert catalog["lessons"][0]["notebook"] == (
        "courses/alpha/lessons/02-early/lesson.ipynb"
    )


def test_optional_course_metadata_is_preserved_only_when_present(tmp_path):
    course(
        tmp_path,
        summary="A focused course.",
        level="Beginner",
        hours=2.5,
        recommended_next=None,
    )
    course(tmp_path, "beta")
    courses = {item["slug"]: item for item in discover(tmp_path)["courses"]}
    assert courses["alpha"]["summary"] == "A focused course."
    assert courses["alpha"]["level"] == "Beginner"
    assert courses["alpha"]["hours"] == 2.5
    assert "recommended_next" not in courses["alpha"]
    for key in ("summary", "level", "hours", "recommended_next"):
        assert key not in courses["beta"]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("summary", "", "summary must be a non-empty"),
        ("summary", "x" * 201, "at most 200 characters"),
        ("summary", 1, "summary must be a non-empty"),
        ("level", "beginner", "level must be Beginner"),
        ("level", [], "level must be Beginner"),
        ("hours", 0, "hours must be a positive"),
        ("hours", -1, "hours must be a positive"),
        ("hours", True, "hours must be a positive"),
        ("hours", float("inf"), "hours must be a positive"),
        ("recommended_next", "", "recommended_next must be a slug"),
    ],
)
def test_invalid_optional_course_metadata_names_the_manifest(
    tmp_path, field, value, message
):
    course(tmp_path, **{field: value})
    with pytest.raises(CatalogError, match=message):
        discover(tmp_path)


def test_leftover_term_and_other_unknown_keys_are_ignored(tmp_path):
    course(tmp_path, term="old-term", future_field="value")
    doc = discover(tmp_path)["courses"][0]
    assert "term" not in doc
    assert "future_field" not in doc


def test_missing_manifest_names_the_expected_path(tmp_path):
    course(tmp_path)
    (tmp_path / "courses/alpha/course.json").unlink()
    with pytest.raises(CatalogError, match="course.json: course manifest is missing"):
        discover(tmp_path)


def test_invalid_manifest_and_missing_notebook_name_the_path(tmp_path):
    course(tmp_path)
    path = tmp_path / "courses/alpha/course.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(CatalogError, match="course.json: invalid JSON"):
        discover(tmp_path)
    course(tmp_path)
    lesson(tmp_path)
    (tmp_path / "courses/alpha/lessons/01-first/lesson.ipynb").unlink()
    with pytest.raises(CatalogError, match="lesson.ipynb: notebook not found"):
        discover(tmp_path)


def test_duplicate_slugs_and_unknown_recommendation_are_rejected(tmp_path):
    course(tmp_path)
    course(tmp_path, "beta", recommended_next="missing")
    lesson(tmp_path)
    lesson(tmp_path, course_slug="beta")
    with pytest.raises(CatalogError, match="duplicate lesson slug 'first'"):
        discover(tmp_path)
    shutil.rmtree(tmp_path / "courses/beta/lessons/01-first")
    with pytest.raises(CatalogError, match="unknown recommended_next 'missing'"):
        discover(tmp_path)


@pytest.mark.parametrize("target", ["../outside", "/tmp/outside"])
def test_manifest_paths_cannot_escape_content(tmp_path, target):
    course(tmp_path)
    folder = tmp_path / "courses/alpha/lessons/01-first"
    write_json(folder / "lesson.json", {"title": "First", "published": True})
    (folder / "lesson.ipynb").symlink_to(tmp_path / target)
    with pytest.raises(CatalogError, match="must stay inside"):
        discover(tmp_path)


def test_symlinked_course_root_cannot_escape_content(tmp_path):
    content = tmp_path / "content"
    outside = tmp_path / "outside"
    course(outside)
    (content / "courses").mkdir(parents=True)
    (content / "courses/alpha").symlink_to(
        outside / "courses/alpha", target_is_directory=True
    )
    with pytest.raises(CatalogError, match="must stay inside"):
        discover(content)


def test_unpublished_lesson_may_have_no_notebook(tmp_path):
    course(tmp_path)
    folder = tmp_path / "courses/alpha/lessons/01-first"
    write_json(folder / "lesson.json", {"title": "First", "published": False})
    assert discover(tmp_path)["lessons"][0]["published"] is False


def test_bad_manifest_types_utf8_and_non_finite_numbers_are_friendly(tmp_path):
    course(tmp_path)
    path = tmp_path / "courses/alpha/course.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(
        CatalogError, match="course.json: course manifest must be an object"
    ):
        discover(tmp_path)
    path.write_bytes(b"\xff")
    with pytest.raises(CatalogError, match="course.json: file is not valid UTF-8"):
        discover(tmp_path)
    path.write_text('{"title":"Alpha","hours":NaN}', encoding="utf-8")
    with pytest.raises(CatalogError, match="course.json: hours must be a positive"):
        discover(tmp_path)


def test_notebook_symlink_loop_is_a_file_scoped_catalog_error(tmp_path):
    course(tmp_path)
    lesson(tmp_path)
    notebook = tmp_path / "courses/alpha/lessons/01-first/lesson.ipynb"
    notebook.unlink()
    notebook.symlink_to(notebook)
    with pytest.raises(CatalogError, match="lesson.ipynb"):
        discover(tmp_path)


def test_discovery_does_not_add_unrelated_slug_restrictions(tmp_path):
    course(tmp_path, "Course_One")
    lesson(tmp_path, "Lesson_One", "Course_One")
    assert discover(tmp_path)["lessons"][0]["slug"] == "Lesson_One"
