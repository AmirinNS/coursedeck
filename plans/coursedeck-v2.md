# Plan: coursedeck v2, engine split, final quizzes and certificates

## Goal

Make coursedeck reusable as a base for other course sites while keeping its own data science
catalog in `content/` as the built-in showcase, and present that material as a set of focused,
standalone online courses, Coursera or Udemy style, instead of a six-term degree. Each course
ends with a final quiz and a certificate.

## Scope

- In scope:
  - Content as data: one folder per course and per lesson (manifest, notebook, quiz,
    datasets, images), discovered automatically, with scaffold scripts and a validator, so
    adding a course or lesson never needs a code change.
  - Site name, tagline, logo and accent read from `content/site.json`, so pointing
    `CONTENT_ROOT` at another folder gives a different course site.
  - The data science catalog stays in `content/` as the showcase data, regrouped as
    standalone courses.
  - Catalog without terms: courses with a level, a length and an optional "recommended next".
  - A final quiz per course and a course completion certificate.
- Out of scope (deferred, can return later):
  - Terms, degree map, term or degree completion.
  - Prerequisite locking (replaced by a "Recommended next" link).
  - Assignments with rubrics (the notebooks keep their exercises with hidden solutions).
  - Exam cooldowns and timers; running learner code on the server; payments.

## Who does what

- pi (StepFun): development only, phase by phase through orchestrate-implementation-pi.
- agy and Codex: course content (lessons and intro videos by agy; quizzes and final quizzes by
  Codex).
- Claude: plan, prototype, review of every phase and of all content.
- Commits go through pi, as in v1. Server steps that need sudo are run by the owner.

## Approach

### Phase A: content as data (no new screens)

Ships on its own: the live site renders the same lessons from the new layout. Adding a course
or lesson afterwards needs only new files under `content/`, never a code change.

Content layout (documented in the README and checked by the validator):

```
content/
  site.json                      name, tagline, logo (path under content/), accent
  courses/
    <course-slug>/
      course.json                title, summary, level, hours, recommended_next, published
      final.json                 final-quiz pool (optional, used in Phase C)
      data/                      datasets the lessons read (CSV, SQLite, Parquet, ...)
      assets/                    images used in lesson markdown
      lessons/
        <NN>-<lesson-slug>/
          lesson.json            title, minutes, reelhost_video_id, published
          lesson.ipynb
          quiz.json              optional, existing quiz shape without the "lesson" key
```

Compatibility rules for this phase (review findings, 2026-12-06):
- Course slugs (`term1-math`, `term1-python`, `term1-sql`, `term1-project`), lesson slugs,
  lesson order and video ids stay exactly as they are. Terms stay too: `content/terms.json`
  holds the term list and each `course.json` keeps its `term`, because today's routes need a
  published term. Terms are removed in Phase B together with the route code that needs them.
- Only the 4 published courses and their 16 lessons are migrated. The 20 syllabus-only
  courses and their 74 notebook-less lessons are not carried over; the course backlog lives
  in `plans/coursedeck-content.md`.
- One content root: `CONTENT_ROOT` drives validation, import and file serving alike. A second
  course site also uses its own `DB_NAME`.

0. Seeded upgrade test first (`tests/test_upgrade_v1.py`): build a MongoDB fixture the way v1
   import leaves it (lessons with `html`, progress, quiz results), run the new import on the
   migrated layout, and assert every lesson keeps its `html`, slug, URL and video id, and that
   resume and best quiz scores are unchanged. Run it red before the importer changes.
1. `modules/content.py` (new): `discover(content_root)` walks `courses/*/course.json` and
   `courses/*/lessons/*/lesson.json`, returns the same course and lesson dictionaries
   `import_catalog` expects today. Course order comes from an optional `order` field, then
   slug; lesson order from the `NN-` folder prefix; the lesson slug is the folder name without
   the prefix. Raises `CatalogError` with the file path for a missing or invalid manifest, a
   duplicate slug, an unknown `recommended_next`, or a path that leaves the content folder.
   `tests/test_content.py` covers each error and the ordering.
