"""Course final quiz validation and grading."""

import random
from decimal import Decimal
from math import ceil
from pathlib import Path

from bson import ObjectId
from pymongo import ReturnDocument

from modules.content import CatalogError, read_json, text
from sources.functions import utcnow


def load_pool(content_root, course_slug):
    """Load the optional public question pool for a discovered course."""
    root = Path(content_root).resolve()
    path = root / "courses" / course_slug / "final.json"
    if not path.exists() and not path.is_symlink():
        return None
    pool, path = read_json(path, root)
    if not isinstance(pool, dict) or set(pool) != {
        "title",
        "pass_percent",
        "questions_per_attempt",
        "questions",
    }:
        raise CatalogError(
            f"{path}: expected title, pass_percent, questions_per_attempt and questions."
        )

    title = text(pool, "title", path)
    pass_percent = pool["pass_percent"]
    if type(pass_percent) not in (int, float) or not 1 <= pass_percent <= 100:
        raise CatalogError(f"{path}: pass_percent must be between 1 and 100.")
    count = pool["questions_per_attempt"]
    questions = pool["questions"]
    if not isinstance(questions, list):
        raise CatalogError(f"{path}: questions must be a list.")
    if type(count) is not int or not 1 <= count <= len(questions):
        raise CatalogError(
            f"{path}: questions_per_attempt must be a positive integer within the pool size."
        )

    clean = []
    ids = set()
    for number, item in enumerate(questions, 1):
        label = f"{path}: question {number}"
        if not isinstance(item, dict) or set(item) != {"id", "question", "choices"}:
            raise CatalogError(f"{label}: expected only id, question and choices.")
        question_id = text(item, "id", label)
        if "\x00" in question_id:
            raise CatalogError(
                f"{label}: question id must not contain a null character."
            )
        if question_id in ids:
            raise CatalogError(f"{label}: duplicate question id.")
        ids.add(question_id)
        prompt = text(item, "question", label)
        choices = item["choices"]
        if not isinstance(choices, list) or len(choices) < 2:
            raise CatalogError(f"{label}: expected at least two choices.")
        if not all(isinstance(choice, str) and choice.strip() for choice in choices):
            raise CatalogError(f"{label}: choices must be non-empty strings.")
        clean_choices = [choice.strip() for choice in choices]
        if len(set(clean_choices)) != len(clean_choices):
            raise CatalogError(f"{label}: choices must be distinct.")
        clean.append({"id": question_id, "question": prompt, "choices": clean_choices})

    return {
        "title": title,
        "pass_percent": pass_percent,
        "questions_per_attempt": count,
        "questions": clean,
    }


def load_keys(content_root, keys_dir, course_slug, pool):
    """Load matching private answers with zero-based indexes into the public choices."""
    root = Path(keys_dir).resolve()
    path = root / f"{course_slug}.json"
    if root.is_relative_to(Path(content_root).resolve()):
        raise CatalogError(f"{path}: final keys must be outside the content directory.")
    if not path.exists() and not path.is_symlink():
        raise CatalogError(f"{path}: final keys file is missing.")
    keys, path = read_json(path, root)
    ids = {item["id"] for item in pool["questions"]}
    if not isinstance(keys, dict) or set(keys) != ids:
        raise CatalogError(f"{path}: keys must match the public question ids exactly.")

    clean = {}
    for number, item in enumerate(pool["questions"], 1):
        label = f"{path}: question {number}"
        key = keys[item["id"]]
        if not isinstance(key, dict) or set(key) != {"answer", "explanation"}:
            raise CatalogError(f"{label}: expected answer and explanation.")
        answer = key["answer"]
        if type(answer) is not int or not 0 <= answer < len(item["choices"]):
            raise CatalogError(f"{label}: answer must index one of the choices.")
        clean[item["id"]] = {
            "answer": answer,
            "explanation": text(key, "explanation", label),
        }

    return clean


def published_course(db, course_slug):
    return db.courses.find_one(
        {"slug": course_slug, "published": True}, {"slug": 1, "title": 1}
    )


def summary(db, course_slug):
    """Return public metadata for an imported final."""
    return db.final_keys.find_one(
        {"_id": course_slug},
        {"title": 1, "pass_percent": 1, "questions_per_attempt": 1},
    )


