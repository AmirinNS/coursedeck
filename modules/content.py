"""Discover and validate the file-based course catalog. No database access."""

import json
import math
import re
from pathlib import Path

SLUG = re.compile(r"[^/\\]+")
LESSON_FOLDER = re.compile(r"(\d{2,})-([^/\\]+)")


class CatalogError(Exception):
    """A content problem with a plain message for discovery and import."""


def resolve_inside(root, relative, label):
    """Resolve a content path, rejecting traversal and symlink escapes."""
    root = Path(root).resolve()
    if not isinstance(relative, str) or not relative.strip():
        raise CatalogError(f"{label} must be a non-empty path.")
    path = Path(relative)
    try:
        resolved = (root / path).resolve()
    except (OSError, RuntimeError) as exc:
        raise CatalogError(f"{label} {relative!r}: {exc}") from exc
    if not resolved.is_relative_to(root):
        raise CatalogError(f"{label} {relative!r} must stay inside {root}.")
    return resolved


def read_json(path, root):
    root = Path(root).resolve()
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(root)
        except ValueError as exc:
            raise CatalogError(f"{path}: manifest leaves {root}.") from exc
    path = resolve_inside(root, str(candidate), "Manifest")
    try:
        return json.loads(path.read_text(encoding="utf-8")), path
    except json.JSONDecodeError as exc:
        raise CatalogError(f"{path}: invalid JSON: {exc.msg}") from exc
    except OSError as exc:
        raise CatalogError(f"{path}: {exc.strerror or exc}") from exc
    except UnicodeError as exc:
        raise CatalogError(f"{path}: file is not valid UTF-8.") from exc


def text(data, key, path):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{path}: {key} must be a non-empty string.")
    return value.strip()


def boolean(data, key, path, default=False):
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise CatalogError(f"{path}: {key} must be true or false.")
    return value


