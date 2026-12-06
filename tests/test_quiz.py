import json
from pathlib import Path

import pytest

from modules.quiz import QuizError, grade, load_quiz, save_result

FIXTURES = Path(__file__).parent / "fixtures"
FIRST_NOTEBOOK = "courses/term1/lessons/01-first/lesson.ipynb"


@pytest.fixture
def quiz():
    return load_quiz("first", FIRST_NOTEBOOK, FIXTURES)


def test_load_quiz_and_grade(quiz):
    assert quiz["lesson"] == "first"
    result = grade(quiz, [1, 0, 2])
    assert result["score"] == 3
    assert result["total"] == 3
    assert all(item["correct"] for item in result["results"])


def test_missing_and_out_of_range_answers_are_wrong(quiz):
    result = grade(quiz, [0, None, 99])
    assert result["score"] == 0
    assert [item["correct"] for item in result["results"]] == [False, False, False]
    assert result["results"][2]["correct_answer"] == 2


@pytest.mark.parametrize(
    "change",
    [
        {"questions": []},
        {
            "questions": [
                {"question": "Q", "choices": ["one"], "answer": 0, "explanation": "No"}
            ]
        },
    ],
)
def test_load_quiz_rejects_invalid_files(tmp_path, change):
    folder = tmp_path / "courses/term1/lessons/01-first"
    folder.mkdir(parents=True)
    notebook = folder / "lesson.ipynb"
    notebook.write_text("{}", encoding="utf-8")
    data = {
        "questions": [
            {
                "question": "Q",
                "choices": ["one", "two"],
                "answer": 0,
                "explanation": "Yes",
            },
        ]
    }
    data.update(change)
    (folder / "quiz.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(QuizError):
        load_quiz("first", str(notebook.relative_to(tmp_path)), tmp_path)


def test_missing_quiz_returns_none():
    assert (
        load_quiz("second", "courses/term1/lessons/02-second/lesson.ipynb", FIXTURES)
        is None
    )


def test_best_score_keeps_max_and_counts_attempts(db):
    save_result(db, "learner", "first", 1, 3)
    save_result(db, "learner", "first", 3, 3)
    doc = db.quiz_results.find_one({"user_id": "learner", "lesson_slug": "first"})
    assert doc["best"] == 3
    assert doc["attempts"] == 2
    assert doc["updated_at"] is not None
