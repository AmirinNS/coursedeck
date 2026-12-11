<img src="static/img/logo.svg" alt="coursedeck" width="204" height="40">

# coursedeck

Self-hosted course platform that renders Jupyter notebook lessons and plays lesson videos from [reelhost](https://github.com/AmirinNS/reelhost) through its API.

## What it does

- Shows published standalone courses with level, hours, lesson count and learner progress.
- Renders owner-written notebooks with code highlighting, outputs, images and maths.
- Mints signed reelhost embed links on the server and caches them in MongoDB.
- Lets learners sign up, mark lessons done, resume their last lesson and take server-graded quizzes.
- Serves notebook downloads only for known published lessons and links each notebook to Google Colab.
- Opens each lesson notebook in JupyterLite on a separate hostname, so learners can run the code in their browser with no install.

The source lives at [github.com/AmirinNS/coursedeck](https://github.com/AmirinNS/coursedeck).

## Live site

https://coursedeck.amirinns.site runs on a home server behind a Cloudflare Tunnel. Every
Term 1 lesson is readable without an account, and its intro video streams from
https://reelhost.amirinns.site. Register to track progress and keep quiz scores.

## Stack

- Flask with thin routes and functional modules
- MongoDB through PyMongo, without an ORM
- Jinja2, Bootstrap 5 from a CDN and vanilla JavaScript
- waitress for production WSGI serving
- nbconvert for import-time notebook rendering

## Quick start with Docker Compose

Docker Compose starts two services, `mongo` and `web`. The web service runs waitress on container port 8000 and publishes it at `http://localhost:5080`.

1. Copy the environment example and set a strong `SECRET_KEY`.

   ```bash
   cp .env.example .env
   ```

2. Start the stack.

   ```bash
   docker compose up --build
   ```

3. Open `http://localhost:5080` and register an account.

The `content/` directory is mounted read-only. On web startup, the content tree is validated and imported only when its deterministic SHA-256 hash differs from the last successful import recorded in MongoDB. The hash covers sorted file paths and file bytes. Notebooks that have not changed are not rendered again.

`REELHOST_URL` and `REELHOST_API_KEY` come from the environment. Both are optional for local use. Without an API key, lessons still render and show a plain video-unavailable notice.

Useful commands:

```bash
# Follow web logs
docker compose logs -f web

# Force a content import
docker compose exec web python scripts/import_content.py --force

# Stop the stack, keeping MongoDB data
docker compose down

# Stop the stack and delete MongoDB data
docker compose down -v
```

Before exposing the site, replace the development `SECRET_KEY`, set `SITE_URL` to the public HTTPS origin and configure a reelhost API key if lesson videos are wanted.

## Local development

Use Python 3.12 or newer and `uv`.

```bash
uv sync
cp .env.example .env
# Edit .env, including SECRET_KEY and MONGO_URI.
uv run python coursedeck.py
```

The example environment uses port 5080. Set `APP_ENV=production` to use waitress instead of the native Flask development server.

Run the checks:

```bash
uv run pytest
uv run ruff check .
uv run python scripts/validate_content.py
```

## reelhost API

coursedeck calls reelhost from the server. The browser never receives `REELHOST_API_KEY`.

For a lesson with a `reelhost_video_id`, the server sends:

```http
POST {REELHOST_URL}/api/v1/videos/<video_id>/links
Authorization: Bearer <REELHOST_API_KEY>
Content-Type: application/json
```

```json
{
  "expires_in": 7200
}
```

The expected response contains the signed URL:

```json
{
  "embed_url": "<signed embed URL>"
}
```

coursedeck caches the URL in MongoDB until 10 minutes before its two-hour expiry. A missing key, missing video ID, timeout, non-200 response or malformed response produces one warning log line and the lesson page continues without the video.

## Content layout

Course content is data under `CONTENT_ROOT`. The engine discovers it without code changes.
A second course site uses another content folder and its own `DB_NAME`.

```text
content/
  site.json                      name, tagline, logo, accent, colab_repo, timezone
  courses/
    <course-slug>/
      course.json                title, summary, level, hours, recommended_next, published
      final.json                 optional public final quiz pool
      data/                      datasets served as attachments
      assets/                    images and other files served from the asset route
      lessons/
        <NN>-<lesson-slug>/
          lesson.json            title, minutes, reelhost_video_id, published
          lesson.ipynb
          quiz.json              optional, 3 to 5 questions
```

Every manifest is JSON. Paths are relative to the content root. The validator prints the
file path for each problem and exits nonzero. Published lessons need a valid notebook.
Unpublished lessons may omit the notebook while drafting.

### site.json

The whole file is optional. Missing values use the built-in coursedeck brand.

| Field | Meaning |
|---|---|
| `name` | Site name in the navbar, footer, page titles and SEO. `SITE_NAME` overrides it. |
| `tagline` | Landing-page introduction. Omit it to use the built-in introduction. An explicit value must be non-empty. |
| `logo` | Image path inside the content root, such as `logo.svg`. Omit or use `null` for the built-in mark. Only this file is served by `/site-assets/`. |
| `accent` | Six-digit hex colour such as `#0f7b5f`. Overrides `--cd-accent`; other design tokens keep their defaults. |
| `colab_repo` | Optional `owner/repo/branch`. Builds `/github/<owner>/<repo>/blob/<branch>/content/<notebook>`. Omit to hide the Colab action. |
| `timezone` | Optional IANA name such as `Asia/Kuala_Lumpur`. Certificate issue dates use this zone. Defaults to `UTC`. |

### course.json

| Field | Meaning |
|---|---|
| `title` | Required non-empty display title. |
| `summary` | Optional non-empty description of at most 200 characters. |
| `level` | Optional `Beginner`, `Intermediate` or `Advanced`. |
| `hours` | Optional positive finite number. |
| `recommended_next` | Optional course slug. Unknown slugs fail validation. The link appears only while the target course is published. |
| `published` | Boolean, defaults to `false`. Unpublished courses and their lessons cannot be served. |
| `order` | Optional integer. Courses sort by `order`, then slug. |

The folder name is the course slug and must be unique. Each course needs a `lessons/`
folder. `data/` and `assets/` hold files referenced by its lessons.

### Lesson folders and lesson.json

The folder name is `NN-<lesson-slug>`, where `NN` is at least two digits. The number sets the
lesson order within its course. The slug is the folder name after `NN-` and must be unique
across all courses. `lesson.ipynb` sits beside the manifest.

| Field | Meaning |
|---|---|
| `title` | Required non-empty display title. |
| `minutes` | Optional non-negative integer. Omit when the length is not known. |
| `reelhost_video_id` | Optional reelhost video id. Without it the written lesson still works. |
| `published` | Boolean, defaults to `false`. |
| `code` | Optional short label such as `M1`. Defaults to the uppercase slug in the UI. |
| `weeks` | Optional display text such as `"1–2"`, or a list of week numbers. |

Relative notebook image links such as `assets/report%20chart.png` are rewritten to
`/courses/<course>/assets/report%20chart.png`. Existing percent escapes are preserved.
Notebook HTML remains trusted owner content.

### quiz.json

The file is optional and sits beside `lesson.ipynb`. It has no top-level `lesson` key.
It contains 3 to 5 questions. Each question has `question`, `choices` (2 to 5 strings),
`answer` (zero-based correct choice index) and `explanation`.

```json
{
  "questions": [
    {
      "question": "What does this lesson cover?",
      "choices": ["First option", "Second option", "Third option"],
      "answer": 1,
      "explanation": "The second option matches the lesson."
    }
  ]
}
```

Visitors can submit quizzes. Only signed-in learners have best scores saved.

### final.json and FINAL_KEYS_DIR

An optional `courses/<course-slug>/final.json` defines the public final quiz pool. Set a
`title`, a `pass_percent` from 1 to 100, and a positive integer `questions_per_attempt`
no greater than the size of the `questions` list. Each question contains a stable, unique
`id`, its `question` text, and at least two distinct `choices`. Keep answers and explanations
out of this file.

Keep the private keys in `FINAL_KEYS_DIR`, outside the content root. The importer defaults
to the gitignored `private/finals/` directory. Create one `<course-slug>.json` in that
directory. The file is an object keyed by the public question IDs, each holding `answer`
(the zero-based index in the original choice order) and `explanation` (non-empty text).
The keys file must cover every question ID exactly once.

`uv run python scripts/validate_content.py` checks public pools without requiring keys.
Set `FINAL_KEYS_DIR` in the environment or in `.env` to also validate the private files.
The importer always requires matching keys before it publishes the pool to MongoDB.
Key-only changes are picked up by `--if-changed`. Learners sign in to start and can retry
with a new draw. Results show the score, outcome and missed question numbers.

## Add a course or lesson

Run scaffolds from the repository root. Both create unpublished content by default.

```bash
uv run python scripts/new_course.py statistics "Statistics for Data"
uv run python scripts/new_lesson.py statistics "Sampling and uncertainty"
```

Course cards and course pages omit level and hours when the manifest does not set them.
The scaffold leaves optional course metadata out for the author to fill in.

1. Write the notebook and optional quiz in the generated lesson folder.
2. Fill in the course and lesson manifests. Set `reelhost_video_id` when a video exists.
3. Put datasets in the course `data/` folder and images in `assets/`.
4. Validate with `uv run python scripts/validate_content.py`. This command does not need MongoDB.
5. Set `published: true` on the lesson and course, then validate again.
6. Run `uv run python scripts/import_content.py`. No code change is needed.

Content commits touch only `content/` and use `content(<course>): ...`. Code commits never
touch `content/`.

## Importing content

Run the importer from the repository root:

```bash
uv run python scripts/import_content.py
uv run python scripts/import_content.py --if-changed
uv run python scripts/import_content.py --force
```

`--content-root <path>` selects another folder. `CONTENT_ROOT` supplies the default.
The importer prints created, updated and unchanged published-lesson counts. Imports are
idempotent. Unchanged notebooks keep their stored HTML. Removed courses and lessons are
marked unpublished, never deleted, so learner records remain intact.

Docker Compose validates and runs the same importer with `--if-changed` before waitress
starts. `--force` re-imports regardless of the saved tree hash and records the new hash.

### v1 upgrade and rollback note

Phase A upgrades the v1 layout without changing lesson slugs, URLs, video ids or learner
records. A rollback to v1 is different from a Phase A force import. The v1 CLI has no
`--force`, and its explicit `--catalog` import drops stored HTML when moved notebook paths
have unchanged v1 content hashes.

After checking out the v1 tag, invalidate `content_hash` only for the 16 migrated lessons,
then run the v1 explicit import. Do not unset hashes for unrelated lessons and do not
modify `progress` or `quiz_results`.

```javascript
// mongosh, against the intended database only
db.lessons.updateMany(
   {slug: {$in: [
     "m1-vectors-and-matrices", "m2-matrix-operations", "m3-derivatives-and-gradients",
     "m4-probability-and-bayes-theorem", "m5-random-variables-and-distributions",
     "p1-numpy-arrays", "p2-pandas-basics", "p3-loading-and-cleaning-data",
     "p4-groupby-merge-and-reshape", "p5-visualization",
     "s1-relational-model-and-select", "s2-filtering-and-aggregation", "s3-joins",
     "s4-ctes-and-window-functions", "s5-mongodb-aggregation-and-python",
     "term1-project-eda"
   ]}},
   {$unset: {content_hash: ""}}
 )
```

```bash
uv run python scripts/import_content.py --catalog content/catalog.json
```

This scoped recovery re-renders the old notebook paths without touching learner data.
When reapplying Phase A after this rollback, run `uv run python scripts/import_content.py --force`
to restore the migrated notebook paths. The v1 explicit import leaves the saved Phase A tree
digest in MongoDB, so a digest-based import can skip this step.

## Run lessons in the browser

The "Open in browser" button opens a lesson in JupyterLite. The code runs in the learner's browser through Pyodide, with no server compute. JupyterLite lives on its own hostname (`lite.amirinns.site` in production). coursedeck's cookies are tied to the main hostname, so code a learner runs there cannot act on their account.

The same coursedeck process serves both hostnames. When a request's host equals `LITE_HOST`, it serves only files from the active build in `LITE_DIR` (default `lite-dist` at the project root) and the JupyterLite heartbeat. Every app page returns 404 there. With `LITE_HOST` unset or no build, the button stays hidden.

Each published lesson gets a browser copy with outputs stripped and a setup cell that installs `tzdata`, plus plotly 7.2.0 for lessons that use plotly. Lessons that import `pymongo` get no copy and no button, because they need a MongoDB server.

Build in a separate environment that holds only the `lite` dependency group:

```bash
UV_PROJECT_ENVIRONMENT=.venv-lite uv run --frozen --no-default-groups --group lite \
    python scripts/build_lite.py stage --content content --builds lite-builds
UV_PROJECT_ENVIRONMENT=.venv-lite uv run --frozen --no-default-groups --group lite \
    python scripts/build_lite.py activate --builds lite-builds --link lite-dist <build path>
```

`stage` prints the new build's path. `activate` points the `lite-dist` symlink at it and keeps the newest three builds. To roll back, activate an older build from `lite-builds/`. No restart is needed. For local testing, run the app with `LITE_HOST=lite.localhost:<port>` and open `http://lite.localhost:<port>/`.

Learners' browsers load Pyodide from cdn.jsdelivr.net, plotly.js from cdn.plot.ly and plotly from PyPI.

JupyterLite saves a learner's edited copy in their browser and keeps it after a rebuild. To get a newer version of a lesson, a learner downloads their edits if they want them, then deletes the file in JupyterLite's file browser and opens the lesson again.

## Security

- Quiz answers are graded on the server. Correct answer indexes are not sent to the browser before submission.
- `REELHOST_API_KEY` stays on the server. Learners receive only short-lived signed embed links.
- Notebook downloads resolve stored lesson slugs and reject paths outside the content directory.
- Course assets and data resolve inside both the selected bucket and course directory. Traversal, symlink aliases and symlink loops return 404. Inline SVG responses use a CSP sandbox.
- The branding route serves only the logo configured in `site.json`.
- State-changing forms use CSRF protection. Passwords are hashed and session cookies are HTTP-only.
- There is no web password reset. The owner runs `scripts/reset_password.py --list` to find an account and `--email <address>` to set a new password at a hidden prompt.
- Lesson notebooks are trusted owner content rendered without escaping and imported only by the owner's CLI.
- The JupyterLite hostname serves only static build files from inside the active build. coursedeck cookies set no `Domain`, so browsers never send them there.
- Use a strong `SECRET_KEY`, HTTPS, restricted MongoDB access and a reelhost API key scoped to the intended videos in production.

## Screenshots

The public pages and phone shot come from the live site, with lesson video streamed from
reelhost. The final quiz and certificate shots come from a local run using test data.

| Catalog | Course |
|---|---|
| ![Course catalog showing four available courses](docs/screenshots/catalog.png) | ![Math for Data Science course page with five lessons](docs/screenshots/course.png) |

| Lesson | Notebook maths |
|---|---|
| ![Vectors and matrices lesson with reelhost video and course outline](docs/screenshots/lesson.png) | ![Notebook section with rendered KaTeX vector equations](docs/screenshots/lesson-notebook.png) |

| Final quiz | Certificate |
|---|---|
| ![Sample final quiz with three answers selected](docs/screenshots/final-quiz.png) | ![Course certificate for Nur Aisyah binti Abdul Rahman](docs/screenshots/certificate.png) |

| Phone (390 px) | |
|---|---|
| ![Vectors and matrices lesson on a phone](docs/screenshots/lesson-phone.png) | |

## Layout

- `coursedeck.py` is the Flask entrypoint and route layer.
- `modules/` holds catalog, page, progress, quiz and reelhost logic.
- `sources/` holds configuration and shared helpers.
- `templates/` and `static/` hold the Jinja templates, CSS and JavaScript.
- `scripts/import_content.py` is the owner-run content importer.
- `scripts/validate_content.py` validates manifests, quizzes and notebooks without MongoDB.
- `scripts/build_lite.py` stages and activates the JupyterLite build.
- `scripts/reset_password.py` lists accounts and sets a new password for one (owner-run).
- `scripts/new_course.py` and `scripts/new_lesson.py` scaffold unpublished content.
- `tests/` contains unit and integration tests with a real local MongoDB test database.
