<img src="static/img/logo.svg" alt="coursedeck" width="204" height="40">

# coursedeck

Self-hosted course platform that renders Jupyter notebook lessons and plays lesson videos from [reelhost](https://github.com/AmirinNS/reelhost) through its API.

## What it does

- Shows published courses and later-term syllabi.
- Renders owner-written notebooks with code highlighting, outputs, images and maths.
- Mints signed reelhost embed links on the server and caches them in MongoDB.
- Lets learners sign up, mark lessons done, resume their last lesson and take server-graded quizzes.
- Serves notebook downloads only for known published lessons and links each notebook to Google Colab.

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

The `content/` directory is mounted read-only. On web startup, the catalog is imported only when its SHA-256 hash differs from the last successful import recorded in MongoDB. Notebooks that have not changed are not rendered again.

`REELHOST_URL` and `REELHOST_API_KEY` come from the environment. Both are optional for local use. Without an API key, lessons still render and show a plain video-unavailable notice.

Useful commands:

```bash
# Follow web logs
docker compose logs -f web

# Force a content import
docker compose exec web python scripts/import_content.py --catalog content/catalog.json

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

## Content format

Course content is kept outside the application code under `content/`:

```text
content/
  catalog.json
  notebooks/
    term1/
      lesson.ipynb
  quizzes/
    lesson.json
```

`catalog.json` contains `program`, `terms`, `courses` and `lessons`. Notebook paths are relative to the catalog's directory. Published lessons require an existing notebook. Unpublished syllabus lessons may set `notebook` to `null`.

Each quiz file matches a lesson slug and contains 3 to 5 multiple-choice questions. The `answer` field is a zero-based choice index. Answers stay on the server until submission.

See [docs/content.md](docs/content.md) for the full lesson and quiz authoring steps.

## Importing content

Run the importer from the repository root:

```bash
uv run python scripts/import_content.py --catalog content/catalog.json
```

It prints created, updated and unchanged lesson counts. Imports are idempotent. Unchanged notebooks keep their stored HTML, while changed notebooks are rendered again.

Docker Compose runs the same importer with `--if-changed` before waitress starts.

## Security

- Quiz answers are graded on the server. Correct answer indexes are not sent to the browser before submission.
- `REELHOST_API_KEY` stays on the server. Learners receive only short-lived signed embed links.
- Notebook downloads resolve stored lesson slugs and reject paths outside the content directory.
- State-changing forms use CSRF protection. Passwords are hashed and session cookies are HTTP-only.
- Lesson notebooks are trusted owner content rendered without escaping and imported only by the owner's CLI.
- Use a strong `SECRET_KEY`, HTTPS, restricted MongoDB access and a reelhost API key scoped to the intended videos in production.

## Screenshots

The lesson page and phone shots are from the live site, with the intro video streaming from
reelhost. The others are from a local Docker run without a reelhost key, so their video box
shows the notice a lesson falls back to when reelhost is down.

![Demo: catalog, course, lesson, quiz and mark as done](docs/screenshots/demo.gif)

| Lesson page | Notebook with KaTeX maths |
|---|---|
| ![Lesson page with course outline](docs/screenshots/lesson.png) | ![Rendered notebook](docs/screenshots/lesson-notebook.png) |

| Catalog | Course |
|---|---|
| ![Six-term catalog](docs/screenshots/catalog.png) | ![Course page with lesson list](docs/screenshots/course.png) |

| Quiz after submit | Phone (390 px) |
|---|---|
| ![Graded quiz with explanations](docs/screenshots/quiz-result.png) | ![Lesson on a phone](docs/screenshots/lesson-phone.png) |

## Layout

- `coursedeck.py` is the Flask entrypoint and route layer.
- `modules/` holds catalog, page, progress, quiz and reelhost logic.
- `sources/` holds configuration and shared helpers.
- `templates/` and `static/` hold the Jinja templates, CSS and JavaScript.
- `scripts/import_content.py` is the owner-run content importer.
- `tests/` contains unit and integration tests with a real local MongoDB test database.
