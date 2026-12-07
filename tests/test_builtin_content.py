from pathlib import Path

from modules import quiz
from modules.catalog import import_catalog
from modules.content import discover

ROOT = Path(__file__).resolve().parent.parent


def test_builtin_catalog_renders_all_lessons_quizzes_and_videos(
    db, client, monkeypatch,
):
    root = ROOT / "content"
    catalog = discover(root)
    published_courses = [
        course for course in catalog["courses"] if course["published"]
    ]
    published_slugs = {course["slug"] for course in published_courses}
    published_lessons = [
        lesson
        for lesson in catalog["lessons"]
        if lesson["published"] and lesson["course"] in published_slugs
    ]
    expected_quizzes = sum(
        quiz.load_quiz(lesson["slug"], lesson["notebook"], root) is not None
        for lesson in published_lessons
    )
    assert import_catalog(db, catalog, root) == {
        "created": len(published_lessons), "updated": 0, "unchanged": 0,
    }
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(root))
    monkeypatch.setattr(
        "modules.reelhost.embed_url",
        lambda db, video_id: f"https://video.example/embed/{video_id}",
    )
    catalog_page = client.get("/courses").get_data(as_text=True)
    original_slugs = {"term1-python", "term1-sql", "term1-math", "term1-project"}
    assert original_slugs <= published_slugs
    for course in published_courses:
        assert course["title"] in catalog_page
        assert 'href="/courses/' + course["slug"] + '"' in catalog_page
        assert "term" not in course
    for course in catalog["courses"]:
        if not course["published"]:
            assert course["title"] not in catalog_page
            assert 'href="/courses/' + course["slug"] + '"' not in catalog_page
            for lesson in catalog["lessons"]:
                if lesson["course"] == course["slug"]:
                    assert client.get(f"/lessons/{lesson['slug']}").status_code == 404
    assert "Six terms" not in catalog_page
    assert "Term 1 ·" not in catalog_page
    quizzes = 0
    for lesson in published_lessons:
        response = client.get(f"/lessons/{lesson['slug']}")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert lesson["title"] in page
        assert lesson["reelhost_video_id"] in page
        stored = db.lessons.find_one({"slug": lesson["slug"]})
        assert stored["html"] and stored["html"] in page
        quiz_doc = quiz.load_quiz(lesson["slug"], lesson["notebook"], root)
        if quiz_doc is None:
            continue
        quizzes += 1
        assert f'action="/lessons/{lesson["slug"]}/quiz"' in page
        answers = {
            f"answer_{index}": question["answer"]
            for index, question in enumerate(quiz_doc["questions"])
        }
        result = client.post(f"/lessons/{lesson['slug']}/quiz", data=answers)
        assert result.status_code == 200
        assert f"{len(answers)} / {len(answers)} correct" in result.get_data(as_text=True)
    assert quizzes == expected_quizzes