def start_attempt(db, user_id, course_slug):
    """Create an attempt with everything needed to grade the exact draw later."""
    if user_id is None or published_course(db, course_slug) is None:
        return None
    pool = db.final_keys.find_one({"_id": course_slug})
    if pool is None:
        return None

    rng = random.SystemRandom()
    questions = pool["questions"]
    count = pool["questions_per_attempt"]
    owner = {"user_id": user_id, "final_slug": course_slug}
    previous = db.final_attempts.find_one(
        owner,
        {"questions.id": 1, "choice_orders": 1},
        sort=[("started_at", -1), ("_id", -1)],
    )
    previous_ids = [item["id"] for item in previous["questions"]] if previous else []
    draw = rng.sample(questions, count)
    if count < len(questions) and {item["id"] for item in draw} == set(previous_ids):
        # With a spare question, make the next set differ from the previous draw.
        spare = [item for item in questions if item["id"] not in previous_ids]
        draw[rng.randrange(count)] = rng.choice(spare)

    orders = [
        rng.sample(range(len(item["choices"])), len(item["choices"])) for item in draw
    ]
    if (
        previous
        and [item["id"] for item in draw] == previous_ids
        and orders == previous["choice_orders"]
    ):
        orders[0][0], orders[0][1] = orders[0][1], orders[0][0]

    return db.final_attempts.insert_one(
        {
            **owner,
            "title": pool["title"],
            "pass_percent": pool["pass_percent"],
            "questions": [
                {
                    "id": item["id"],
                    "question": item["question"],
                    "choices": [item["choices"][index] for index in order],
                }
                for item, order in zip(draw, orders, strict=True)
            ],
            "choice_orders": orders,
            "keys": {item["id"]: pool["keys"][item["id"]] for item in draw},
            "started_at": utcnow(),
            "submitted_at": None,
        }
    ).inserted_id


def _attempt_filter(user_id, course_slug, attempt_id):
    if user_id is None or not ObjectId.is_valid(attempt_id):
        return None
    return {"_id": ObjectId(attempt_id), "user_id": user_id, "final_slug": course_slug}


def get_attempt(db, user_id, course_slug, attempt_id):
    """Read the owner-bound attempt fields that can be rendered."""
    view = _attempt_filter(user_id, course_slug, attempt_id)
    if view is None:
        return None
    return db.final_attempts.find_one(
        view,
        {"title": 1, "questions.question": 1, "questions.choices": 1, "result": 1},
    )


def valid_choices(questions, answers):
    """Preserve valid displayed indexes and flag answers that need correction."""
    return [
        answer if type(answer) is int and 0 <= answer < len(item["choices"]) else None
        for item, answer in zip(questions, answers, strict=True)
    ]


def required_correct(pass_percent, total):
    return ceil(Decimal(str(pass_percent)) * total / 100)


def submit_attempt(db, user_id, course_slug, attempt_id, answers):
    """Grade the stored draw once, returning only the public result."""
    owner = _attempt_filter(user_id, course_slug, attempt_id)
    if owner is None:
        return None
    pending = {**owner, "submitted_at": None}
    attempt = db.final_attempts.find_one(pending)
    if attempt is None:
        return None
    questions = attempt["questions"]
    total = len(questions)
    if len(answers) != total or None in valid_choices(questions, answers):
        return None

    wrong = [
        number
        for number, (item, order, choice) in enumerate(
            zip(questions, attempt["choice_orders"], answers, strict=True), 1
        )
        if order[choice] != attempt["keys"][item["id"]]["answer"]
    ]
    score = total - len(wrong)
    result = {
        "score": score,
        "total": total,
        "passed": score * 100 >= Decimal(str(attempt["pass_percent"])) * total,
        "wrong_questions": wrong,
    }
    updated = db.final_attempts.find_one_and_update(
        pending,
        {
            "$set": {
                "submitted_at": utcnow(),
                "result": result,
                "score_fraction": score / total,
            }
        },
        projection={"result": 1},
        return_document=ReturnDocument.AFTER,
    )
    return updated["result"] if updated else None


def best_result(db, user_id, course_slug, *, passed_only=False):
    """Read the highest scoring finished attempt, optionally requiring a pass."""
    if user_id is None:
        return None
    query = {"user_id": user_id, "final_slug": course_slug, "submitted_at": {"$ne": None}}
    if passed_only:
        query["result.passed"] = True
    attempt = db.final_attempts.find_one(
        query,
        {"result.score": 1, "result.total": 1, "result.passed": 1},
        sort=[("score_fraction", -1), ("result.passed", -1), ("started_at", -1)],
    )
    return attempt["result"] if attempt else None
