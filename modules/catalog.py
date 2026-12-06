"""Catalog import and deterministic notebook rendering. Direct PyMongo, no ORM."""

import hashlib
import re
from pathlib import Path
from urllib.parse import quote

import nbformat
from nbconvert import HTMLExporter

from modules.content import CatalogError, discover, resolve_inside


def _course_document(course, published_terms):
    doc = {
        "slug": course["slug"].strip(),
        "title": course["title"].strip(),
        "term": course.get("term"),
        "order": course.get("order", 0),
        "published": bool(
            course.get("published", course.get("term") in published_terms)
        ),
    }
    for key in (
        "summary",
        "description",
        "level",
        "hours",
        "recommended_next",
    ):
        if key in course:
            doc[key] = (
                course[key].strip() if isinstance(course[key], str) else course[key]
            )
    return doc


def _term_document(term):
    return {
        "slug": term["slug"].strip(),
        "title": term["title"].strip(),
        "number": term.get("number", 0),
        "focus": term.get("focus", ""),
        "published": bool(term.get("published", False)),
    }


def _lesson_metadata(lesson):
    doc = {
        "slug": lesson["slug"].strip(),
        "course_slug": lesson["course"].strip(),
        "title": lesson["title"].strip(),
        "weeks": lesson.get("weeks", []),
        "order": lesson.get("order", 0),
        "published": lesson["published"],
        "notebook_path": (lesson.get("notebook") or "").strip() or None,
        "reelhost_video_id": lesson.get("reelhost_video_id"),
    }
    for key in ("code", "minutes"):
        if key in lesson:
            doc[key] = lesson[key]
    return doc


def render_html(path, course_slug=None):
    """Render a trusted notebook, rewriting relative assets for published lessons."""
    try:
        notebook = nbformat.read(path, as_version=4)
        nbformat.validate(notebook)
        exporter = HTMLExporter(template_name="basic")
        html, _ = exporter.from_notebook_node(notebook)
    except Exception as exc:
        raise CatalogError(f"Could not render notebook {path.name}: {exc}") from exc
    if course_slug:
        html = re.sub(
            r"""(\bsrc=["'])assets/([^"'<>]+)(["'])""",
            lambda match: (
                f"{match.group(1)}/courses/{quote(course_slug, safe='')}"
                f"/assets/{quote(match.group(2), safe='/%')}{match.group(3)}"
            ),
            html,
        )
    return html


def content_tree_hash(content_root):
    """Hash sorted relative file paths and bytes, rejecting symlink escapes."""
    root = Path(content_root).resolve()
    digest = hashlib.sha256()
    for path in sorted(
        root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()
    ):
        try:
            resolved = path.resolve()
        except (OSError, RuntimeError) as exc:
            raise CatalogError(f"{path}: {exc}") from exc
        if not resolved.is_relative_to(root):
            raise CatalogError(f"{path}: path leaves the content directory.")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def import_if_changed(db, content_root, force=False):
    """Import only when the whole content tree differs from the last import."""
    catalog = discover(content_root)
    digest = content_tree_hash(content_root)
    previous = db.content_imports.find_one({"_id": "catalog"})
    if not force and previous and previous.get("content_hash") == digest:
        return None
    counts = import_catalog(db, catalog, content_root)
    db.content_imports.replace_one(
        {"_id": "catalog"},
        {"_id": "catalog", "content_hash": digest},
        upsert=True,
    )
    return counts


def import_catalog(db, catalog, content_root):
    """Replace catalog documents, preserving unchanged notebook HTML and learner data.

    Returns created, updated and unchanged counts for published lessons.
    Missing courses and lessons are unpublished, never deleted.
    """
    content_root = Path(content_root).resolve()
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    db.courses.create_index("slug", unique=True)
    db.lessons.create_index("slug", unique=True)
    db.terms.create_index("slug", unique=True)

    for term in catalog.get("terms", []):
        doc = _term_document(term)
        existing = db.terms.find_one({"slug": doc["slug"]})
        if existing is None:
            db.terms.insert_one(doc)
        else:
            previous = {key: value for key, value in existing.items() if key != "_id"}
            if previous != doc:
                db.terms.replace_one({"_id": existing["_id"]}, doc)

    published_terms = {
        term["slug"] for term in catalog.get("terms", []) if term.get("published")
    }
    for course in catalog["courses"]:
        doc = _course_document(course, published_terms)
        existing = db.courses.find_one({"slug": doc["slug"]})
        if existing is None:
            db.courses.insert_one(doc)
        else:
            previous = {key: value for key, value in existing.items() if key != "_id"}
            if previous != doc:
                db.courses.replace_one({"_id": existing["_id"]}, doc)

    for lesson in catalog["lessons"]:
        doc = _lesson_metadata(lesson)
        existing = db.lessons.find_one({"slug": doc["slug"]})
        if doc["notebook_path"]:
            path = resolve_inside(content_root, doc["notebook_path"], "Notebook")
            if not path.is_file() and doc["published"]:
                raise CatalogError(f"{path}: notebook not found.")
            if path.is_file():
                content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                unchanged = (
                    existing is not None
                    and existing.get("content_hash") == content_hash
                )
                doc["content_hash"] = content_hash
                if unchanged and "html" in existing:
                    doc["html"] = existing["html"]
                    doc["content_hash"] = existing["content_hash"]
                elif doc["published"]:
                    doc["html"] = render_html(path, doc["course_slug"])

        previous = (
            {key: value for key, value in existing.items() if key != "_id"}
            if existing is not None
            else None
        )
        changed = previous != doc
        if existing is None:
            db.lessons.insert_one(doc)
            if doc["published"]:
                counts["created"] += 1
        elif changed:
            db.lessons.replace_one({"_id": existing["_id"]}, doc)
            if doc["published"]:
                counts["updated"] += 1
        elif doc["published"]:
            counts["unchanged"] += 1

    course_slugs = {course["slug"] for course in catalog["courses"]}
    lesson_slugs = {lesson["slug"] for lesson in catalog["lessons"]}
    db.courses.update_many(
        {"slug": {"$nin": list(course_slugs)}},
        {"$set": {"published": False}},
    )
    db.lessons.update_many(
        {"slug": {"$nin": list(lesson_slugs)}},
        {"$set": {"published": False}},
    )
    for lesson in catalog["lessons"]:
        if not lesson["published"]:
            db.lessons.update_one(
                {"slug": lesson["slug"]}, {"$set": {"published": False}}
            )
    return counts
