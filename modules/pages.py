"""Read-only catalog page queries and safe notebook path resolution."""

from pathlib import Path
from urllib.parse import quote

from modules import progress
from modules.catalog import CatalogError
from modules.content import resolve_inside
from sources import config


def term_cards(db):
    """Return terms in order with published courses; archival lessons stay hidden."""
    terms = list(db.terms.find().sort([("number", 1), ("order", 1), ("slug", 1)]))
    courses = [
        course
        for course in db.courses.find().sort([("term", 1), ("order", 1), ("slug", 1)])
        if course.get("published")
    ]
    cards = []
    for term in terms:
        term_courses = []
        for course in courses:
            if course.get("term") != term["slug"]:
                continue
            doc = dict(course)
            doc["lessons"] = []
            term_courses.append(doc)
        doc = dict(term)
        doc["courses"] = term_courses
        cards.append(doc)
    return cards


def open_courses(db):
    """Courses in published terms, for the landing page."""
    published = {
        term["slug"] for term in db.terms.find({"published": True}, {"slug": 1})
    }
    return [
        course
        for course in db.courses.find().sort("order", 1)
        if course.get("published") and course.get("term") in published
    ]


def course_page(db, slug):
    course = db.courses.find_one({"slug": slug, "published": True})
    if course is None:
        return None
    term = db.terms.find_one({"slug": course.get("term")})
    if term is None or not term.get("published"):
        return None
    lessons = list(
        db.lessons.find(
            {
                "course_slug": slug,
                "published": True,
            }
        ).sort([("order", 1), ("slug", 1)])
    )
    return course, term, lessons


def published_lesson(db, slug):
    lesson = db.lessons.find_one({"slug": slug, "published": True})
    if lesson is None or lesson["course_slug"] not in progress.published_course_slugs(
        db
    ):
        return None
    return lesson


def lesson_neighbors(db, lesson):
    siblings = list(
        db.lessons.find(
            {
                "course_slug": lesson["course_slug"],
                "published": True,
            }
        ).sort([("order", 1), ("slug", 1)])
    )
    index = next(i for i, item in enumerate(siblings) if item["slug"] == lesson["slug"])
    previous = siblings[index - 1] if index else None
    following = siblings[index + 1] if index + 1 < len(siblings) else None
    return previous, following


def done_slugs(db, user_id):
    if user_id is None:
        return set()
    return set(
        db.progress.distinct(
            "lesson_slug", {"user_id": user_id, "done_at": {"$ne": None}}
        )
    )


def progress_context(db, user_id, course_slug):
    if user_id is None:
        return None
    resume = progress.resume_lesson(db, user_id, course_slug)
    if resume is None:
        return None
    return {
        "counts": progress.course_progress(db, user_id, course_slug),
        "resume": resume,
    }


def quiz_scores(db, user_id, course_slug):
    if user_id is None:
        return {}
    slugs = db.lessons.distinct("slug", {"course_slug": course_slug, "published": True})
    return {
        doc["lesson_slug"]: doc["best"]
        for doc in db.quiz_results.find(
            {
                "user_id": user_id,
                "lesson_slug": {"$in": slugs},
            },
            {"lesson_slug": 1, "best": 1},
        )
    }


def notebook_file(content_root, lesson):
    """Resolve a stored notebook path without allowing traversal or symlink escapes."""
    if not lesson.get("notebook_path"):
        return None
    root = Path(content_root).resolve()
    try:
        path = (root / lesson["notebook_path"]).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not path.is_relative_to(root) or not path.is_file():
        return None
    return path


def colab_url(lesson, site):
    """Build a Colab link from site configuration, or hide it when unset."""
    if not site.get("colab_repo"):
        return None
    owner, repo, branch = site["colab_repo"].split("/")
    path = quote(lesson["notebook_path"], safe="/")
    return (
        f"https://colab.research.google.com/github/{owner}/{repo}"
        f"/blob/{branch}/content/{path}"
    )


def course_file(content_root, course_slug, bucket, relative):
    """Resolve a course asset/data file inside both its bucket and course root."""
    root = Path(content_root).resolve()
    courses_root = root / "courses"
    course_dir = courses_root / course_slug
    bucket_dir = course_dir / bucket
    if any(path.is_symlink() for path in (courses_root, course_dir, bucket_dir)):
        return None
    try:
        course_root = resolve_inside(root, str(course_dir), "Course directory")
        bucket_root = resolve_inside(root, str(bucket_dir), "Course bucket")
        if not bucket_root.is_relative_to(course_root):
            return None
        path = (bucket_root / relative).resolve()
    except (CatalogError, OSError, RuntimeError, ValueError):
        return None
    if not path.is_relative_to(bucket_root) or not path.is_file():
        return None
    return path


def content_root():
    return Path(config.CONTENT_ROOT).resolve()
