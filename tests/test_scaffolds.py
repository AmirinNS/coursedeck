import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from modules.catalog import import_catalog
from modules.content import discover
from scripts.validate_content import validate_content

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


def run_script(name, *args, root):
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / name),
            *args,
            "--content-root",
            str(root),
        ],
        cwd=ROOT,
        env={**os.environ, "MONGO_URI": "mongodb://127.0.0.1:1", "connect": "false"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_scaffolds_create_valid_unpublished_content(tmp_path):
    result = run_script("new_course.py", "sample", "Sample Course", root=tmp_path)
    assert result.returncode == 0, result.stderr
    result = run_script("new_lesson.py", "sample", "First Steps", root=tmp_path)
    assert result.returncode == 0, result.stderr
    result = run_script("new_lesson.py", "sample", "Next Steps", root=tmp_path)
    assert result.returncode == 0, result.stderr
    catalog = discover(tmp_path)
    assert [lesson["slug"] for lesson in catalog["lessons"]] == [
        "first-steps",
        "next-steps",
    ]
    assert catalog["courses"][0]["published"] is False
    assert all(lesson["published"] is False for lesson in catalog["lessons"])
    assert validate_content(tmp_path) == []
    assert (tmp_path / "courses/sample/lessons/02-next-steps/lesson.ipynb").is_file()


def test_standalone_validator_needs_no_mongodb(tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    result = run_script("validate_content.py", root=content)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Content is valid."


def test_validator_reports_quiz_and_notebook_paths(tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    folder = content / "courses/term1/lessons/01-first"
    (folder / "lesson.ipynb").write_text("{broken", encoding="utf-8")
    (folder / "quiz.json").write_text("{}", encoding="utf-8")
    errors = validate_content(content)
    assert len(errors) == 2
    assert any("lesson.ipynb" in error for error in errors)
    assert any("quiz.json" in error for error in errors)
    result = run_script("validate_content.py", root=content)
    assert result.returncode == 1
    assert "lesson.ipynb" in result.stdout
    assert "quiz.json" in result.stdout


def test_validator_accepts_nbformat_normalisation(tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    path = content / "courses/term1/lessons/01-first/lesson.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    notebook["cells"][0].pop("id")
    path.write_text(json.dumps(notebook), encoding="utf-8")
    # nbformat supplies the missing cell id while reading. It is valid input,
    # not a parse failure, and validation reports no problem.
    assert validate_content(content) == []


def test_scaffold_into_existing_site_gets_a_published_term(
    tmp_path, db, client, monkeypatch,
):
    terms_path = tmp_path / "terms.json"
    terms_path.write_text(
        json.dumps(
            [
                {"slug": "later", "number": 2, "title": "Later", "published": False},
                {
                    "slug": "foundations",
                    "number": 1,
                    "title": "Foundations",
                    "published": True,
                },
            ]
        ),
        encoding="utf-8",
    )
    assert (
        run_script("new_course.py", "sample", "Sample", root=tmp_path).returncode == 0
    )
    assert (
        run_script("new_lesson.py", "sample", "First Steps", root=tmp_path).returncode
        == 0
    )
    manifest = tmp_path / "courses/sample/course.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["term"] == "foundations"
    data["published"] = True
    manifest.write_text(json.dumps(data), encoding="utf-8")
    lesson = tmp_path / "courses/sample/lessons/01-first-steps/lesson.json"
    data = json.loads(lesson.read_text(encoding="utf-8"))
    data["published"] = True
    lesson.write_text(json.dumps(data), encoding="utf-8")
    assert validate_content(tmp_path) == []
    import_catalog(db, discover(tmp_path), tmp_path)
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(tmp_path))
    assert client.get("/courses/sample").status_code == 200
    assert client.get("/lessons/first-steps").status_code == 200
