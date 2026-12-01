# Plan: coursedeck v1

## Goal

A small self-hosted course platform for the public portfolio, and job-hunt repo 3. It shows Term 1 of the owner's data science curriculum as a real course. Each lesson page renders a Jupyter notebook, plays a short lesson video streamed from reelhost through reelhost's JSON API, and ends with a quiz. Learners can sign up, track progress, resume where they left off, and download the notebook or open it in Colab. Terms 2 to 6 appear as syllabus only.

## Hard rules (every phase, every worker)

- Clean room. Never read, copy or reference employer code. Never name employer products. All course content comes from the owner's own curriculum folder through `content/`.
- House style from `CLAUDE.md`: Flask, PyMongo without an ORM, Bootstrap 5 CDN, vanilla JS, functional `modules/` taking `db` explicitly, thin routes, imports at the top, uv.
- The worker does not write course content. Lesson notebooks, the catalog text and quiz questions are supplied by the orchestrator under `content/`. If content is missing, use the two fixture lessons in `tests/fixtures/` and report the gap.
- Never commit secrets, `.env`, or a real reelhost API key. Tests never call the real reelhost; they use a fake HTTP opener.
- Every phase ends green on `uv run pytest` and a real run of the affected flow.

## Content inputs (supplied by the orchestrator)

- `content/catalog.json`: terms, courses and lessons in order. Each lesson has a `slug`, `title`, `course`, `weeks`, a `notebook` path, an optional `reelhost_video_id`, and `published` (true for Term 1, false for Terms 2 to 6).
- `content/notebooks/term1/*.ipynb`: the Term 1 lesson notebooks and the term project.
- `content/quizzes/<slug>.json`: 3 to 5 multiple-choice questions per lesson, each with `question`, `choices` (2 to 5), `answer` (the index) and `explanation`.

## Scope

