from datetime import UTC, datetime, timedelta

import pytest

from modules.progress import (
    course_progress,
    mark_done,
    record_visit,
    resume_lesson,
    unmark,
)


@pytest.fixture(autouse=True)
def published_courses(db):
    db.terms.insert_many(
        [
            {"slug": "term1", "number": 1, "title": "One", "published": True},
            {"slug": "other", "number": 2, "title": "Other", "published": True},
        ]
    )
    db.courses.insert_many(
        [
            {"slug": "term1", "term": "term1", "published": True},
            {"slug": "other", "term": "other", "published": True},
        ]
    )


def test_mark_done_is_idempotent_and_counts_only_this_course(db):
    db.lessons.insert_many(
        [
            {"slug": "first", "course_slug": "term1", "order": 1, "published": True},
            {"slug": "second", "course_slug": "term1", "order": 2, "published": True},
            {"slug": "other", "course_slug": "other", "order": 1, "published": True},
        ]
    )
    mark_done(db, "learner", "first")
    mark_done(db, "learner", "first")
    mark_done(db, "someone-else", "second")
    assert (
        db.progress.count_documents({"user_id": "learner", "lesson_slug": "first"}) == 1
    )
    assert course_progress(db, "learner", "term1") == {"done": 1, "total": 2}
    assert course_progress(db, "missing", "term1") == {"done": 0, "total": 2}


def test_unmark_keeps_visit_and_removes_only_done(db):
    db.lessons.insert_one(
        {"slug": "first", "course_slug": "term1", "order": 1, "published": True}
    )
    mark_done(db, "learner", "first")
    record_visit(db, "learner", "first")
    unmark(db, "learner", "first")
    doc = db.progress.find_one({"user_id": "learner", "lesson_slug": "first"})
    assert doc["done_at"] is None
    assert doc["last_visit_at"] is not None


def test_record_visit_and_resume_use_last_visit_then_first_lesson(db):
    db.lessons.insert_many(
        [
            {"slug": "first", "course_slug": "term1", "order": 1, "published": True},
            {"slug": "second", "course_slug": "term1", "order": 2, "published": True},
        ]
    )
    assert resume_lesson(db, "learner", "term1")["slug"] == "first"
    record_visit(db, "learner", "first")
    record_visit(db, "learner", "second")
    old = datetime.now(UTC) - timedelta(minutes=1)
    db.progress.update_one({"lesson_slug": "second"}, {"$set": {"last_visit_at": old}})
    record_visit(db, "learner", "first")
    assert resume_lesson(db, "learner", "term1")["slug"] == "first"
    assert (
        db.progress.count_documents({"user_id": "learner", "last_visit_at": None}) == 0
    )
