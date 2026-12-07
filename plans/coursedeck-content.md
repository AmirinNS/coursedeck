# Plan: coursedeck content, focused data courses

## Goal

Fill coursedeck's built-in catalog with focused, standalone data courses, each one complete
on its own (lessons, quizzes, a final quiz, intro videos), so the owner can study them on a
phone and the public site shows a real, polished course library. This plan covers content
only; the engine work is `plans/coursedeck-v2.md`.

## Scope

- In scope:
  - Finish the four existing courses (final quizzes, level, hours, summaries, course slugs).
  - Add new courses one at a time, picked by the owner from the backlog below.
  - Intro videos for every published lesson, seeded on reelhost.
- Out of scope:
  - Engine code, templates and scripts (pi, `plans/coursedeck-v2.md`).
  - Assignments with rubrics, terms and degree structure (deferred in the engine plan).

## Who does what

| Item | Writer | Reviewer |
|---|---|---|
| Lesson notebooks (markdown, code, saved outputs, exercises with hidden solutions) | agy | Claude |
| Intro videos (`showcase-videos/tools/intros/` generator) | agy | Claude |
| Lesson quizzes (3 to 5 questions with explanations) | Codex | Claude |
| Final quizzes (pool of about 25, 12 drawn, pass mark 70%) | Codex | Claude |
| Course manifests (title, summary, level, hours, recommended next) | Claude | owner |
| Commits (`content(<course>): ...`, only files under `content/`) | pi | Claude |

pi does not write content. It only commits reviewed content and, during engine Phase A, runs
the migration that moves the existing files.

## Dependencies on the engine plan

Each item moves through three stages, tied to engine phases:

| Stage | Needs | Example |
|---|---|---|
| Draft | nothing (scratch folder) | Codex drafts the four finals now |
| Integrate | engine Phase A (layout, scaffold scripts, validator) | files placed under `content/courses/`, validated, unpublished |
| Release | the engine phase that shows it | course manifests' level and hours show after Phase B; finals after Phase C; certificates after Phase D |

A course is published only when both its `course.json` and every listed `lesson.json` say
`published: true`.

## Approach

### Step 1: finish the existing four courses

1. Codex drafts the finals for Math for Data Science, Python for Data and SQL and Data
   Management: a public question file (questions and choices, stable ids) and a private keys
   file (answers and explanations), as engine Phase C defines. Pool of about 25, 12 drawn, and
   every lesson objective covered by at least two pool questions so any draw touches most of
   the course.
   → Verify: Claude derives every answer independently (runs the code, redoes the maths), not
   only by matching the notebook; questions state their assumptions (for example sensitivity
   and specificity, or which SQL dialect); no question repeats a lesson quiz verbatim.
1a. The EDA project gets a shorter final (pool of about 15, 8 drawn) about project judgment
   (choosing plots, spotting data problems, stating findings), grounded in a fully worked
   example added to the project notebook first.
1b. Existing lesson quizzes: Claude re-checks all 15 the same way. Two errors were found and
   fixed on 2026-12-06 (the SQLite alias question claimed an unqualified rule; the Bayes
   question did not state sensitivity and specificity).
2. Claude writes the four `course.json` manifests: standalone titles, one-line summaries,
   prerequisites in plain words with a short refresher link, level, estimated hours (lesson
   minutes plus exercises), and `recommended_next`. Suggested path: Python for Data, then SQL
   and Math (either order), then the EDA project, then Statistics and inference. Owner approves.
3. Course slugs stay as they are (`term1-math` and so on); only titles change. Renaming would
   need redirects and cleanup of course-level records once finals and certificates exist, for
   no learner benefit.
4. pi commits as `content(<course>): ...` per course after Claude's review.

### Step 2: new courses, one at a time

For each course the owner picks:

1. Claude writes the course outline from the matching DataScience_Curriculum folder (4 to 6
   lessons, learning goals, prerequisites, datasets, what the final quiz covers) and a course
   record: runtime (pinned Python and package versions, any service such as MongoDB, run in a
   disposable container), data and asset rights (licence and evidence of permission to copy,
   host and show outputs), where datasets are hosted and their checksums, and how Colab gets
   them (a download cell, since Colab opens the notebook alone). Owner approves.
2. `scripts/new_course.py` and `scripts/new_lesson.py` create the folders (unpublished).
3. agy writes the lesson notebooks: every code cell executed with outputs saved, generated
   data or datasets whose licence allows redistribution, images with alt text, exercises with
   solutions inside `<details>`.
   → Verify: each notebook runs top to bottom in the pinned environment and opens and runs from
   a clean Colab session; Claude reads every lesson for correctness and checks maths and code
   outputs independently.
