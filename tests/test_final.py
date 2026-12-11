import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from modules import final
from modules.content import CatalogError
from scripts.import_content import import_content
from scripts.validate_content import validate_content

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_KEYS = Path(__file__).parent / "fixtures_final_keys"
COURSE = "term1"
FINAL_URL = f"/courses/{COURSE}/final"


@pytest.fixture
def final_files(tmp_path):
    root = tmp_path / "content"
    keys_dir = tmp_path / "keys"
    shutil.copytree(FIXTURES, root)
    shutil.copytree(FIXTURE_KEYS, keys_dir)
    return root, keys_dir


def test_load_final_and_keys():
    pool = final.load_pool(FIXTURES, COURSE)
    assert pool["pass_percent"] == 67
    assert pool["questions_per_attempt"] == 3
    assert len(pool["questions"]) == 4
    keys = final.load_keys(FIXTURES, FIXTURE_KEYS, COURSE, pool)
    assert set(keys) == {question["id"] for question in pool["questions"]}
    assert final.load_pool(FIXTURES, "analytics") is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("questions_per_attempt", 0),
        ("questions_per_attempt", True),
        ("questions_per_attempt", 5),
        ("pass_percent", 0),
        ("pass_percent", 101),
        ("title", " "),
    ],
)
def test_rejects_invalid_pool_settings(final_files, field, value):
    root, _ = final_files
    path = root / "courses" / COURSE / "final.json"
    pool = json.loads(path.read_text())
    pool[field] = value
    path.write_text(json.dumps(pool))
    with pytest.raises(CatalogError, match=rf"final\.json: {field}"):
        final.load_pool(root, COURSE)


def test_public_pool_rejects_answers_and_duplicate_ids(final_files):
    root, _ = final_files
    path = root / "courses" / COURSE / "final.json"
    pool = json.loads(path.read_text())
    pool["questions"][0]["answer"] = 1
    path.write_text(json.dumps(pool))
    with pytest.raises(CatalogError, match="only id, question and choices"):
        final.load_pool(root, COURSE)
    del pool["questions"][0]["answer"]
    pool["questions"][1]["id"] = pool["questions"][0]["id"]
    path.write_text(json.dumps(pool))
    with pytest.raises(CatalogError, match="duplicate question id"):
        final.load_pool(root, COURSE)


@pytest.mark.parametrize(
    "problem", ["missing file", "missing id", "extra id", "answer"]
)
def test_rejects_invalid_private_keys(final_files, problem):
    root, keys_dir = final_files
    pool = final.load_pool(root, COURSE)
    path = keys_dir / f"{COURSE}.json"
    keys = json.loads(path.read_text())
    if problem == "missing file":
        path.unlink()
    else:
        if problem == "missing id":
            del keys["add"]
        elif problem == "extra id":
            keys["extra"] = keys["add"]
        else:
            keys["add"]["answer"] = len(pool["questions"][0]["choices"])
        path.write_text(json.dumps(keys))
    with pytest.raises(CatalogError, match=rf"{COURSE}\.json") as error:
        final.load_keys(root, keys_dir, COURSE, pool)
    assert "Fixture key" not in str(error.value)


def test_import_rejects_missing_keys_before_publishing(db, final_files):
    root, keys_dir = final_files
    (keys_dir / f"{COURSE}.json").unlink()
    with pytest.raises(CatalogError, match="final keys file is missing"):
        import_content(db, root, keys_dir, if_changed=True)
    assert db.courses.count_documents({}) == 0
    assert db.final_keys.find_one({"_id": COURSE}) is None


