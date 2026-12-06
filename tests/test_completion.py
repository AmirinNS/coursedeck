import pytest

from modules import completion, progress
from sources.functions import utcnow


@pytest.fixture
def course(db):
    db.courses.insert_one({"slug": "course", "title": "Course", "published": True})
    db.lessons.insert_many(
        [
            {"slug": "first", "course_slug": "course", "order": 1, "published": True},
            {"slug": "second", "course_slug": "course", "order": 2, "published": True},
            {"slug": "hidden", "course_slug": "course", "order": 3, "published": False},
        ]
    )


def test_completion_requires_a_signed_in_learner_and_published_lessons(db, course):
    assert not completion.course_complete(db, None, "course")
    db.lessons.update_many({"course_slug": "course"}, {"$set": {"published": False}})
    assert not completion.course_complete(db, "learner", "course")
    assert not completion.course_complete(db, "learner", "missing")


def test_completion_ignores_unpublished_lessons_and_requires_every_published_one(
    db, course
):
    progress.mark_done(db, "learner", "first")
    assert not completion.course_complete(db, "learner", "course")
    progress.mark_done(db, "learner", "second")
    assert completion.course_complete(db, "learner", "course")


def test_completion_requires_a_passed_final_only_when_one_exists(db, course):
    progress.mark_done(db, "learner", "first")
    progress.mark_done(db, "learner", "second")
    assert completion.course_complete(db, "learner", "course")
    db.final_keys.insert_one({"_id": "course", "title": "Final", "questions": []})
    assert not completion.course_complete(db, "learner", "course")
    db.final_attempts.insert_one(
        {
            "user_id": "learner",
            "final_slug": "course",
            "submitted_at": utcnow(),
            "result": {"score": 1, "total": 2, "passed": False},
            "score_fraction": 0.5,
            "started_at": None,
        }
    )
    assert not completion.course_complete(db, "learner", "course")
    db.final_attempts.update_one(
        {},
        {
            "$set": {
                "result.passed": True,
                "result.score": 2,
                "score_fraction": 1,
            }
        },
    )
    assert completion.course_complete(db, "learner", "course")


def test_unpublished_course_is_never_complete(db, course):
    progress.mark_done(db, "learner", "first")
    progress.mark_done(db, "learner", "second")
    db.courses.update_one({"slug": "course"}, {"$set": {"published": False}})
    assert not completion.course_complete(db, "learner", "course")