4. Codex writes one quiz per lesson and the final quiz (public questions plus private keys).
   → Verify: Claude derives every answer independently; every final objective is covered;
   `validate_content.py` passes.
5. agy renders the intro videos; the owner's server seeds them on reelhost; Claude sets each
   `reelhost_video_id` and the coursedeck embed domain.
   → Verify: each video plays inside the lesson on a phone and on desktop.
6. Publish: set `published: true`, pi commits `content(<course>): add <course>`, push, pull on
   the server and restart.

### Backlog (owner picks the order)

From the DataScience_Curriculum outlines, as focused standalone courses:

| Course | Source in DataScience_Curriculum | Lessons |
|---|---|---|
| Statistics and inference | Term2_Data_Analytics | 5 |
| Data wrangling | Term2_Data_Analytics | 5 |
| Visualization and storytelling | Term2_Data_Analytics | 5 |
| Feature engineering | Term3_Data_Mining | 5 |
| Clustering and pattern mining | Term3_Data_Mining | 5 |
| Supervised learning | Term4_Machine_Learning | 5 |
| Model evaluation and tuning | Term4_Machine_Learning | 5 |
| Model deployment | Term5_Deployment_and_Capstone | 3 to 5 |
| Building with LLMs | Term6_Artificial_Intelligence | 5 |
| SQL sprint (short, alternate path) | SQL_Sprint | to size |
| Analyst track (short, alternate path) | Analyst_Track | to size |

Notes from review: Data wrangling and Visualization must go beyond the Python lessons (messier
real data, a reporting deliverable); Supervised learning includes leakage and baseline
evaluation before Model evaluation and tuning; Building with LLMs is scoped to one workflow
with evaluation.

Sizing: Statistics and inference is a timed pilot. Authoring, review and publishing time are
recorded separately in the course record, and that measurement replaces any per-course
estimate for the rest of the backlog.

**First new course (owner's pick, 2026-12-06): Statistics and inference.** It follows Math for
Data Science (`recommended_next` of that course points to it) and is outlined from
`Term2_Data_Analytics`.

## Quality bar

- Facts, code and outputs in every lesson are checked by Claude before commit; nothing ships on
  a worker's claim alone.
- Datasets, images and video material are generated or carry a licence that allows
  redistribution; the licence, source and evidence of permission go in the course record.
- No employer product names or code (clean-room test runs in CI).
- Notebooks read well at 360 px: short code lines where possible, wide tables kept small.

## Acceptance Criteria

- [ ] The four existing courses have finals (public questions, private keys) and manifests,
      validated, with every answer independently derived.
- [ ] Each new course ships with all lessons, quizzes, a final quiz and intro videos, validated
      and reviewed.
- [ ] Every content commit touches only `content/` and uses `content(<course>): ...`.

## Decisions Log

| Decision | Chosen | Alternatives Considered | Why |
|---|---|---|---|
| Separate content plan | `plans/coursedeck-content.md`, engine plan points to it | Content workflow inside the engine plan | User request 2026-12-06 |
| Writers | agy (lessons, videos), Codex (quizzes, finals), Claude reviews, pi commits only | pi writing content | User instruction 2026-12-06: pi for development only |
| Course order | Owner picks from the backlog, one at a time | Write all terms in order | Focused courses ease the learning phase (user decision 2026-12-06) |
| Course slugs | Keep `term1-*` slugs, change titles only | Rename to standalone names (first draft) | Codex review: renames need redirects and course-record cleanup for no learner benefit |
| Answer checking | Independent derivation by Claude (run code, redo maths) | Match against the notebook | Codex review found two existing quiz errors that matched their notebooks |
| Sizing | Timed Statistics pilot replaces the one-day estimate | Fixed estimate | Codex review: the estimate was untested |
| First new course | Statistics and inference | Data wrangling; Visualization and storytelling; others in the backlog | User preference 2026-12-06 |
| Recommended path | Linear: Python, SQL, Math, EDA project, Statistics; Math recommends the EDA project | Math recommends Statistics directly (earlier sentence in this plan) | 2026-12-07, owner delegated approval to Codex and agy reviews: a linear chain leaves no course unrecommended; the EDA project links to Statistics once that course exists |
| Catalog hours | Include lesson quizzes and the final; the EDA project is Intermediate at 27.5 hours from its own 24 to 30 hour budget | Reading and exercise time only; 2 hours for the project | 2026-12-07, Codex and agy reviews |