def discover(content_root):
    """Return terms, courses and lessons in the shape the importer expects."""
    root = Path(content_root).resolve()
    courses_root = resolve_inside(root, "courses", "Courses directory")
    if not courses_root.is_dir():
        raise CatalogError(f"{courses_root}: courses directory is missing.")
    terms_path = root / "terms.json"
    terms = []
    if terms_path.exists() or terms_path.is_symlink():
        data, terms_path = read_json(terms_path, root)
        if not isinstance(data, list):
            raise CatalogError(f"{terms_path}: terms must be a list.")
        seen = set()
        for term in data:
            if not isinstance(term, dict):
                raise CatalogError(f"{terms_path}: each term must be an object.")
            slug = text(term, "slug", terms_path)
            if slug in seen:
                raise CatalogError(f"{terms_path}: duplicate term slug {slug!r}.")
            seen.add(slug)
            number = term.get("number", 0)
            if type(number) not in (int, float) or not math.isfinite(number):
                raise CatalogError(f"{terms_path}: number must be a finite number.")
            terms.append(
                {
                    "slug": slug,
                    "title": text(term, "title", terms_path),
                    "number": number,
                    "focus": term.get("focus", ""),
                    "published": boolean(term, "published", terms_path),
                }
            )
    term_slugs = {term["slug"] for term in terms}
    courses = []
    lessons = []
    course_slugs = set()
    lesson_slugs = set()
    for course_dir in sorted(courses_root.iterdir(), key=lambda path: path.name):
        if course_dir.is_symlink():
            resolve_inside(root, str(course_dir), "Course directory")
        if not course_dir.is_dir():
            continue
        course_path = resolve_inside(
            root, str(course_dir / "course.json"), "Course manifest"
        )
        if not course_path.is_file():
            raise CatalogError(f"{course_path}: course manifest is missing.")
        data, course_path = read_json(course_path, root)
        if not isinstance(data, dict):
            raise CatalogError(f"{course_path}: course manifest must be an object.")
        slug = course_dir.name
        if not SLUG.fullmatch(slug) or slug in {".", ".."}:
            raise CatalogError(f"{course_dir}: invalid course slug {slug!r}.")
        if slug in course_slugs:
            raise CatalogError(f"{course_path}: duplicate course slug {slug!r}.")
        course_slugs.add(slug)
        term = data.get("term")
        if terms and term not in term_slugs:
            raise CatalogError(f"{course_path}: unknown term {term!r}.")
        order = data.get("order", 0)
        if type(order) is not int:
            raise CatalogError(f"{course_path}: order must be an integer.")
        for key in ("summary", "description", "level"):
            if key in data and not isinstance(data[key], str):
                raise CatalogError(f"{course_path}: {key} must be a string.")
        hours = data.get("hours", 0)
        if type(hours) not in (int, float) or not math.isfinite(hours) or hours < 0:
            raise CatalogError(
                f"{course_path}: hours must be a finite non-negative number."
            )
        recommended_next = data.get("recommended_next")
        if recommended_next is not None and not isinstance(recommended_next, str):
            raise CatalogError(
                f"{course_path}: recommended_next must be a slug or null."
            )
        courses.append(
            {
                "slug": slug,
                "title": text(data, "title", course_path),
                "term": term,
                "order": order,
                "published": boolean(data, "published", course_path),
                "summary": data.get("summary", "").strip(),
                "description": data.get("description", "").strip(),
                "level": data.get("level", "").strip(),
                "hours": hours,
                "recommended_next": recommended_next,
            }
        )
        lessons_root = resolve_inside(
            root, str(course_dir / "lessons"), "Lessons directory"
        )
        if not lessons_root.is_dir():
            raise CatalogError(f"{lessons_root}: lessons directory is missing.")
        for lesson_dir in sorted(lessons_root.iterdir(), key=lambda path: path.name):
            if lesson_dir.is_symlink():
                resolve_inside(root, str(lesson_dir), "Lesson directory")
            if not lesson_dir.is_dir():
                continue
            match = LESSON_FOLDER.fullmatch(lesson_dir.name)
            if match is None:
                raise CatalogError(
                    f"{lesson_dir}: lesson folder must be named NN-<slug>."
                )
            lesson_path = resolve_inside(
                root,
                str(lesson_dir / "lesson.json"),
                "Lesson manifest",
            )
            if not lesson_path.is_file():
                raise CatalogError(f"{lesson_path}: lesson manifest is missing.")
            lesson, lesson_path = read_json(lesson_path, root)
            if not isinstance(lesson, dict):
                raise CatalogError(f"{lesson_path}: lesson manifest must be an object.")
            lesson_slug = match.group(2)
            if lesson_slug in {".", ".."}:
                raise CatalogError(
                    f"{lesson_dir}: invalid lesson slug {lesson_slug!r}."
                )
            if lesson_slug in lesson_slugs:
                raise CatalogError(
                    f"{lesson_path}: duplicate lesson slug {lesson_slug!r}."
                )
            lesson_slugs.add(lesson_slug)
            minutes = lesson.get("minutes")
            if minutes is not None and (type(minutes) is not int or minutes < 0):
                raise CatalogError(
                    f"{lesson_path}: minutes must be a non-negative integer."
                )
            video_id = lesson.get("reelhost_video_id")
            if video_id is not None and (
                not isinstance(video_id, str) or not video_id.strip()
            ):
                raise CatalogError(
                    f"{lesson_path}: reelhost_video_id must be a string or null."
                )
            notebook = resolve_inside(
                root,
                str(lesson_dir / "lesson.ipynb"),
                "Lesson notebook",
            )
            published = boolean(lesson, "published", lesson_path)
            if published and not notebook.is_file():
                raise CatalogError(
                    f"{notebook}: notebook not found for published lesson."
                )
            weeks = lesson.get("weeks", [])
            if not isinstance(weeks, (str, list)):
                raise CatalogError(f"{lesson_path}: weeks must be text or a list.")
            lessons.append(
                {
                    "slug": lesson_slug,
                    "course": slug,
                    "title": text(lesson, "title", lesson_path),
                    "code": lesson.get("code"),
                    "weeks": weeks,
                    "order": int(match.group(1)),
                    "notebook": str(notebook.relative_to(root)),
                    "reelhost_video_id": video_id.strip() if video_id else None,
                    "published": published,
                    "minutes": minutes,
                }
            )

    for course in courses:
        target = course["recommended_next"]
        if target is not None and target not in course_slugs:
            raise CatalogError(
                f"{courses_root / course['slug'] / 'course.json'}: "
                f"unknown recommended_next {target!r}."
            )
    courses.sort(key=lambda course: (course["order"], course["slug"]))
    lessons.sort(key=lambda lesson: (lesson["course"], lesson["order"], lesson["slug"]))
    return {"terms": terms, "courses": courses, "lessons": lessons}
