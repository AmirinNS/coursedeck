import json
from pathlib import Path

import pytest

from modules.quiz import QuizError, grade, load_quiz, save_result

QUIZ_DIR = Path(__file__).parent / "fixtures" / "quizzes"


@pytest.fixture
def quiz():
    return load_quiz("first", QUIZ_DIR)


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


@pytest.mark.parametrize("change", [
    {"lesson": "wrong"},
    {"questions": []},
    {"questions": [{"question": "Q", "choices": ["one"], "answer": 0, "explanation": "No"}]},
])
def test_load_quiz_rejects_invalid_files(tmp_path, change):
    data = {"lesson": "first", "questions": [
        {"question": "Q", "choices": ["one", "two"], "answer": 0, "explanation": "Yes"},
    ]}
    data.update(change)
    (tmp_path / "first.json").write_text(json.dumps(data))
    with pytest.raises(QuizError):
        load_quiz("first", tmp_path)


def test_best_score_keeps_max_and_counts_attempts(db):
    save_result(db, "learner", "first", 1, 3)
    save_result(db, "learner", "first", 3, 3)
    doc = db.quiz_results.find_one({"user_id": "learner", "lesson_slug": "first"})
    assert doc["best"] == 3
    assert doc["attempts"] == 2
    assert doc["updated_at"] is not None
