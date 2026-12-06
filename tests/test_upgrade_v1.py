"""Regression check for the v1-to-Phase-A content migration.

The v1 snapshot is embedded so this test never needs git history or live content.
Notebook bodies are generated locally, then rendered by the real v1 importer.
"""

import hashlib
import json
from datetime import UTC, datetime

from modules.catalog import import_catalog, render_html
from modules.content import discover
from modules.pages import quiz_scores
from modules.progress import mark_done, record_visit, resume_lesson
from modules.quiz import save_result

# Snapshot of the four published v1 courses and all sixteen published lessons.
V1_TERMS = [
    ("term1", "Foundations", 1, True),
    ("term2", "Data Analytics", 2, False),
    ("term3", "Data Mining", 3, False),
    ("term4", "Machine Learning", 4, False),
    ("term5", "Deployment and Capstone", 5, False),
    ("term6", "Artificial Intelligence", 6, False),
]
V1_COURSES = [
    ("term1-math", "Math for Data Science", 1),
    ("term1-python", "Python for Data", 2),
    ("term1-sql", "SQL and Data Management", 3),
    ("term1-project", "Term 1 Project", 4),
]
# course, slug, title, code, order, notebook filename, reelhost video id
V1_LESSONS = [
    (
        "term1-math",
        "m1-vectors-and-matrices",
        "Vectors and matrices",
        "M1",
        1,
        "M1_Vectors_and_matrices.ipynb",
        "6b0f5ff2ca9248f062cea680",
    ),
    (
        "term1-math",
        "m2-matrix-operations",
        "Matrix operations",
        "M2",
        2,
        "M2_Matrix_operations.ipynb",
        "6b0f6010ca9248f062cea681",
    ),
    (
        "term1-math",
        "m3-derivatives-and-gradients",
        "Derivatives and gradients",
        "M3",
        3,
        "M3_Derivatives_and_gradients.ipynb",
        "6b0f602fca9248f062cea682",
    ),
    (
        "term1-math",
        "m4-probability-and-bayes-theorem",
        "Probability and Bayes' theorem",
        "M4",
        4,
        "M4_Probability_and_Bayes_theorem.ipynb",
        "6b0f604eca9248f062cea683",
    ),
    (
        "term1-math",
        "m5-random-variables-and-distributions",
        "Random variables and distributions",
        "M5",
        5,
        "M5_Random_variables_and_distributions.ipynb",
        "6b0f606dca9248f062cea684",
    ),
    (
        "term1-python",
        "p1-numpy-arrays",
        "NumPy arrays",
        "P1",
        1,
        "P1_NumPy_arrays.ipynb",
        "6b0f608dca9248f062cea685",
    ),
    (
        "term1-python",
        "p2-pandas-basics",
        "pandas basics",
        "P2",
        2,
        "P2_pandas_basics.ipynb",
        "6b0f60acca9248f062cea686",
    ),
    (
        "term1-python",
        "p3-loading-and-cleaning-data",
        "Loading and cleaning data",
        "P3",
        3,
        "P3_Loading_and_cleaning_data.ipynb",
        "6b0f60caca9248f062cea687",
    ),
    (
        "term1-python",
        "p4-groupby-merge-and-reshape",
        "groupby, merge and reshape",
        "P4",
        4,
        "P4_groupby_merge_and_reshape.ipynb",
        "6b0f60e8ca9248f062cea688",
    ),
    (
        "term1-python",
        "p5-visualization",
        "Visualization",
        "P5",
        5,
        "P5_Visualization.ipynb",
        "6b0f6103ca9248f062cea689",
    ),
    (
        "term1-sql",
        "s1-relational-model-and-select",
        "Relational model and SELECT",
        "S1",
        1,
        "S1_Relational_model_and_SELECT.ipynb",
        "6b0f611dca9248f062cea68a",
    ),
    (
        "term1-sql",
        "s2-filtering-and-aggregation",
        "Filtering and aggregation",
        "S2",
        2,
        "S2_Filtering_and_aggregation.ipynb",
        "6b0f6138ca9248f062cea68b",
    ),
    (
        "term1-sql",
        "s3-joins",
        "JOINs",
        "S3",
        3,
        "S3_JOINs.ipynb",
        "6b0f6155ca9248f062cea68c",
    ),
    (
        "term1-sql",
        "s4-ctes-and-window-functions",
        "CTEs and window functions",
        "S4",
        4,
        "S4_CTEs_and_window_functions.ipynb",
        "6b0f6174ca9248f062cea68d",
    ),
    (
        "term1-sql",
        "s5-mongodb-aggregation-and-python",
        "MongoDB aggregation and Python",
        "S5",
        5,
        "S5_MongoDB_aggregation_and_Python.ipynb",
        "6b0f6194ca9248f062cea68e",
    ),
    (
        "term1-project",
        "term1-project-eda",
        "Exploratory data analysis",
        "Project",
        1,
        "Term1_Project.ipynb",
        "6b0f61b4ca9248f062cea68f",
    ),
]
USER_ID = "seeded-v1-learner"
VISITED_AT = datetime(2026, 12, 1, 10, 30, tzinfo=UTC)
DONE_AT = datetime(2026, 12, 1, 10, 45, tzinfo=UTC)
RESUME_SLUG = "s3-joins"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def write_notebook(path, lesson):
    marker = f"v1-rendered-body-{lesson['slug']}"
    write_json(
        path,
        {
            "cells": [
                {
                    "cell_type": "markdown",
                    "id": "lesson-heading",
                    "metadata": {},
                    "source": [f"# {lesson['title']}\n", f"\n{marker}\n"],
                },
                {
                    "cell_type": "code",
                    "id": "lesson-code",
                    "execution_count": 1,
                    "metadata": {},
                    "outputs": [
                        {
                            "output_type": "display_data",
                            "metadata": {},
                            "data": {"text/html": ["<strong>seeded output</strong>"]},
                        }
                    ],
                    "source": ["lesson_value = 42\n", "lesson_value"],
                },
            ],
            "metadata": {
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                }
            },
            "nbformat": 4,
            "nbformat_minor": 5,
        },
    )


