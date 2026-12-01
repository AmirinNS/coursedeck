"""Quiz file validation and server-side grading. Direct PyMongo calls."""
import json
import re
from pathlib import Path

from sources import config
from sources.functions import utcnow


class QuizError(Exception):
    """An invalid quiz file, with a plain message."""


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise QuizError(f"{label} must be a non-empty string.")
    return value.strip()


def load_quiz(slug, quiz_dir=None):
    """Load a quiz from the configured folder; return None when it is absent."""
    quiz_dir = Path(quiz_dir or config.QUIZ_DIR)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
        raise QuizError("Invalid quiz slug.")
    path = quiz_dir / f"{slug}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        raise QuizError(f"Could not read quiz {slug}: {exc}") from exc
    if not isinstance(data, dict) or data.get("lesson") != slug:
        raise QuizError(f"Quiz {slug} must name its lesson.")
    questions = data.get("questions")
    if not isinstance(questions, list) or not 3 <= len(questions) <= 5:
        raise QuizError(f"Quiz {slug} must contain 3 to 5 questions.")
    clean = []
    for number, item in enumerate(questions, 1):
        if not isinstance(item, dict):
            raise QuizError(f"Quiz {slug} question {number} must be an object.")
        question = _text(item.get("question"), f"Quiz {slug} question {number}")
        choices = item.get("choices")
        if not isinstance(choices, list) or not 2 <= len(choices) <= 5:
            raise QuizError(f"Quiz {slug} question {number} must have 2 to 5 choices.")
        choices = [_text(choice, f"Quiz {slug} choice") for choice in choices]
        answer = item.get("answer")
        if type(answer) is not int or not 0 <= answer < len(choices):
            raise QuizError(f"Quiz {slug} question {number} has an invalid answer.")
        clean.append({
            "question": question,
            "choices": choices,
            "answer": answer,
            "explanation": _text(item.get("explanation"), f"Quiz {slug} explanation"),
        })
    return {"lesson": slug, "questions": clean}


def grade(quiz, answers):
    """Grade submitted choices. Missing and out-of-range choices are wrong."""
    results = []
    score = 0
    for index, question in enumerate(quiz["questions"]):
        answer = answers[index] if index < len(answers) else None
        correct = (
            type(answer) is int
            and 0 <= answer < len(question["choices"])
            and answer == question["answer"]
        )
        score += int(correct)
        results.append({
            "question": question["question"],
            "choices": question["choices"],
            "answer": answer,
            "correct_answer": question["answer"],
            "correct": correct,
            "explanation": question["explanation"],
        })
    return {"score": score, "total": len(results), "results": results}


def save_result(db, user_id, lesson_slug, score, total):
    """Keep the best score and count every attempt atomically."""
    return db.quiz_results.update_one(
        {"user_id": user_id, "lesson_slug": lesson_slug},
        {
            "$max": {"best": score},
            "$inc": {"attempts": 1},
            "$set": {"updated_at": utcnow()},
        },
        upsert=True,
    )