def test_import_refreshes_key_only_edits_and_retires_removed_finals(db, final_files):
    root, keys_dir = final_files
    assert import_content(db, root, keys_dir, if_changed=True)["created"] == 2
    document = db.final_keys.find_one({"_id": COURSE})
    assert document["questions_per_attempt"] == 3
    assert document["keys"]["add"]["answer"] == 1

    path = keys_dir / f"{COURSE}.json"
    keys = json.loads(path.read_text())
    keys["add"]["answer"] = 2
    path.write_text(json.dumps(keys))
    assert import_content(db, root, keys_dir, if_changed=True) is None
    document = db.final_keys.find_one({"_id": COURSE})
    assert document["keys"]["add"]["answer"] == 2

    (root / "courses" / COURSE / "final.json").unlink()
    import_content(db, root, keys_dir, if_changed=True)
    assert db.final_keys.find_one({"_id": COURSE}) is None


@pytest.fixture
def imported_final(db):
    import_content(db, FIXTURES, FIXTURE_KEYS)
    return db.final_keys.find_one({"_id": COURSE})


def test_start_stores_the_draw_as_shown_and_retries_from_the_pool(db, imported_final):
    assert final.start_attempt(db, None, COURSE) is None
    assert final.start_attempt(db, "learner", "analytics") is None
    first = final.start_attempt(db, "learner", COURSE)
    second = final.start_attempt(db, "learner", COURSE)
    attempt = db.final_attempts.find_one({"_id": first})
    retry = db.final_attempts.find_one({"_id": second})
    by_id = {item["id"]: item for item in imported_final["questions"]}
    assert attempt["final_slug"] == COURSE
    assert attempt["user_id"] == "learner"
    assert attempt["pass_percent"] == imported_final["pass_percent"]
    assert attempt["submitted_at"] is None
    assert len(attempt["questions"]) == imported_final["questions_per_attempt"]
    assert set(attempt["keys"]) == {item["id"] for item in attempt["questions"]}
    assert set(attempt["keys"]) != set(retry["keys"])
    for question, order in zip(
        attempt["questions"], attempt["choice_orders"], strict=True
    ):
        question_id = question["id"]
        options = by_id[question_id]["choices"]
        assert sorted(order) == list(range(len(options)))
        assert question["choices"] == [options[index] for index in order]
        assert attempt["keys"][question_id] == imported_final["keys"][question_id]


def test_start_requires_an_imported_final_on_a_published_course(db, imported_final):
    db.courses.update_one({"slug": COURSE}, {"$set": {"published": False}})
    assert final.start_attempt(db, "learner", COURSE) is None
    db.courses.update_one({"slug": COURSE}, {"$set": {"published": True}})
    db.final_keys.delete_one({"_id": COURSE})
    assert final.start_attempt(db, "learner", COURSE) is None
    assert db.final_attempts.count_documents({}) == 0


def test_retry_changes_the_presentation_when_the_pool_has_one_question(
    db, imported_final, monkeypatch
):
    db.final_keys.update_one(
        {"_id": COURSE},
        {
            "$set": {
                "questions": imported_final["questions"][:1],
                "questions_per_attempt": 1,
            }
        },
    )
    monkeypatch.setattr(
        final.random.SystemRandom,
        "sample",
        lambda self, pool, count: list(pool)[:count],
    )
    first = final.start_attempt(db, "learner", COURSE)
    retry = final.start_attempt(db, "learner", COURSE)
    first_draw = db.final_attempts.find_one({"_id": first})["questions"][0]
    retry_draw = db.final_attempts.find_one({"_id": retry})["questions"][0]
    assert first_draw["id"] == retry_draw["id"]
    assert first_draw["choices"] != retry_draw["choices"]


def attempt_choices(db, attempt_id, correct_count):
    attempt = db.final_attempts.find_one({"_id": attempt_id})
    choices = []
    for index, (item, order) in enumerate(
        zip(attempt["questions"], attempt["choice_orders"], strict=True)
    ):
        correct = order.index(attempt["keys"][item["id"]]["answer"])
        choices.append(correct if index < correct_count else (correct + 1) % len(order))
    return choices


