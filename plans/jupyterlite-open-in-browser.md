# Plan: Open lessons in the browser with JupyterLite

## Goal

Add an "Open in browser" button to lesson pages. It opens the lesson notebook in JupyterLite at `https://lite.amirinns.site`, so learners can run the code with no install, no Google account and no server compute. JupyterLite runs on its own hostname so code a learner runs there can never act on their coursedeck account. The spike (`~/Projects/coursedeck-drafts/jupyterlite-spike/findings.md`) showed that 28 of 31 lessons already run unchanged and that the other three have known causes.

## Scope

- In scope:
  - A build step that bundles browser copies of the published lessons into a static JupyterLite site.
  - Serving that site on `lite.amirinns.site` from the existing coursedeck process.
  - The button, placed next to Colab.
  - The P1 timing fix.
  - Deploy, tunnel and README notes.
- Out of scope:
  - Self-hosting Pyodide. It loads from cdn.jsdelivr.net, as the owner decided.
  - Removing Colab.
  - The Docker image. With no build there, the button stays hidden on its own.
  - Running S5 (MongoDB) in the browser.
  - Saving learner work on the server.

## Approach

### Milestone 1: Browser copies of lessons (pure functions)

1. Create `modules/lite.py`. It imports only the standard library and `modules.content`, never `sources.config`.
2. Add `browser_notebook(nb)`. It returns a new notebook dict, or `None` when any code cell imports `pymongo` (S5 needs a live MongoDB server). It makes these changes:
   - Strips every code cell's outputs and execution counts. Saved V2 chart outputs would show blank in an untrusted notebook, and the lesson page beside it already shows the results.
   - Prepends one setup code cell with a unique `id` (the lessons are nbformat 4.5, which requires cell ids). The cell holds the comment "Browser setup. Runs once per session." and then `%pip install tzdata` (W2 needs the time zone data, and Pyodide's import detection does not load it). If any code cell imports `plotly`, the line also installs `"plotly[express]==7.2.0"`, pinned to the version whose plotly.js the page preloads (Milestone 2).
3. Add `prepare_contents(content_root, out_dir)`. It calls `modules.content.discover`, keeps lessons where both the course and the lesson are published, and writes `<out_dir>/<slug>.ipynb`. It skips lessons where `browser_notebook` returns `None`, and lessons whose slug does not match `[a-z0-9-]+`. The JupyterLite router decodes `?path=` twice, so a literal `%` would break the link. All 31 current slugs pass.
4. Write `tests/test_lite.py`. Cover these cases:
   - The setup cell is first, has an `id`, and installs `tzdata`.
   - Plotly lessons get the pinned plotly install. Other lessons don't.
   - Outputs are stripped.
   - A `pymongo` notebook returns `None`.
   - `prepare_contents` on the fixtures writes only published lessons with valid slugs and leaves the source notebook unchanged.
   - The output passes `nbformat.validate`.

→ Verify: `uv run pytest tests/test_lite.py` passes. `prepare_contents` on the real `content/` writes 30 files, with no S5.

### Milestone 2: Build script with staged releases

1. Add the build tools without touching the app environment: `uv add --no-sync --group lite jupyterlite-core==0.8.8 jupyterlite-pyodide-kernel==0.8.8 jupyter-server`. Then run `uv lock --check` and diff the runtime packages in `uv.lock` before and after. Runtime versions must not move.
2. Create `scripts/build_lite.py` with two subcommands. It must not import `sources.config` or call `load_dotenv`, because on the server `/srv/coursedeck/.env` is `coursedeck:coursedeck 600` and deploys run as `server2`.
   - `stage --content <dir> --builds <dir>`:
     - Run `prepare_contents` into a temp folder.
     - Run `jupyter lite build --lite-dir <tmp> --contents <tmp>/files --output-dir <builds>/<UTC timestamp> --apps notebooks --apps tree --no-sourcemaps --no-unused-shared-packages`, with `cwd=<tmp>` so `.jupyterlite.doit.db` stays in the temp folder. A test build with these flags was 20 MB, against 73 MB in the spike.
     - Insert `<script src="https://cdn.plot.ly/plotly-4.1.1.min.js"></script>` into the `<head>` of the build's `notebooks/index.html`. `window.Plotly` then exists before any chart output runs, which fixes the spike's blank first chart without a 4.6 MB cell output.
     - Run `chmod -R a+rX` on the build so the `coursedeck` user can read it.
     - Print the build path. A failed build exits non-zero and leaves nothing active.
   - `activate --builds <dir> --link <path> <build>`:
     - Create a temp symlink to `<build>` and `os.replace` it onto `<link>`. Replacing a symlink is atomic, but renaming a directory over a non-empty one fails with "Directory not empty".
     - Keep the newest three builds and delete older ones.
3. Add `LITE_DIR = os.environ.get("LITE_DIR", str(<project root> / "lite-dist"))` to `sources/config.py`, resolved against the project root and not the working directory.
4. Add `LITE_HOST = os.environ.get("LITE_HOST")` to `sources/config.py`, empty by default. On the server it is set to `lite.amirinns.site`.
5. Add `lite-dist`, `lite-builds/` and `.venv-lite/` to `.gitignore`.
6. Document the command, which uses its own environment and only the `lite` group:
   `UV_PROJECT_ENVIRONMENT=.venv-lite uv run --frozen --no-default-groups --group lite python scripts/build_lite.py stage ...`

→ Verify:
- Stage and activate twice in a row locally. The second activation succeeds, and `lite-dist` points at the newer build.
- The repo root has no `.jupyterlite.doit.db`.
- `git status --porcelain` lists only intended files.

### Milestone 3: Serve the lite host and add the button

1. In `coursedeck.py`, add a `before_request` hook that runs when `LITE_HOST` is set and `request.host` equals it. On that host it serves only the build:
   - `/` redirects to `/notebooks/index.html`.
   - `/api/service-worker-heartbeat` returns `ok`. JupyterLite pings this root path, which works here because the site sits at the host root.
   - Any other path resolves inside the resolved `LITE_DIR` with the existing `resolve_inside` pattern. It must be a regular file, or the hook returns 404.
   - Responses carry `X-Robots-Tag: noindex`.
   - No app route, page or cookie is ever served on this host.
2. coursedeck's session and remember cookies set no `Domain`, so browsers never send them to `lite.amirinns.site`. Add a test that asserts `SESSION_COOKIE_DOMAIN` and `REMEMBER_COOKIE_DOMAIN` stay unset.
3. Add `pages.lite_url(lesson, lite_dir, lite_host)` in `modules/pages.py`. It returns `https://<lite_host>/notebooks/index.html?path=<slug>.ipynb` when `lite_host` is set and `<lite_dir>/files/<slug>.ipynb` exists. Otherwise it returns `None`.
4. Pass `lite_url=` from `_render_lesson` next to `colab_url`.
5. In `templates/lesson.html`, add "Open in browser" in both the overflow menu and `.notebook-files`, before Colab. Copy the Colab link's markup: `target="_blank" rel="noopener"` and the visually hidden "(opens in a new tab)".
6. Add these tests to `tests/test_pages.py`:
   - The link shows when the file exists.
   - The link is hidden when the file is missing or `LITE_HOST` is unset.
   - The link is hidden for a `pymongo` lesson.
   - On the lite host:
     - `/` redirects.
     - `/notebooks/index.html` returns 200.
     - The heartbeat returns `ok`.
     - `/login` and `/lessons/<slug>` return 404.
     - `/%2e%2e/coursedeck.py` and a symlink escaping the build both return 404.
   - On the main host, nothing under the build is served.

→ Verify:
- `uv run pytest`, `uv run ruff check .` and `uv run python scripts/validate_content.py` pass.
- Run the app locally with `LITE_HOST=lite.localhost`. The button shows on V2 and not on S5.
- At 375 px, the overflow menu shows three items with no overflow.

### Milestone 4: P1 timing fix (content)

1. In P1 (`content/courses/term1-python/lessons/01-p1-numpy-arrays/lesson.ipynb`), the 4th code cell computes the speedup as `lm / nm`. Change it to print "NumPy sum below timer resolution" when `nm == 0` and the ratio otherwise. The browser timer only measures in 0.1 ms steps.
2. Re-execute P1 with nbclient in the course venv so the saved outputs match the source.
3. This goes in its own content commit: `content(term1-python): handle a zero NumPy timing in P1`.

→ Verify: a fresh nbclient run of P1 passes. P1 runs every cell in JupyterLite.

### Milestone 5: Tunnel, deploy and release checks

1. Local release gate, in a fresh browser profile with `lite.localhost`:
   - V2:
     - Run all without trusting the notebook first. The first newly executed chart draws (non-empty `.js-plotly-plot .main-svg`).
     - Repeat after a kernel restart.
     - Repeat with `cdn.plot.ly` blocked, to confirm that the head preload is what makes it work.
   - W2 and P1: run all, with no errors.
   - One lesson each from Maths, SQL, Statistics and the Term 1 project: run all, with no errors.
   - Rebuild with a tab open and check that it keeps working.
   - Edit a lesson, rebuild, and confirm the edited browser copy is kept.
2. Owner steps, which are manual in the Cloudflare dashboard:
   - Add the public hostname `lite.amirinns.site` on tunnel `Elitedesk`, with service type HTTP and URL `127.0.0.1:55065`.
   - Add `LITE_HOST=lite.amirinns.site` to the server `.env` through the coursedeck role, then run `ansible-playbook site.yml -K --tags coursedeck`.
3. Deploy order. The new build goes live only after the import succeeds:
   1. `git pull --ff-only`
   2. `uv sync --frozen --no-dev`
   3. `UV_PROJECT_ENVIRONMENT=.venv-lite ~/.local/bin/uv run --frozen --no-default-groups --group lite --python /usr/bin/python3 python scripts/build_lite.py stage ...`
   4. `sudo -n systemctl restart coursedeck-web`
   5. After `/health` returns 200, run `build_lite.py activate` with the staged path.

   If the build or the import fails, the previous build stays active. A failed import already stops the site, and the bundle stays in step with the database because both come from the same checkout.
4. Update the coursedeck `README.md`:
   - The "What it does" bullet.
   - A "Run lessons in the browser" section covering the build commands, the lite host, Pyodide loading from jsdelivr, and how a learner gets a newer lesson. JupyterLite keeps a learner's edited copy, so they download their edits, then delete the file in JupyterLite.
5. Update the server-ansible README:
   - The hostname table row.
   - The `LITE_HOST` setting.
   - The deploy steps.
6. Live smoke test:
   - `https://lite.amirinns.site/` redirects, and `/notebooks/index.html` returns 200.
   - The heartbeat returns `ok`.
   - `https://lite.amirinns.site/login` returns 404.
   - V2's button opens the lesson, and Run All draws its first chart.
   - S5 has no button.

→ Verify: the release gate and live checks pass, and CI is green.

## UI / Design

- Prototype: not needed. This is one more link in an existing action group and overflow menu.
- Design spec: follows `DESIGN.md` and the v2 decision that notebook actions sit in the phone overflow menu.
- Screens affected: the lesson page action row and its overflow menu.

## Affected Files

- Files to modify:
  - `coursedeck.py`
  - `modules/pages.py`
  - `sources/config.py`
  - `templates/lesson.html`
  - `tests/test_pages.py`
  - `pyproject.toml`
  - `uv.lock`
  - `.gitignore`
  - `README.md`
  - the P1 `lesson.ipynb`
  - server-ansible: `roles/coursedeck` (`.env` template and defaults) and `README.md`
- New files to create:
  - `modules/lite.py`
  - `scripts/build_lite.py`
  - `tests/test_lite.py`

## Acceptance Criteria

- [ ] Every published lesson except S5 has an "Open in browser" button that opens it on `lite.amirinns.site` in a new tab.
- [ ] The lite host serves only build files and the heartbeat. Every app route returns 404 there, and coursedeck cookies are never sent to it.
- [ ] In a fresh browser profile, V2 runs all cells, and its first newly executed chart draws.
- [ ] W2 and P1 run all cells in the browser with no error.
- [ ] S5 shows no button. Download, and Colab when `colab_repo` is set, still show for every lesson.
- [ ] The build never changes `content/`. Only the P1 fix changes content.
- [ ] A failed build or failed import leaves the previous build active. A second deploy activates cleanly. With no build or no `LITE_HOST`, the button hides instead of erroring.
- [ ] The app's runtime dependencies and their locked versions are unchanged.

## Tests

- Test type: unit (pytest) plus a browser release gate.
- Existing tests to run: `uv run pytest`, `uv run ruff check .`, `scripts/validate_content.py`.
- New tests to add: `tests/test_lite.py`, plus the lite-host, cookie and lesson-page tests in `tests/test_pages.py`.

## Rollback

- Fastest: remove `LITE_HOST` from `.env` and restart. The button hides, and the host stops serving.
- Previous build: `build_lite.py activate` with an older folder from `lite-builds/`. No restart needed.
- Code: revert the feature commit and deploy, then remove the tunnel hostname.

## Dependencies

- New `lite` dependency group: jupyterlite-core 0.8.8, jupyterlite-pyodide-kernel 0.8.8, jupyter-server.
- External services, loaded in the learner's browser:
  - cdn.jsdelivr.net for Pyodide 314.0.8.
  - PyPI for `plotly[express]` 7.2.0 through piplite.
  - cdn.plot.ly for plotly.js 4.1.1.
- Cloudflare tunnel hostname `lite.amirinns.site`, added by the owner in the dashboard.

## Decisions Log

| Decision | Chosen | Alternatives Considered | Why |
|----------|--------|------------------------|-----|
| Run-in-browser technology | JupyterLite with the Pyodide kernel | JupyterHub on the EliteDesk; Colab only | Learner code runs only in the learner's browser, with no server compute or exposure. The spike showed 28/31 lessons work as they are. |
| Pyodide source | jsdelivr CDN | Self-host on the EliteDesk | Owner's choice. No disk or upload cost on the home server. |
| Button placement | Add beside Colab | Replace Colab | Owner's choice. Learners keep Colab, and S5 still has a run option. |
| Origin | Separate hostname `lite.amirinns.site` | Same origin under `/lite/`; a sandboxed iframe; a strict CSP | Owner's choice after both reviews flagged it. The origin is the browser's isolation boundary. A sandboxed iframe breaks JupyterLite's service worker and storage, and a CSP cannot block calls to the app's own URLs. |
| How the lite host is served | Host check in the existing coursedeck process on port 55065 | A separate static server and systemd unit | No new service. Isolation comes from host-only cookies, not from the process. |
| How lessons get into JupyterLite | Bundle at deploy time with `jupyter lite build --contents` | Open from a URL at runtime | JupyterLite 0.8.8 has no `fromURL` support. Bundling also keeps the site static. |
| Release swap | Timestamped build folders plus an atomic symlink replace, keeping three | Rename a staged folder over the live one | Renaming over a non-empty directory fails with "Directory not empty", which both reviewers and a local test confirmed. |
| Activation timing | Activate after the restart and import succeed | Build straight into the live folder | The bundle never goes live ahead of a failed import (Codex finding). |
| Build script config | Command-line arguments only, no `sources.config` | Reuse app config | The server `.env` is 600 and owned by `coursedeck`, while deploys run as `server2` (agy finding, checked on the server). |
| Build size | `--apps notebooks --apps tree --no-sourcemaps --no-unused-shared-packages` | Default build | 20 MB instead of 73 MB. The test build opened M1 with a ready kernel. |
| First-chart race | A plotly.js `<script>` in the build's page head, with plotly pinned to 7.2.0 | Inline plotly.js in the setup cell (4.6 MB autosaved per notebook); a `<script src>` in a cell (still racy) | Loads before any output runs, with no notebook bloat (agy suggestion). Confirmed by the clean-profile gate with the CDN blocked. |
| Browser fixes | A setup cell in the browser copy only | Edit every lesson notebook | The site, the download and Colab stay unchanged. |
| `tzdata` | Install in every browser copy | Only in lessons that use time zones | Small and simple. Detecting time zone use reliably is more code than it saves. |
| Outputs in the browser copy | Strip them | Keep them | Untrusted saved chart outputs render blank, and the lesson page shows results anyway (both reviews). This reverses the first draft. |
| Unsupported lessons | Skip notebooks that import `pymongo`, and hide their button | A `browser: false` flag in `lesson.json` | No schema change, and the rule matches the real cause. |
| JupyterLite windowing override | Not added | `windowingMode: none` (agy) | That was only needed for the spike's scripted checks, not for learners. |
| Learner edits after a rebuild | JupyterLite keeps the learner's copy | Force a reset on each build | That's JupyterLite's normal behavior and it protects learner work. The README explains how to get a newer version. |

## Review log

- 2026-12-11: Codex (codex-cli 0.174.0) and agy (1.5.27) reviewed the first draft. The orchestrator verified the rename failure, the server `.env` permissions, the root heartbeat path, the doit database location and the sourcemap size. Accepted findings:
  - symlink releases;
  - activation after the import;
  - no app config in the build script;
  - directory-URL handling;
  - the heartbeat route;
  - slug constraint and encoded traversal tests;
  - isolated `uv add`;
  - outputs stripped;
  - head preload in place of an inline cell;
  - cell ids;
  - the P1 cell location and message;
  - noindex;
  - a smaller build;
  - a clean-profile V2 gate.

  The same-origin finding went to the owner, who chose the separate hostname. Rejected: the windowing override. Full reviews are in `~/Projects/coursedeck-drafts/jupyterlite-spike/review/`.
