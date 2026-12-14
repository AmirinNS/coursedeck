"""Prepare copies of published notebooks for JupyterLite."""

import ast
import json
import re
from copy import deepcopy
from pathlib import Path

from modules.content import discover

BROWSER_SLUG = re.compile(r"[a-z0-9-]+")


def _imports(source):
    code = "".join(source) if isinstance(source, list) else source
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Standalone IPython magic and shell lines are outside Python syntax.
        tree = ast.parse(re.sub(r"(?m)^([ \t]*)[%!].*$", r"\1pass", code))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module.split(".")[0]


def browser_notebook(nb):
    """Return a browser copy, or None if the lesson requires MongoDB."""
    imports = {
        name
        for cell in nb["cells"]
        if cell["cell_type"] == "code"
        for name in _imports(cell["source"])
    }
    if "pymongo" in imports:
        return None

    notebook = deepcopy(nb)
    cells = notebook["cells"]
    for cell in cells:
        if cell["cell_type"] == "code":
            cell["outputs"] = []
            cell["execution_count"] = None

    cell_ids = {cell.get("id") for cell in cells}
    setup_id = "browser-setup"
    suffix = 1
    while setup_id in cell_ids:
        setup_id = f"browser-setup-{suffix}"
        suffix += 1
    install = "%pip install tzdata"
    if "plotly" in imports:
        install += ' "plotly[express]==7.2.0"'
    source = ["# Browser setup. Runs once per session.\n", install]
    if "matplotlib" in imports:
        # Pyodide's matplotlib canvas passes floats where 3.10 wants ints.
        source[-1] += "\n"
        source += [
            "import warnings\n",
            'warnings.filterwarnings("ignore", message=r"The \\w+ parameter as float")',
        ]
    cells.insert(
        0,
        {
            "cell_type": "code",
            "id": setup_id,
            "metadata": {},
            "execution_count": None,
            "outputs": [],
            "source": source,
        },
    )
    return notebook


def prepare_contents(content_root, out_dir):
    """Write browser copies for the published lessons eligible for JupyterLite."""
    root = Path(content_root).resolve()
    catalog = discover(root)
    published_courses = {c["slug"] for c in catalog["courses"] if c["published"]}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for lesson in catalog["lessons"]:
        slug = lesson["slug"]
        if (
            not lesson["published"]
            or lesson["course"] not in published_courses
            or not BROWSER_SLUG.fullmatch(slug)
        ):
            continue
        source = (root / lesson["notebook"]).read_text(encoding="utf-8")
        notebook = browser_notebook(json.loads(source))
        if notebook is not None:
            (out_dir / f"{slug}.ipynb").write_text(
                json.dumps(notebook, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8",
            )