@pytest.mark.parametrize(
    ("threshold", "passed"), [(66, True), (66.5, True), (67, False)]
)
def test_submit_uses_the_unrounded_threshold(db, imported_final, threshold, passed):
    db.final_keys.update_one({"_id": COURSE}, {"$set": {"pass_percent": threshold}})
    attempt_id = final.start_attempt(db, "learner", COURSE)
    answers = attempt_choices(db, attempt_id, 2)
    assert final.submit_attempt(db, "learner", COURSE, attempt_id, answers) == {
        "score": 2,
        "total": 3,
        "passed": passed,
        "wrong_questions": [3],
    }


def test_submit_uses_the_stored_draw_after_a_pool_change(db, imported_final):
    db.final_keys.update_one(
        {"_id": COURSE}, {"$set": {"pass_percent": 50, "questions_per_attempt": 4}}
    )
    attempt_id = final.start_attempt(db, "learner", COURSE)
    answers = attempt_choices(db, attempt_id, 2)
    db.final_keys.delete_one({"_id": COURSE})
    result = final.submit_attempt(db, "learner", COURSE, attempt_id, answers)
    assert result == {"score": 2, "total": 4, "passed": True, "wrong_questions": [3, 4]}


def test_submit_rejects_wrong_owner_course_and_invalid_choices(db, imported_final):
    attempt_id = final.start_attempt(db, "learner", COURSE)
    answers = attempt_choices(db, attempt_id, 3)
    assert final.get_attempt(db, "other-user", COURSE, attempt_id) is None
    assert final.submit_attempt(db, "other-user", COURSE, attempt_id, answers) is None
    assert (
        final.submit_attempt(db, "learner", "other-course", attempt_id, answers) is None
    )
    assert final.submit_attempt(db, "learner", COURSE, "invalid", answers) is None
    assert final.submit_attempt(db, "learner", COURSE, attempt_id, answers[:2]) is None
    assert (
        final.submit_attempt(db, "learner", COURSE, attempt_id, [*answers[:2], 99])
        is None
    )
    assert db.final_attempts.find_one({"_id": attempt_id})["submitted_at"] is None
    assert set(final.get_attempt(db, "learner", COURSE, attempt_id)) == {
        "_id",
        "title",
        "questions",
    }


def test_concurrent_submits_finalize_the_attempt_once(db, imported_final):
    attempt_id = final.start_attempt(db, "learner", COURSE)
    answers = attempt_choices(db, attempt_id, 3)
    with ThreadPoolExecutor(max_workers=2) as executor:
        submissions = list(
            executor.map(
                lambda _: final.submit_attempt(
                    db, "learner", COURSE, attempt_id, answers
                ),
                range(2),
            )
        )
    assert submissions.count(None) == 1
    assert final.submit_attempt(db, "learner", COURSE, attempt_id, answers) is None


def test_best_result_survives_a_later_lower_score_and_different_pool_size(
    db, imported_final
):
    assert final.best_result(db, "learner", COURSE) is None
    attempt_id = final.start_attempt(db, "learner", COURSE)
    final.submit_attempt(
        db, "learner", COURSE, attempt_id, attempt_choices(db, attempt_id, 3)
    )
    db.final_keys.update_one({"_id": COURSE}, {"$set": {"questions_per_attempt": 4}})
    retry = final.start_attempt(db, "learner", COURSE)
    final.submit_attempt(db, "learner", COURSE, retry, attempt_choices(db, retry, 3))
    assert final.best_result(db, "learner", COURSE) == {
        "score": 3,
        "total": 3,
        "passed": True,
    }
    assert final.best_result(db, "other-user", COURSE) is None


def csrf_token(response):
    return re.search(rb'name="csrf_token" value="([^"]+)"', response.data)[1].decode()


def register(client, email="final@example.com"):
    token = csrf_token(client.get("/register"))
    response = client.post(
        "/register",
        data={
            "email": email, "password": "password123",
            "password_confirm": "password123", "csrf_token": token,
        },
    )
    assert response.status_code == 302
    return token


