"""Learner progress and resume queries. Direct PyMongo calls, no global DB."""

from sources.functions import utcnow


def published_course_slugs(db):
    """Courses learners can currently open, including the Phase-A term check."""
    terms = set(db.terms.distinct("slug", {"published": True}))
    return set(
        db.courses.distinct(
            "slug",
            {"published": True, "term": {"$in": list(terms)}},
        )
    )


def _lessons(db, course_slug):
    if course_slug not in published_course_slugs(db):
        return []
    return list(
        db.lessons.find(
            {
                "course_slug": course_slug,
                "published": True,
            }
        ).sort([("order", 1), ("slug", 1)])
    )


def mark_done(db, user_id, lesson_slug):
    """Mark a lesson done without changing its last visit."""
    return db.progress.update_one(
        {"user_id": user_id, "lesson_slug": lesson_slug},
        {"$set": {"done_at": utcnow()}, "$setOnInsert": {"last_visit_at": utcnow()}},
        upsert=True,
    )


def unmark(db, user_id, lesson_slug):
    """Clear done while preserving the learner's place in the course."""
    return db.progress.update_one(
        {"user_id": user_id, "lesson_slug": lesson_slug},
        {"$set": {"done_at": None}, "$setOnInsert": {"last_visit_at": None}},
        upsert=True,
    )


def course_progress(db, user_id, course_slug):
    lessons = _lessons(db, course_slug)
    done = db.progress.count_documents(
        {
            "user_id": user_id,
            "lesson_slug": {"$in": [item["slug"] for item in lessons]},
            "done_at": {"$ne": None},
        }
    )
    return {"done": done, "total": len(lessons)}


def record_visit(db, user_id, lesson_slug):
    db.progress.update_one(
        {"user_id": user_id, "lesson_slug": lesson_slug},
        {"$set": {"last_visit_at": utcnow()}, "$setOnInsert": {"done_at": None}},
        upsert=True,
    )


def resume_lesson(db, user_id, course_slug=None):
    """Return the most recently visited published lesson, or the first one.

    With a course slug, restrict visits and the fallback to that course.
    """
    query = {}
    lessons = None
    if course_slug is not None:
        lessons = _lessons(db, course_slug)
        query["lesson_slug"] = {"$in": [item["slug"] for item in lessons]}
    else:
        lessons = list(
            db.lessons.find(
                {
                    "published": True,
                    "course_slug": {"$in": list(published_course_slugs(db))},
                }
            ).sort(
                [
                    ("course_slug", 1),
                    ("order", 1),
                    ("slug", 1),
                ]
            )
        )
        query["lesson_slug"] = {"$in": [item["slug"] for item in lessons]}
    visit = db.progress.find_one(
        {"user_id": user_id, "last_visit_at": {"$ne": None}, **query},
        sort=[("last_visit_at", -1)],
    )
    if visit is not None:
        lesson = db.lessons.find_one({"slug": visit["lesson_slug"], "published": True})
        if lesson is not None:
            return lesson
    return lessons[0] if lessons else None