2. `modules/catalog.py`: `import_catalog` takes the discovered structure.
   - Fix the metadata-only branch: when a lesson's notebook bytes are unchanged but its
     metadata or path changed, keep the stored `html` (today the replace drops it and the
     lesson renders blank).
   - Replace documents whole so keys removed from a manifest do not linger, keeping `html`
     and `content_hash` when the notebook is unchanged.
   - Lessons and courses that are no longer in the content tree are set
     `published: false`, never deleted (progress records stay valid).
   - The startup digest becomes a deterministic hash of the whole content tree (sorted paths
     plus file bytes), replacing the `catalog.json` hash; `scripts/import_content.py` gains
     `--force` to re-import regardless of the digest (used for rollback).
   - Remove the single-file `load_catalog` path.
3. `modules/quiz.py`: `load_quiz` reads `courses/<course>/lessons/<NN>-<slug>/quiz.json`
   through the lesson's stored folder path instead of `QUIZ_DIR`; the file no longer carries
   a `lesson` key, so both callers (lesson GET and quiz POST in `coursedeck.py`) pass the lesson
   slug, and `templates/_quiz.html` builds its form action from that slug. Drop `QUIZ_DIR` from
   `sources/config.py`; `docker-entrypoint.sh` and `scripts/import_content.py` read
   `CONTENT_ROOT`.
4. `modules/site.py` (new): `load_site(content_root)` reads optional `site.json`, validates
   it (hex accent, logo inside the content folder) and falls back to the coursedeck brand;
   `coursedeck.py` injects it through the context processor; the `SITE_NAME` env var still
   wins. `tests/test_site.py`.