def test_final_requires_sign_in_to_start_and_access_attempts(
    protected_client, imported_final
):
    token = csrf_token(protected_client.get("/login"))
    response = protected_client.post(f"{FINAL_URL}/start", data={"csrf_token": token})
    assert response.status_code == 302
    assert response.location.startswith("/login?")
    response = protected_client.get(f"{FINAL_URL}/{'0' * 24}")
    assert response.status_code == 302
    assert response.location.startswith("/login?")


def test_final_post_routes_require_csrf(protected_client, imported_final, db):
    token = register(protected_client)
    assert protected_client.post(f"{FINAL_URL}/start").status_code == 400
    assert db.final_attempts.count_documents({}) == 0
    start = protected_client.post(f"{FINAL_URL}/start", data={"csrf_token": token})
    assert start.status_code == 303
    submit = protected_client.post(start.location, data={"answer_0": "0"})
    assert submit.status_code == 400
    assert db.final_attempts.find_one()["submitted_at"] is None


def test_final_start_is_limited_to_ten_per_minute(protected_client, imported_final, db):
    token = register(protected_client)
    for _ in range(10):
        assert (
            protected_client.post(
                f"{FINAL_URL}/start", data={"csrf_token": token}
            ).status_code
            == 303
        )
    assert (
        protected_client.post(
            f"{FINAL_URL}/start", data={"csrf_token": token}
        ).status_code
        == 429
    )
    assert db.final_attempts.count_documents({}) == 10


def test_attempt_url_is_scoped_to_owner_and_course(protected_client, imported_final):
    token = register(protected_client)
    response = protected_client.post(f"{FINAL_URL}/start", data={"csrf_token": token})
    assert response.status_code == 303
    assert (
        protected_client.get(response.location.replace(COURSE, "analytics")).status_code
        == 404
    )
    protected_client.get("/logout")
    other_token = register(protected_client, email="other@example.com")
    assert protected_client.get(response.location).status_code == 404
    assert (
        protected_client.post(
            response.location, data={"csrf_token": other_token}
        ).status_code
        == 404
    )


def test_final_is_hidden_without_an_imported_pool(protected_client, imported_final, db):
    token = register(protected_client)
    db.final_keys.delete_one({"_id": COURSE})
    assert protected_client.get(FINAL_URL).status_code == 404
    assert (
        protected_client.post(
            f"{FINAL_URL}/start", data={"csrf_token": token}
        ).status_code
        == 404
    )


def test_validator_checks_public_pools_and_checks_keys_only_when_configured(
    final_files,
):
    root, keys_dir = final_files
    assert validate_content(root, keys_dir) == []
    path = keys_dir / f"{COURSE}.json"
    path.unlink()
    assert validate_content(root) == []
    assert validate_content(root, keys_dir) == [f"{path}: final keys file is missing."]
    public_path = root / "courses" / COURSE / "final.json"
    public_path.write_text("{")
    errors = validate_content(root)
    assert len(errors) == 1
    assert errors[0].startswith(f"{public_path}: invalid JSON")


def test_keys_cannot_be_imported_from_the_public_content_tree(final_files):
    root, keys_dir = final_files
    exposed = root / "courses" / COURSE / "assets" / "keys"
    shutil.copytree(keys_dir, exposed)
    pool = final.load_pool(root, COURSE)
    with pytest.raises(CatalogError, match="must be outside the content directory"):
        final.load_keys(root, exposed, COURSE, pool)


def assert_private_fields_absent(*responses):
    private_fields = (
        b"Fixture key",
        b"correct_answer",
        b"Correct answer",
        b"choice_orders",
        b'"keys"',
        b'"answer"',
        b'"explanation"',
    )
    for response in responses:
        assert all(field not in response.data for field in private_fields)


