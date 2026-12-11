"""Read-only catalog page queries and safe notebook path resolution."""

from pathlib import Path
from urllib.parse import quote

from modules import progress
from modules.catalog import CatalogError
from modules.content import resolve_inside
from modules.lite import BROWSER_SLUG
from sources import config


def open_courses(db):
    """Published standalone courses in catalog order."""
    return list(db.courses.find({"published": True}).sort([("order", 1), ("slug", 1)]))


def course_cards(db, user_id=None):
    """Published courses with published lesson counts and optional learner progress."""
    counts = {
        doc["_id"]: doc["count"]
        for doc in db.lessons.aggregate(
            [
                {"$match": {"published": True}},
                {"$group": {"_id": "$course_slug", "count": {"$sum": 1}}},
            ]
        )
    }
    cards = []
    for course in open_courses(db):
        doc = dict(course)
        doc["lesson_count"] = counts.get(course["slug"], 0)
        if user_id is not None:
            doc["counts"] = progress.course_progress(db, user_id, course["slug"])
        cards.append(doc)
    return cards


def recommended_next(db, course):
    """Return the configured next course only while its target is published."""
    target = course.get("recommended_next")
    if not target:
        return None
    return db.courses.find_one({"slug": target, "published": True})


def course_page(db, slug):
    course = db.courses.find_one({"slug": slug, "published": True})
    if course is None:
        return None
    lessons = list(
        db.lessons.find(
            {
                "course_slug": slug,
                "published": True,
            }
        ).sort([("order", 1), ("slug", 1)])
    )
    return course, lessons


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


def lite_file(lite_dir, relative):
    """Return a build file that stays inside the active release directory."""
    try:
        path = resolve_inside(lite_dir, relative, "JupyterLite file")
        return path if path.is_file() else None
    except (CatalogError, OSError, RuntimeError, ValueError):
        return None


def lite_url(lesson, lite_dir, lite_host):
    """Link to the browser copy when the active build contains one."""
    slug = lesson["slug"]
    if not lite_host or not BROWSER_SLUG.fullmatch(slug):
        return None
    filename = f"{slug}.ipynb"
    if lite_file(lite_dir, f"files/{filename}") is None:
        return None
    return f"https://{lite_host}/notebooks/index.html?path={filename}"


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