5. `coursedeck.py`: routes `/courses/<slug>/assets/<path>` and `/courses/<slug>/data/<path>`.
   Each looks up a published course first, resolves the requested path with
   `Path.resolve()` and refuses anything outside that course's `assets/` or `data/` folder,
   including through symlinks. Assets are served inline only for an image allowlist (png, jpg,
   gif, webp, svg); data files are always served as attachments. Tests for `../`, an absolute
   path, a symlink escape and a non-image asset. Notebook rendering rewrites relative
   `assets/` image links to the asset route; notebook HTML stays owner-trusted (imported only
   by the owner's CLI), as in v1.
5a. Colab links: `site.json` gains optional `colab_repo` (`owner/repo/branch`); the link is built
   from it and the lesson's path under `content/`, and hidden when unset. The content move is
   pushed to GitHub before it is deployed, so the new Colab links resolve.
6. `templates/_navbar.html`, `templates/base.html`: site name, logo and accent (accent as a CSS
   variable override; DESIGN.md tokens stay the default).
7. `scripts/validate_content.py` (new): runs `discover` plus every lesson-quiz validator (final
   quizzes are added to it in Phase C)
   and checks each notebook parses with nbformat; prints one line per problem with its file
   path; exit code 1 on any problem. Added to `.github/workflows/ci.yml` and to
   `docker-entrypoint.sh` before the import.
8. `scripts/new_course.py <slug> "<Title>"` and `scripts/new_lesson.py <course-slug> "<Title>"`
   (new): create the folders and manifests from `scripts/stubs/` files (unpublished by
   default), picking the next `NN` prefix. Tests run both into a temp folder and validate the
   result.
9. Migration script `scripts/migrate_catalog_v1.py` (one-off, deleted after use in the same
   phase): converts today's `catalog.json`, `notebooks/` and `quizzes/` into the new layout
   with `git mv` so file history follows, keeping every lesson slug and video id. Run once,
   then remove `catalog.json`, `notebooks/`, `quizzes/` and the script.
10. `tests/fixtures/`: rebuilt in the new layout with a different `site.json`; a route test
    proves a second site needs only a folder (`CONTENT_ROOT=tests/fixtures`).
11. `README.md`: "Content layout" (every file and field) and "Add a course or lesson"
    (scaffold, write, validate, publish). Commit convention: content changes touch only
    `content/` and use `content(<course>): ...`; code commits never touch `content/`.
→ Verify: `uv run pytest`, `uv run ruff check .` and `uv run python scripts/validate_content.py`
pass; all 16 lessons, quizzes and videos render at the same URLs; a scaffolded course appears
on the site after `published: true` with no code change; existing learner progress is intact.

### Phase B0: mobile-first responsive reader

Built to `design/coursedeck-v2/DECISIONS.md` (mobile-first prototype). Bootstrap 5
breakpoints decide the layout automatically, with no separate mobile site:

| Width | Layout |
|---|---|
| below 768 px (`md`) | Phone view: single column, course outline in a slide-up sheet, bottom bar on lesson pages (previous, progress, next, quiz), header hides on scroll down and returns on scroll up, Colab and download in an overflow menu |
| 768 to 991 px | Tablet: single column with wider measure, outline in the sheet, no bottom bar |
| 992 px and up (`lg`) | Desktop: sticky outline column as in v1, actions under the title |

1. `static/css/theme.css`: mobile-first rules (base styles for phones, `min-width` media
   queries for `md` and `lg`); dark theme tokens under `[data-bs-theme="dark"]` next to the
   existing light tokens (Bootstrap 5.3 colour modes), both meeting WCAG AA.
2. Theme toggle in `templates/_navbar.html`: light, dark, or system. First visit follows
   `prefers-color-scheme`; the choice is saved in `localStorage` (read and write wrapped in
   try/catch) and applied by a small inline script in `base.html` before first paint, so the
   page does not flash.
3. `templates/lesson.html`: bottom bar (`d-md-none`, fixed, safe-area padding), outline sheet
   (Bootstrap offcanvas, bottom placement below `lg`), overflow menu for Colab and download.
4. `static/js/app.js`: hide-on-scroll header with a small threshold, disabled when
   `prefers-reduced-motion` is set; never hides while focus is inside it.
5. Notebook output: keep and check the existing overflow rules in `static/css/theme.css` so
   code cells, tables and KaTeX display maths scroll inside their own box; the page itself
   never scrolls sideways at 360 px. The existing outline toggle in `static/js/app.js` is
   replaced by the offcanvas sheet, and Mark as done stays reachable in the phone view without
   the bottom bar covering quiz controls or focused elements.
6. Touch targets at least 44 px in the phone view; course cards single column below `md`,
   grid from `md` up.
→ Verify: screenshots at 360, 390, 768, 1024 and 1440 px for home, catalog, course and a
long lesson in both themes; no horizontal page scroll at 360 px; theme choice survives a
reload; keyboard focus stays visible in both themes; `uv run pytest` passes.

### Phase B: standalone course catalog

0. Remove terms in one change: `content/terms.json`, the `term` field in `course.json`, term
   checks in `modules/pages.py` and the routes, and term text in lesson breadcrumbs
   (`templates/lesson.html`). Course documents store `summary`, `level`, `hours` and
   `recommended_next`; a "Recommended next" link shows only when its target is published.
1. `modules/pages.py`: a course list in catalog order with lesson count, level, hours and the
   learner's progress; a course page "Recommended next" link.
2. `templates/courses.html`, `templates/course.html`, `templates/index.html`: course cards and
   course page per `design/coursedeck-v2/DECISIONS.md` (no term grouping).
3. Content (Claude, not pi): set summary, level, hours and `recommended_next` for Math for
   Data Science, Python for Data, SQL for Data and the EDA project.
→ Verify: tests pass; the catalog shows the four courses with level and hours; lesson URLs are
unchanged.

### Phase C: final quiz per course

Answer keys never live in the public repo (owner decision 2026-12-06).

1. Public file `courses/<slug>/final.json`: `title`, `pass_percent`, `questions_per_attempt`,
   and a pool of questions, each with a stable `id`, `question` and `choices`, but no answer
   and no explanation. Private keys file `<FINAL_KEYS_DIR>/<course-slug>.json` maps each
   question `id` to `answer` and `explanation`. `FINAL_KEYS_DIR` defaults to a gitignored
   `private/finals/` folder in development. `modules/final.py` validates both files on their
   own rules (not the lesson quiz's 3 to 5 limit): `questions_per_attempt` a positive integer
   no larger than the pool, `pass_percent` 1 to 100, every pool id present in the keys file
   and no extra ids. Tests.
2. Import: `scripts/import_content.py` loads the keys into a `final_keys` collection, which no
   route ever renders; grading reads it from MongoDB. A course with a `final.json` but no keys
   file fails validation, so the final stays hidden instead of half working.
3. `modules/final.py` `start_attempt(db, user_id, course_slug)`: only for a signed-in user and
   a published course; draws question ids with `random.SystemRandom`, shuffles choice order,
   and stores on the attempt the drawn questions as shown, the choice mapping, the answer key
   for those questions and the pass threshold, so later pool edits cannot change its grading.
4. `submit_attempt`: loads the attempt by id and user id together, finalises it with one
   atomic `find_one_and_update` on `submitted_at: None` (a second submit gets nothing), passes
   when `score * 100 >= pass_percent * total`, keeps the best result per user and course, and
   shows the score, pass or fail and which questions were wrong, without revealing correct
   choices. Unlimited retries with a new draw. Tests for draw storage, another user's attempt
   id, double submit, rounding at the threshold and best-score keeping.
5. Routes: `GET /courses/<slug>/final`, `POST .../final/start`,
   `GET/POST .../final/<attempt_id>`; sign-in required to start; CSRF on every POST and a rate
   limit on start, both exercised by tests with a client fixture that keeps CSRF and limits on
   (today's default fixture turns them off).
6. `scripts/validate_content.py` validates finals and, when `FINAL_KEYS_DIR` is set, their keys.
7. Templates per `design/coursedeck-v2/DECISIONS.md`.
8. server-ansible `roles/coursedeck`: copy the keys from the owner's Mac
   (`coursedeck_final_keys_src`, a local folder outside any repo) to
   `/srv/coursedeck-private/finals`, owned by root, group `coursedeck`, mode `0640`; set
   `FINAL_KEYS_DIR` with `lineinfile`. Recorded in the README.
→ Verify: tests pass; on the fixture course a final can be failed, retried with a new draw, and
passed; no page or API response contains an answer key (test greps rendered HTML).

### Phase D: course certificate

1. `modules/completion.py` (new): `course_complete(db, user_id, course_slug)` is true when the
   course has at least one published lesson, every published lesson is done, and the final
   quiz is passed when the course has one. Unmarking a lesson after a certificate is issued
   does not revoke it. Tests for each rule.
2. `users`: optional `display_name` (1 to 80 characters) on a new `/account` page; the
   certificate flow asks for it when missing.
3. `modules/certificate.py`: `issue(db, user_id, course_slug)` creates one certificate per
   user and course with id `secrets.token_urlsafe(16)`, the name at issue time, the date, the
   lesson count and the final quiz score. Idempotent through the unique index (an insert race
   returns the existing certificate). Called after mark-done and after a final pass without
   changing the mark-done JSON response. A `POST /courses/<slug>/certificate` claim action
   (signed in, CSRF) issues it for learners who completed earlier or set their name later.
   The name is rendered with Jinja autoescaping. Tests.
4. Routes: `GET /certificates/<id>` (public, `noindex`, print stylesheet for Save as PDF) and
   `GET /account/certificates`. Unknown id gives the themed 404.
5. Templates per `design/coursedeck-v2/DECISIONS.md`.
→ Verify: tests pass; completing the fixture course issues one certificate with a working public
URL.

### Phase E: deploy

Each phase that changes content or import code deploys the same way:

1. Push to GitHub first (Colab links point at `main`).
2. server-ansible `roles/coursedeck`: add `ExecStartPre` running
   `scripts/validate_content.py` before the import, so a broken content tree stops the restart
   and the running process keeps serving; drop `QUIZ_DIR` from the env file and defaults.
   Owner runs `ansible-playbook site.yml -K --tags coursedeck` once.
3. On the server: tag the current commit, `git pull --ff-only`, `uv sync`, restart
   (passwordless). The unit validates and imports before the new process starts.
4. Smoke test as the owner: a lesson page with its `html` and video, a quiz submit, resume on
   the home page, and (from Phase C) a final start. `/health` alone is not enough.
5. Rollback: `git checkout <tag>`, `scripts/import_content.py --force`, restart. Rehearse it
   once locally against the seeded upgrade fixture before the Phase A deploy.
6. Retake README screenshots after Phases B0 to D: phone and desktop lesson, catalog, a final
   quiz, a certificate.
→ Verify: existing learner progress is intact after each deploy, and a certificate can be issued
live after Phase D.

Local closeout (2026-12-11). Ruff, six Node tests, public content validation, and 57 Python
tests that do not require MongoDB passed. A Flask route check verified the duplicate final
submission's HTTP 409 copy. An isolated certificate check reproduced and verified the fix for
a higher failing score that hid a passing attempt. The full pytest suite then passed against
local MongoDB (206 passed), and the certificate regression failed on the pre-fix modules.

Local learner walkthrough (2026-12-13), development server on the fixture catalog with a
throwaway database. A new account resumed to the last visited lesson, opened both lessons
(the video fell back to the written lesson with no reelhost key), failed the final at 1 of 3,
got the 409 copy on a repeat submission, retried with a new draw and passed at 3 of 3, and
earned exactly one certificate whose public link opened while logged out. Claiming without a
display name sent the learner to the account page and back to press Claim again; saving the name
from that prompt now issues the certificate in the same step.
The live walkthrough on production is still pending.

## Content

Course material is a separate effort with its own plan: `plans/coursedeck-content.md`
(agy and Codex write, Claude reviews, pi only commits). This plan only provides the structure,
scripts and validator the content plan relies on.

## UI / Design

- Prototype: required. Mobile-first redesign, designed at 390 px first then widened to
  768 and 1440 px, in light and dark: home (continue reading), catalog, course page, lesson
  reader (bottom bar, outline sheet, hide-on-scroll header, contained code, tables and maths),
  final quiz, certificate.
- Design questions:
  0. Lesson reader on a phone: bottom bar contents, outline sheet, where the theme toggle
     and overflow menu sit, how code cells look in dark mode.
  1. Catalog: how course cards show level, hours, progress and completed state; whether
     unwritten courses appear as "Coming soon".
  2. Final quiz: all questions on one page (as lesson quizzes) or one per screen.
  3. Certificate: printable A4 landscape layout in the Lab bench style.
- Design spec: follows `DESIGN.md`; Phases B to D build to `design/coursedeck-v2/DECISIONS.md`
  once approved. Phase A has no new screens.

## Affected Files

- Modify: `coursedeck.py`, `sources/config.py`, `modules/catalog.py`, `modules/pages.py`,
  `modules/users.py`, `templates/base.html`, `templates/_navbar.html`,
  `templates/index.html`, `templates/courses.html`, `templates/course.html`,
  `modules/quiz.py`, `static/css/theme.css`, `docker-entrypoint.sh`, `docker-compose.yml`,
  `.github/workflows/ci.yml`, `README.md`, `DESIGN.md`, `tests/conftest.py`, `tests/fixtures/`.
- New: `modules/site.py`, `modules/final.py`, `modules/completion.py`,
  `modules/certificate.py`, templates for the final quiz, account and certificate,
  `modules/content.py`, `scripts/validate_content.py`, `scripts/new_course.py`,
  `scripts/new_lesson.py`, `scripts/stubs/` files, `content/site.json`, the
  `content/courses/` tree (migrated), a test file per new module.
- Remove: `content/catalog.json`, `content/notebooks/`, `content/quizzes/` (moved into
  `content/courses/` with `git mv`).

## Schema / Data Changes

- New collections: `final_attempts`, `final_keys` (never rendered), `certificates`.
- `users`: optional `display_name`.
- Indexes: unique `(user_id, course_slug)` and unique `id` on `certificates`;
  `(user_id, final_slug, started_at)` on `final_attempts`.
- Migration: none to learner data. Lesson and course slugs and the `progress` and
  `quiz_results` collections are unchanged. Lesson and course documents are replaced whole on
  import (keeping `html` when the notebook is unchanged); documents missing from the content
  tree are unpublished, not deleted. Course documents lose `term` in Phase B.

## Acceptance Criteria

- [ ] Pointing `CONTENT_ROOT` at another folder changes the site name, logo and catalog with no
      code change; the showcase content renders as before with existing progress intact.
- [ ] The catalog lists standalone courses with level, hours and "Recommended next"; no terms.
- [ ] Final quizzes draw from a pool, grade only the stored draw, allow retries, and no answer
      key exists in the public repo or in any rendered page.
- [ ] A seeded v1 database upgrades with every lesson body, URL, video id, resume point and
      quiz score intact, and the rollback path is rehearsed.
- [ ] Completing a course (lessons done, final passed) issues one certificate with a public,
      unguessable URL.
- [ ] `uv run pytest` and `uv run ruff check .` pass; CI is green; server-ansible lint passes.

## Tests

- Type: unit and Flask test-client integration, MongoDB from `TEST_MONGO_URI` as today.
- Existing suite stays green.
- New: `tests/test_upgrade_v1.py`, `tests/test_content.py`, `tests/test_site.py`,
  `tests/test_final.py`, `tests/test_completion.py`,
  `tests/test_certificate.py`, catalog tests for the new fields, route tests for each new page,
  a `/content-static/` path traversal test.

## Rollback

- Any phase: check out the tag taken before the deploy, run `scripts/import_content.py
  --force`, restart (Phase E step 5). Rehearsed against the seeded upgrade fixture before the
  Phase A deploy.
- New collections from Phases C and D stay unused after a rollback. No learner data is
  deleted by any phase; content documents are unpublished, never removed.
- `private/` is in `.gitignore` so development answer keys cannot be committed.

## Dependencies

- None new.

## Decisions Log

| Decision | Chosen | Alternatives Considered | Why |
|---|---|---|---|
| How coursedeck relates to courses | Reusable engine with the showcase catalog kept in `content/` | Separate content repo per course (chosen first, then dropped); one platform with many courses; copy per course | User decision 2026-12-06: real content in the repo makes a stronger portfolio; `CONTENT_ROOT` still makes it reusable |
| Audience | Both own study and public showcase | Own study; portfolio showcase; sell or teach others | User preference |
| Programme shape | Focused standalone online courses | Six-term degree with degree map | User decision 2026-12-06: eases the learning phase |
| Features kept | Final quiz per course, course certificate | Assignments with rubric, exams with cooldown and timer, prerequisites and pathway, term and degree certificates | Follows the smaller course shape; the dropped features are deferred, not rejected |
| Course order | "Recommended next" link | Prerequisite locking | Standalone courses; learners pick freely |
| Who writes content | agy (lessons, videos) and Codex (quizzes, finals), reviewed by Claude | agy only; pi | User instruction 2026-12-06: pi is for development only |
| Final quiz retries | Unlimited, new draw each time | Cooldown; attempt cap | Self-study course; a pool draw keeps retries meaningful |
| Certificate format | HTML page with print stylesheet, unguessable public URL | Generated PDF | No new dependency; Save as PDF covers it |
| Branding source | `site.json` in the content repo, `SITE_NAME` env overrides | Env vars only | Each course catalog carries its own identity |
| Content structure | One folder per course and per lesson, JSON manifests, auto-discovered, scaffold scripts and a validator in CI | Single `catalog.json` (v1); YAML manifests | User request 2026-12-06: add courses like data without code changes; JSON needs no new dependency and matches the quiz files |
| Commit separation | Content commits touch only `content/` with type `content(<course>)` | Separate content repo | Keeps one repo for the portfolio while keeping history readable |
| Mobile approach | Mobile-first responsive site on Bootstrap breakpoints: phone view below 768 px, desktop layout from 992 px | Separate mobile site; desktop-first as in v1 | User request 2026-12-06: most reading happens on the phone (Reddit, manga reader habits); one codebase adapts by width |
| Theme | Light and dark with a toggle; first visit follows the system setting; choice kept in localStorage | System setting only; light only | User request 2026-12-06 |
| Final quiz answer keys | Public questions in `final.json`; answers and explanations in a private keys file loaded into MongoDB | Public with honor system; private finals repo | Owner decision 2026-12-06: answers stored separately as a database or file |
| Plan review | Codex review applied: term compatibility kept through Phase A, importer html fix, seeded upgrade test, tree digest, hardened asset routes, owner-bound atomic final attempts, validated deploy with rehearsed rollback | Ship the plan as first written | Codex found that Phase A as written would blank lesson bodies and 404 course pages |
| Deferred from review suggestions | Kept the scaffold scripts and hide-on-scroll header; dropped the code wrap toggle | Defer all three (Codex suggestion) | The owner asked for easy course scaffolding and a reader-style phone view; the existing overflow CSS covers code |
| Where the original curriculum lives | `DataScience_Curriculum` stays private planning notes; finished lessons are written straight into `content/` | Sync the two folders | One source of truth per lesson |
