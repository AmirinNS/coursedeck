"""Stage and activate a static JupyterLite release.

Run the build in its own environment with only the lite dependency group.

    UV_PROJECT_ENVIRONMENT=.venv-lite uv run --frozen --no-default-groups \\
        --group lite python scripts/build_lite.py stage \\
        --content content --builds lite-builds
"""

import argparse
import fcntl
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules.lite import prepare_contents

BUILD_NAME = re.compile(r"[0-9]{8}T[0-9]{12}Z")
PLOTLY_SCRIPT = '<script src="https://cdn.plot.ly/plotly-4.1.1.min.js"></script>'


def stage(content, builds):
    build = builds.resolve() / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        contents = tmp / "files"
        prepare_contents(content, contents)
        build.mkdir(parents=True)
        try:
            subprocess.run(
                [
                    str(Path(sys.executable).parent / "jupyter"),
                    "lite", "build",
                    "--lite-dir", str(tmp),
                    "--contents", str(contents),
                    "--output-dir", str(build),
                    "--apps", "notebooks",
                    "--apps", "tree",
                    "--no-sourcemaps",
                    "--no-unused-shared-packages",
                ],
                cwd=tmp,
                check=True,
                stdout=sys.stderr,
            )
            index = build / "notebooks/index.html"
            html = index.read_text(encoding="utf-8")
            if "</head>" not in html:
                raise ValueError(f"Missing </head> in {index}")
            index.write_text(
                html.replace("</head>", f"{PLOTLY_SCRIPT}</head>", 1),
                encoding="utf-8",
            )
            subprocess.run(["chmod", "-R", "a+rX", str(build)], check=True)
        except (OSError, ValueError, subprocess.CalledProcessError):
            shutil.rmtree(build)
            raise
    print(build)


def activate(builds, link, build):
    builds = builds.resolve()
    build = build.resolve()
    if (
        build.parent != builds
        or not BUILD_NAME.fullmatch(build.name)
        or not (build / "notebooks/index.html").is_file()
    ):
        raise ValueError(f"Expected a staged build directly inside {builds}: {build}")

    with TemporaryDirectory(dir=link.parent) as directory:
        staged_link = Path(directory) / link.name
        staged_link.symlink_to(build, target_is_directory=True)
        os.replace(staged_link, link)

    previous = sorted(
        (
            path for path in builds.iterdir()
            if path != build
            and BUILD_NAME.fullmatch(path.name)
            and not path.is_symlink()
            and path.is_dir()
        ),
        reverse=True,
    )
    for path in previous[2:]:
        shutil.rmtree(path)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    stage_parser = commands.add_parser("stage")
    stage_parser.add_argument("--content", type=Path, required=True)
    stage_parser.add_argument("--builds", type=Path, required=True)
    activate_parser = commands.add_parser("activate")
    activate_parser.add_argument("--builds", type=Path, required=True)
    activate_parser.add_argument("--link", type=Path, required=True)
    activate_parser.add_argument("build", type=Path)
    args = parser.parse_args()
    args.builds.mkdir(parents=True, exist_ok=True)
    # Keep activation and pruning from racing a build or another activation.
    with (args.builds / ".build-lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.command == "stage":
            stage(args.content, args.builds)
        else:
            activate(args.builds, args.link, args.build)


if __name__ == "__main__":
    main()