def test_course_and_final_intro_show_public_metadata(
    protected_client, imported_final, db
):
    course_url = f"/courses/{COURSE}"
    course_page = protected_client.get(course_url)
    intro = protected_client.get(FINAL_URL)
    assert course_page.status_code == intro.status_code == 200
    assert f'href="{FINAL_URL}"'.encode() in course_page.data
    assert b"Sign in to start" in intro.data
    assert b"3 questions" in intro.data
    assert b"67% to pass" in intro.data
    assert b"Answer at least 3 correctly" in intro.data
    assert_private_fields_absent(course_page, intro)
    db.final_keys.delete_one({"_id": COURSE})
    assert b"View final quiz" not in protected_client.get(course_url).data


def test_final_flow_fails_retries_with_a_new_draw_and_passes(
    protected_client, imported_final, db
):
    register(protected_client)
    intro = protected_client.get(FINAL_URL)
    start_url = f"{FINAL_URL}/start"
    start = protected_client.post(start_url, data={"csrf_token": csrf_token(intro)})
    assert start.status_code == 303
    first_id = start.location.rsplit("/", 1)[-1]
    first = final.get_attempt(db, db.users.find_one()["_id"], COURSE, first_id)
    attempt = protected_client.get(start.location)
    assert attempt.status_code == 200
    assert attempt.headers["Cache-Control"] == "private, no-store"
    assert attempt.data.count(b"<fieldset>") == 3
    assert b"0 of 3 answered" in attempt.data
    token = csrf_token(attempt)
    incomplete = protected_client.post(
        start.location, data={"csrf_token": token, "answer_0": 0, "answer_1": 99}
    )
    assert incomplete.status_code == 400
    assert b"Answer all questions before submitting." in incomplete.data
    assert b"1 of 3 answered" in incomplete.data
    assert b'name="answer_0" value="0" checked' in incomplete.data

    failed_answers = attempt_choices(db, first["_id"], 0)
    fail_submit = protected_client.post(
        start.location,
        data={
            "csrf_token": token,
            **{f"answer_{i}": choice for i, choice in enumerate(failed_answers)},
        },
    )
    assert fail_submit.status_code == 303
    failure = protected_client.get(fail_submit.location)
    assert b"Failed" in failure.data
    assert b"0 of 3 correct" in failure.data
    assert b"Missed questions 1, 2, 3" in failure.data
    assert b"Try again" in failure.data
    duplicate = protected_client.post(
        start.location,
        data={"csrf_token": token},
        headers={"Accept": "application/json"},
    )
    assert duplicate.status_code == 409
    assert duplicate.is_json
    duplicate_page = protected_client.post(start.location, data={"csrf_token": token})
    assert duplicate_page.status_code == 409
    assert b"This attempt was already submitted" in duplicate_page.data
    assert b"unexpected error" not in duplicate_page.data

    retry = protected_client.post(start_url, data={"csrf_token": csrf_token(failure)})
    assert retry.status_code == 303
    assert retry.location != start.location
    retried_attempt = protected_client.get(retry.location)
    retry_id = retry.location.rsplit("/", 1)[-1]
    second = final.get_attempt(db, db.users.find_one()["_id"], COURSE, retry_id)
    assert {item["question"] for item in first["questions"]} != {
        item["question"] for item in second["questions"]
    }
    pass_answers = attempt_choices(db, second["_id"], 3)
    pass_submit = protected_client.post(
        retry.location,
        data={
            "csrf_token": csrf_token(retried_attempt),
            **{f"answer_{i}": choice for i, choice in enumerate(pass_answers)},
        },
    )
    assert pass_submit.status_code == 303
    success = protected_client.get(pass_submit.location)
    assert b"Passed" in success.data
    assert b"3 of 3 correct" in success.data
    assert b"Continue course" in success.data
    assert b"Your best score is 3 of 3 correct" in protected_client.get(FINAL_URL).data
    assert_private_fields_absent(
        intro,
        start,
        attempt,
        incomplete,
        fail_submit,
        failure,
        duplicate,
        retried_attempt,
        pass_submit,
        success,
    )
