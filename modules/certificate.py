"""Issue and read one permanent certificate per learner and course."""

import secrets

from pymongo.errors import DuplicateKeyError

from modules import completion, final, progress
from sources.functions import utcnow


def issue(db, user_id, course_slug):
    """Return the existing certificate or issue one when the learner is eligible."""
    existing = for_course(db, user_id, course_slug)
    if existing is not None:
        return existing
    user = db.users.find_one({"_id": user_id})
    name = user.get("display_name", "").strip() if user else ""
    course = db.courses.find_one({"slug": course_slug, "published": True})
    if (
        not name
        or course is None
        or not completion.course_complete(db, user_id, course_slug)
    ):
        return None
    best = (
        final.best_result(db, user_id, course_slug, passed_only=True)
        if final.summary(db, course_slug) is not None
        else None
    )
    certificate = {
        "id": secrets.token_urlsafe(16),
        "user_id": user_id,
        "course_slug": course_slug,
        "course_title": course["title"],
        "display_name": name,
        "issued_at": utcnow(),
        "lesson_count": progress.course_progress(db, user_id, course_slug)["total"],
        "final_result": best,
    }
    try:
        db.certificates.insert_one(certificate)
    except DuplicateKeyError:
        pass
    return for_course(db, user_id, course_slug)


def for_course(db, user_id, course_slug):
    if user_id is None:
        return None
    return db.certificates.find_one({"user_id": user_id, "course_slug": course_slug})


def find(db, certificate_id):
    return db.certificates.find_one({"id": certificate_id})


def for_user(db, user_id):
    return list(db.certificates.find({"user_id": user_id}).sort("issued_at", -1))