def make_v1_catalog():
    return {
        "terms": [
            {"slug": slug, "title": title, "number": number, "published": published}
            for slug, title, number, published in V1_TERMS
        ],
        "courses": [
            {"slug": slug, "title": title, "term": "term1", "order": order}
            for slug, title, order in V1_COURSES
        ],
        "lessons": [
            {
                "course": course,
                "slug": slug,
                "title": title,
                "code": code,
                "weeks": "1–2",
                "order": order,
                "notebook": f"notebooks/term1/{notebook}",
                "reelhost_video_id": video_id,
                "published": True,
            }
            for course, slug, title, code, order, notebook, video_id in V1_LESSONS
        ],
    }


def seed_v1(db, root):
    """Freeze the documents v1 persisted, without running the new importer."""
    catalog = make_v1_catalog()
    for term in catalog["terms"]:
        db.terms.insert_one(
            {
                "slug": term["slug"],
                "title": term["title"],
                "number": term["number"],
                "focus": "",
                "published": term["published"],
            }
        )
    for course in catalog["courses"]:
        db.courses.insert_one(
            {
                "slug": course["slug"],
                "title": course["title"],
                "term": course["term"],
                "order": course["order"],
                "published": True,
            }
        )
    for lesson in catalog["lessons"]:
        path = root / lesson["notebook"]
        write_notebook(path, lesson)
        db.lessons.insert_one(
            {
                "slug": lesson["slug"],
                "course_slug": lesson["course"],
                "title": lesson["title"],
                "weeks": lesson["weeks"],
                "order": lesson["order"],
                "published": True,
                "notebook_path": lesson["notebook"],
                "reelhost_video_id": lesson["reelhost_video_id"],
                "code": lesson["code"],
                "html": render_html(path),
                "content_hash": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    for index, lesson in enumerate(catalog["lessons"], 1):
        record_visit(db, USER_ID, lesson["slug"])
        if lesson["slug"] in {V1_LESSONS[0][1], RESUME_SLUG}:
            mark_done(db, USER_ID, lesson["slug"])
        # A lower later attempt must not replace the seeded best score.
        save_result(db, USER_ID, lesson["slug"], 3, 3)
        save_result(db, USER_ID, lesson["slug"], 1, 3)
        db.progress.update_one(
            {"user_id": USER_ID, "lesson_slug": lesson["slug"]},
            {
                "$set": {
                    "last_visit_at": VISITED_AT.replace(minute=index),
                    "done_at": DONE_AT
                    if lesson["slug"]
                    in {
                        V1_LESSONS[0][1],
                        RESUME_SLUG,
                    }
                    else None,
                }
            },
        )
        db.quiz_results.update_one(
            {"user_id": USER_ID, "lesson_slug": lesson["slug"]},
            {"$set": {"updated_at": DONE_AT}},
        )
    db.progress.update_one(
        {"user_id": USER_ID, "lesson_slug": RESUME_SLUG},
        {"$set": {"last_visit_at": VISITED_AT}},
    )
    return catalog


def seed_historical(db):
    # Historical v1 documents are no longer in the tree. Import must retain them
    # as unpublished records, including this learner's progress and quiz score.
    db.courses.insert_one(
        {
            "slug": "term2-stats",
            "title": "Statistics and Inference",
            "term": "term2",
            "order": 1,
            "published": False,
        }
    )
    db.lessons.insert_one(
        {
            "slug": "historical",
            "course_slug": "term2-stats",
            "title": "Historical",
            "weeks": [],
            "order": 1,
            "published": False,
            "notebook_path": None,
            "reelhost_video_id": None,
        }
    )
    record_visit(db, USER_ID, "historical")
    mark_done(db, USER_ID, "historical")
    save_result(db, USER_ID, "historical", 2, 3)


def migrate_v1_tree(v1_root, root):
    """Build the approved Phase-A layout while preserving notebook bytes."""
    catalog = make_v1_catalog()
    write_json(root / "terms.json", catalog["terms"])
    for course in catalog["courses"]:
        write_json(
            root / "courses" / course["slug"] / "course.json",
            {
                **course,
                "published": True,
            },
        )
    for lesson in catalog["lessons"]:
        folder = (
            root
            / "courses"
            / lesson["course"]
            / "lessons"
            / (f"{lesson['order']:02d}-{lesson['slug']}")
        )
        notebook = folder / "lesson.ipynb"
        notebook.parent.mkdir(parents=True, exist_ok=True)
        source = v1_root / lesson["notebook"]
        notebook.write_bytes(source.read_bytes())
        write_json(
            folder / "lesson.json",
            {
                "title": lesson["title"],
                "minutes": 30,
                "reelhost_video_id": lesson["reelhost_video_id"],
                "published": True,
            },
        )
        lesson["notebook"] = str(notebook.relative_to(root))
    return root


def load_for_import(root):
    return discover(root)


def assert_v1_fixture(db, client):
    lessons = list(db.lessons.find({"published": True}).sort("slug"))
    assert len(lessons) == 16
    assert len(V1_LESSONS) == 16
    assert db.courses.count_documents({"published": True}) == 4
    assert {lesson["slug"] for lesson in lessons} == {
        lesson[1] for lesson in V1_LESSONS
    }
    for lesson in lessons:
        baseline = next(item for item in V1_LESSONS if item[1] == lesson["slug"])
        assert f"v1-rendered-body-{lesson['slug']}" in lesson["html"]
        assert "<strong>seeded output</strong>" in lesson["html"]
        assert lesson["course_slug"] == baseline[0]
        assert lesson["title"] == baseline[2]
        assert lesson["reelhost_video_id"] == baseline[6]
        assert len(lesson["content_hash"]) == 64
        response = client.get(f"/lessons/{lesson['slug']}")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert f"v1-rendered-body-{lesson['slug']}" in page
        assert baseline[6] in page
    assert db.progress.count_documents({"user_id": USER_ID}) == 16
    assert db.quiz_results.count_documents({"user_id": USER_ID}) == 16
    assert all(
        doc["best"] == 3 and doc["attempts"] == 2
        for doc in db.quiz_results.find({"user_id": USER_ID})
    )
    assert resume_lesson(db, USER_ID)["slug"] == RESUME_SLUG


def test_v1_upgrade_preserves_html_urls_videos_resume_and_best_scores(
    db,
    client,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        "modules.reelhost.embed_url",
        lambda db, video_id: f"https://video.example/embed/{video_id}",
    )
    v1_root = tmp_path / "v1"
    seed_v1(db, v1_root)
    assert_v1_fixture(db, client)
    seed_historical(db)

    before_lessons = {doc["slug"]: doc for doc in db.lessons.find({})}
    before_progress = list(db.progress.find({}).sort("lesson_slug"))
    before_results = list(db.quiz_results.find({}).sort("lesson_slug"))
    before_courses = {doc["slug"]: doc for doc in db.courses.find({})}
    assert len(before_lessons) == 17
    assert db.lessons.count_documents({"published": True}) == 16
    assert all(doc["html"] for doc in before_lessons.values() if doc["published"])
    assert resume_lesson(db, USER_ID)["slug"] == RESUME_SLUG
    assert len(quiz_scores(db, USER_ID, "term1-sql")) == 5

    upgraded_root = migrate_v1_tree(v1_root, tmp_path / "content")
    assert import_catalog(db, load_for_import(upgraded_root), upgraded_root) == {
        "created": 0,
        "updated": 16,
        "unchanged": 0,
    }

    after_lessons = {doc["slug"]: doc for doc in db.lessons.find({})}
    assert len(after_lessons) == 17
    assert db.lessons.count_documents({"published": True}) == 16
    for slug, before in before_lessons.items():
        after = after_lessons[slug]
        if slug == "historical":
            assert after == before
            continue
        assert after.get("html") == before["html"], f"HTML lost for {slug}"
        assert after["slug"] == before["slug"]
        assert after["course_slug"] == before["course_slug"]
        assert after["reelhost_video_id"] == before["reelhost_video_id"]
        assert after["content_hash"] == before["content_hash"]
        assert after["notebook_path"] == (
            f"courses/{before['course_slug']}/lessons/"
            f"{before['order']:02d}-{slug}/lesson.ipynb"
        )
        response = client.get(f"/lessons/{slug}")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert f"v1-rendered-body-{slug}" in page
        assert before["reelhost_video_id"] in page
    after_courses = {doc["slug"]: doc for doc in db.courses.find({})}
    assert after_courses.keys() == before_courses.keys()
    for slug, before in before_courses.items():
        after = after_courses[slug]
        for key in ("title", "order", "published"):
            assert after[key] == before[key]
        assert "term" not in after
    assert client.get("/courses/term2-stats").status_code == 404
    assert client.get("/lessons/historical").status_code == 404
    assert list(db.progress.find({}).sort("lesson_slug")) == before_progress
    assert list(db.quiz_results.find({}).sort("lesson_slug")) == before_results
    assert resume_lesson(db, USER_ID)["slug"] == RESUME_SLUG
    assert quiz_scores(db, USER_ID, "term1-sql") == {
        lesson[1]: 3 for lesson in V1_LESSONS if lesson[0] == "term1-sql"
    }
