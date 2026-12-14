import json
import shutil
from pathlib import Path

import nbformat
import pytest

from modules.lite import browser_notebook, prepare_contents

FIXTURES = Path(__file__).parent / "fixtures"


def test_browser_setup_has_a_unique_id_and_strips_outputs():
    cell = nbformat.v4.new_code_cell(
        'print("import plotly")',
        id="browser-setup",
        execution_count=1,
        outputs=[nbformat.v4.new_output("stream", name="stdout", text="example")],
    )
    source = nbformat.v4.new_notebook(cells=[cell])

    notebook = browser_notebook(source)

    setup, code = notebook["cells"]
    assert setup["cell_type"] == "code"
    assert setup["id"] and setup["id"] != code["id"]
    assert setup["source"] == [
        "# Browser setup. Runs once per session.\n",
        "%pip install tzdata",
    ]
    assert code["outputs"] == [] and code["execution_count"] is None
    assert cell["outputs"] and cell["execution_count"] == 1


@pytest.mark.parametrize(
    "source",
    ["import os, plotly.express as px", ["%matplotlib inline\n", "from plotly import io"]],
)
def test_plotly_imports_get_the_pinned_install(source):
    notebook = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell()])
    notebook.cells[0].source = source

    browser = browser_notebook(notebook)

    assert browser["cells"][0]["source"][1] == (
        '%pip install tzdata "plotly[express]==7.2.0"'
    )


def test_pymongo_notebook_is_skipped():
    notebook = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell("from pymongo import MongoClient")],
    )
    assert browser_notebook(notebook) is None


def test_prepare_contents_filters_lessons_and_preserves_sources(tmp_path):
    content = tmp_path / "content"
    shutil.copytree(FIXTURES, content)
    courses = content / "courses"
    lessons = courses / "term1/lessons"
    source = lessons / "01-first/lesson.ipynb"
    original = source.read_bytes()
    shutil.copytree(source.parent, lessons / "03-percent%slug")
    unpublished = lessons / "02-second/lesson.json"
    unpublished.write_text('{"title": "Second lesson", "published": false}')
    unpublished_course = courses / "analytics/lessons/01-later"
    (unpublished_course / "lesson.json").write_text(
        '{"title": "Later lesson", "published": true}'
    )
    shutil.copyfile(source, unpublished_course / "lesson.ipynb")
    out_dir = tmp_path / "files"

    prepare_contents(content, out_dir)

    assert sorted(path.name for path in out_dir.iterdir()) == ["first.ipynb"]
    notebook = json.loads((out_dir / "first.ipynb").read_text(encoding="utf-8"))
    nbformat.validate(notebook)
    assert source.read_bytes() == original


def test_matplotlib_notebook_hides_the_float_deprecation_warning():
    notebook = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell("import matplotlib.pyplot as plt")],
    )

    setup = browser_notebook(notebook)["cells"][0]["source"]

    assert setup[1] == "%pip install tzdata\n"
    assert setup[2:] == [
        "import warnings\n",
        'warnings.filterwarnings("ignore", message=r"The \\w+ parameter as float")',
    ]