- In scope: accounts, a catalog importer, course and term pages, lesson pages rendered from notebooks (code highlighting, math), a reelhost lesson video (signed embed URL minted through reelhost's API and cached), notebook download and Open in Colab, progress (mark done, a per-course progress bar, resume), quizzes graded on the server, a landing page, README, CI and Docker Compose.
- Out of scope for v1: payments, certificates, running code in the browser, discussion or comments, instructor dashboards, lesson authoring in the browser, email.

## Approach

### Phase A: Baseline, auth and content import

1. `git init` (done by the orchestrator before dispatch), keep the scaffold's `/health`, and add `tests/conftest.py` with pytest fixtures that use a real local Mongo database `coursedeck_test`, dropped per session. Copy reelhost's fixture approach (`app`, `client`, `db`, `logged_in_client`).
2. Add auth with the `add-capability` skill (`auth`): register, login, logout, CSRF, rate limiting. Add `REGISTRATION_OPEN` (default `true`) the same way reelhost does: when false, `/register` returns 404.
3. Add `tests/test_clean_room.py`, copied from reelhost's (same hashed denylist, scanning every tracked file including `plans/`).
4. `uv add nbconvert nbformat` (rendering). `uv add --dev pytest`.
5. Test first in `tests/test_catalog.py`: `load_catalog(path)` validates `content/catalog.json` (unique slugs, known courses, notebook files exist for published lessons) and raises `CatalogError` with a plain message on the first problem.
6. `modules/catalog.py`: `load_catalog(path)` and `import_catalog(db, catalog, content_root)`. The importer upserts `courses` and `lessons` by slug. For each published lesson it renders the notebook to HTML once with nbconvert's `basic` template (no outer page), stores `html`, `title`, `order`, `course_slug`, `notebook_path` and `reelhost_video_id`, and records a content hash so unchanged lessons are skipped on re-import.
7. `scripts/import_content.py --catalog content/catalog.json`: runs the importer and prints counts (created, updated, unchanged).
8. Test first in `tests/test_import.py` with the two fixture lessons: the import creates the documents, a second run reports them unchanged, and a changed notebook updates the HTML.
→ Verify: `uv run pytest` passes; `uv run python scripts/import_content.py --catalog tests/fixtures/catalog.json` imports 2 lessons, then reports 2 unchanged on a second run.

### Phase B: Catalog, lesson pages and reelhost video

1. Test first in `tests/test_reelhost.py`: `embed_url(video_id, opener=...)` posts to `{REELHOST_URL}/api/v1/videos/<id>/links` with `Authorization: Bearer {REELHOST_API_KEY}` and `{"expires_in": 7200}`, returns the `embed_url` from the JSON, and caches it in Mongo (`video_links`: video_id, url, expires_at) until 10 minutes before it expires. When reelhost is unreachable, returns an error, times out after 5 seconds, or the key or video is missing, it returns `None` and logs one line. It never raises.
2. `modules/reelhost.py` with `embed_url`, using `urllib.request` (stdlib) and an injectable opener. Add `REELHOST_URL` (default `https://reelhost.amirinns.site`) and `REELHOST_API_KEY` (no default) to `sources/config.py` and `.env.example`.
3. Pages, built to `design/coursedeck-v1/DECISIONS.md`:
   - `/` landing: what coursedeck is, the Term 1 course card, and links to the GitHub repo and to reelhost.
   - `/courses`: the catalog of terms. Term 1 is open; Terms 2 to 6 show their courses and lesson titles as syllabus with a "Coming later" label.
   - `/courses/<course_slug>`: a course page with its lessons in order (title, weeks, done tick for signed-in learners).
   - `/lessons/<slug>`: the reelhost video in an iframe at the top (or a plain notice when `embed_url` returns `None`), the rendered notebook HTML, previous and next links, "Download notebook" (`/lessons/<slug>/notebook.ipynb`, served from `content/` by slug only) and "Open in Colab" (`https://colab.research.google.com/github/AmirinNS/coursedeck/blob/main/<notebook_path>`).
4. Rendering details: Pygments CSS for code cells, KaTeX from jsDelivr (pinned version) with auto-render for `$...$` and `$$...$$`, and images inside notebooks kept inline.
5. Tests: page status codes and content for the landing, catalog, course and lesson pages, a lesson that is not published returns 404, the download route refuses any path other than a known slug, and the lesson page still renders when `embed_url` returns `None`.
→ Verify: `uv run pytest` passes; on the real stack, import the fixture catalog, open a lesson in headless Chrome, see the notebook with highlighted code and rendered math, and see the video notice (no real reelhost in tests). One manual check against the live reelhost happens after deploy (owner step).

### Phase C: Progress, resume and quizzes

1. Test first in `tests/test_progress.py`: `mark_done(db, user_id, lesson_slug)`, `unmark(...)`, `course_progress(db, user_id, course_slug)` returning done and total counts, and `record_visit` / `resume_lesson` (the last lesson visited in a course). Unique index on `(user_id, lesson_slug)`.
2. `modules/progress.py` and routes: `POST /lessons/<slug>/done` and `POST /lessons/<slug>/undone` (login required, CSRF). The lesson page records the visit for signed-in learners.
3. UI: a progress bar on course cards and the course page, a "Mark as done" button on the lesson page, and a "Continue: <lesson>" link on the landing page and course page for signed-in learners.
4. Test first in `tests/test_quiz.py`: `load_quiz(slug)` validates `content/quizzes/<slug>.json`; `grade(quiz, answers)` returns the score and per-question correctness; answers outside the choice range are wrong, not errors; quizzes never send the `answer` index to the browser before submission.
5. `modules/quiz.py` and routes: the quiz renders below the notebook on the lesson page. `POST /lessons/<slug>/quiz` grades it on the server and shows each answer with its explanation. Signed-in learners keep their best score in `quiz_results` (user_id, lesson_slug, best, attempts, updated_at). A lesson with no quiz file shows no quiz section.
→ Verify: `uv run pytest` passes; in headless Chrome, sign up, mark two lessons done and see the course progress update, leave and see "Continue" point at the last lesson, take a quiz, see the score and explanations, retake it and keep the best score.

### Phase D: Landing, docs, Docker and CI

1. `Dockerfile` and `docker-compose.yml` with `mongo` and `web` (waitress). The web container runs the content import on start when the catalog hash changed.
2. `.github/workflows/ci.yml`: uv sync, Mongo service, `uv run pytest`.
3. README: what it does, a link to the live site (added after deploy), how it uses reelhost's API (with the request and response shape), quick start with Docker Compose, the content format (`catalog.json`, notebooks, quizzes), security notes (server-side grading, the API key stays on the server, signed embed links), and a Screenshots heading filled in after deploy.
4. `docs/content.md`: how to add a lesson and a quiz.
→ Verify: fresh clone, `docker compose up --build`, import the fixture catalog, sign up, open a lesson, take a quiz; CI passes.

## UI / Design

- Prototype: approved 2026-12-01 (Lab bench). Build to `DESIGN.md` and `design/coursedeck-v1/DECISIONS.md`.
- Design question: what do the lesson page (video, notebook, quiz, navigation, progress) and the course page look like, and where do Download, Colab and "Mark as done" sit?
- Next step after plan review: the orchestrator runs `prototype-ui` with the owner (owner decision 2026-12-01: its own look, 3 to 4 directions), writes `DESIGN.md` and `design/coursedeck-v1/DECISIONS.md`. Phase B and C UI steps build to that file. Phase A has no UI beyond the auth pages from the capability bundle.

## Schema / Data Changes

- `users`: from the auth capability.
- `courses`: `slug` (unique), `title`, `term`, `order`, `published`.
- `lessons`: `slug` (unique), `course_slug`, `title`, `weeks`, `order`, `published`, `notebook_path`, `html`, `content_hash`, `reelhost_video_id`.
- `video_links`: `video_id` (unique), `url`, `expires_at`.
- `progress`: `user_id`, `lesson_slug`, `done_at`, `last_visit_at`; unique `(user_id, lesson_slug)`.
- `quiz_results`: `user_id`, `lesson_slug`, `best`, `attempts`, `updated_at`; unique `(user_id, lesson_slug)`.

## Acceptance Criteria

- [ ] All 15 Term 1 lessons and the project render from their notebooks, with highlighted code and rendered math.
- [ ] Each lesson with a `reelhost_video_id` plays its video through a signed embed URL minted by reelhost's API. If reelhost is down, the lesson page still works.
- [ ] Notebook download serves only known lessons, and Open in Colab points at the public repo path.
- [ ] Signed-in learners see per-course progress, can mark lessons done, and resume where they left off.
- [ ] Quizzes are graded on the server, answers are not sent to the browser early, and the best score is kept.
- [ ] Terms 2 to 6 appear as syllabus only.
- [ ] `uv run pytest` and CI pass; `docker compose up` runs the site; the clean-room test passes.

## Tests

- Unit: catalog validation, import, the reelhost client (fake opener), progress, quiz grading.
- Integration: page routes, download safety, progress and quiz flows with a real local Mongo test database.
- Manual: headless Chrome checks per phase; one live check against reelhost after deploy.

## Rollback

Each phase is a separate commit on a new repo; revert the phase commit. Content lives in `content/` and re-imports idempotently.

## Dependencies

- Add: `nbconvert`, `nbformat`; dev: `pytest`. Auth capability dependencies as that bundle adds them.
- Frontend: KaTeX from jsDelivr, pinned.
- External: reelhost (`REELHOST_URL`, `REELHOST_API_KEY` from a reelhost API key; each lesson video's allowed sites must include coursedeck's domain).

## Decisions Log

| Decision | Chosen | Alternatives Considered | Why |
|----------|--------|------------------------|-----|
| Repo name | coursedeck | kelas, lessonhost, coursedeck | User preference |
| Lesson videos | agy makes a 60 to 90 s captioned intro video per lesson from the notebook, in the portfolio video style, uploaded to reelhost | Notebook screen walkthroughs, text-first with optional video | User preference |
| v1 features | Catalog and lesson pages, accounts and progress, quizzes, notebook download | Any subset of these four | User preference (all four chosen) |
| Design | Its own look from a quick prototype with 3 to 4 directions | Reuse reelhost's design, reuse the portfolio's design | User preference |
| Lesson depth | agy expands the 15 Term 1 outline notebooks and the project into full lessons (explanations, 3 to 6 runnable examples on built-in or generated data, executed outputs, an exercise with a hidden solution), reviewed by the orchestrator; Claude writes the quizzes | Claude writes them, keep the outlines, fully write one course only | User preference (2026-12-01); the existing notebooks were short outlines |
| Who writes content | Orchestrator supplies notebooks, catalog text and quizzes; the worker builds the platform | Worker writes lesson text and quizzes | The worker's model is strong at code, weaker at teaching prose; content quality is the showcase |
| Notebook rendering | nbconvert `basic` template at import time, stored in Mongo | Render on every request, a JS notebook viewer | Fast pages, no client-side parsing, and re-import is idempotent by content hash |
| reelhost integration | Server-side call to `/api/v1/videos/<id>/links`, embed URL cached until 10 minutes before expiry | Calling reelhost from the browser, public videos only | The API key never reaches the browser; private lesson videos stay private |
| Quiz grading | On the server; answers never sent before submission | Client-side grading | Answers cannot be read from the page source |
| Math rendering | KaTeX auto-render (CDN, pinned) | MathJax | Smaller and faster for short formulas |
