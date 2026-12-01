# Adding course content

Course content is owner-managed data. The web application never writes notebooks, catalog entries or quizzes.

## Directory layout

```text
content/
  catalog.json
  notebooks/
    term1/
      lesson-slug.ipynb
  quizzes/
    lesson-slug.json
```

Notebook paths in `catalog.json` are relative to the directory that contains the catalog. For the layout above, a lesson uses `"notebook": "notebooks/term1/lesson-slug.ipynb"`.

## Add a lesson

1. Create the notebook under `content/notebooks/<term>/`.
2. Add a lesson object to the `lessons` list in `content/catalog.json`.
3. Add a matching quiz at `content/quizzes/<lesson-slug>.json`.
4. Import the catalog.
5. Open the lesson and check the notebook, video notice or embed, download, Colab link and quiz.

A published lesson looks like this:

```json
{
  "slug": "lesson-slug",
  "title": "Lesson title",
  "course": "term1",
  "code": "M1",
  "weeks": "1-2",
  "order": 1,
  "notebook": "notebooks/term1/lesson-slug.ipynb",
  "reelhost_video_id": "optional-reelhost-video-id",
  "published": true
}
```

Rules:

- `slug` must be unique across all lessons.
- `course` must match a course slug in the same catalog.
- `published` must be `true` or `false`.
- A published lesson must point to an existing notebook inside `content/`.
- An unpublished syllabus lesson may use `"notebook": null`.
- `order` controls the lesson sequence within its course.
- `weeks` is display text, such as `"1-2"`.
- `reelhost_video_id` is optional. Without it, the written lesson still works.

## Add a quiz

Create `content/quizzes/<lesson-slug>.json`. The top-level `lesson` value must match the lesson slug.

```json
{
  "lesson": "lesson-slug",
  "questions": [
    {
      "question": "What does this lesson cover?",
      "choices": [
        "First option",
        "Second option",
        "Third option"
      ],
      "answer": 1,
      "explanation": "The second option is correct because it matches the lesson."
    }
  ]
}
```

Rules:

- Include 3 to 5 questions.
- Each question needs 2 to 5 choices.
- `answer` is the zero-based index of the correct choice.
- Every question needs an explanation.
- The loader rejects a mismatched lesson slug or an answer outside the choice range.
- Visitors can submit quizzes. Only signed-in learners have best scores saved.

## Import locally

From the repository root:

```bash
uv run python scripts/import_content.py --catalog content/catalog.json
```

The command validates the catalog before writing to MongoDB, renders changed published notebooks and prints created, updated and unchanged counts.

To import only when the catalog hash changed:

```bash
uv run python scripts/import_content.py --catalog content/catalog.json --if-changed
```

## Import in Docker Compose

The web container runs the `--if-changed` import before waitress starts. To force an import after changing content:

```bash
docker compose exec web python scripts/import_content.py --catalog content/catalog.json
```

The content directory is mounted read-only, so the container cannot modify owner content.

## Security boundary

Notebooks are trusted owner content. They are rendered with nbconvert at import time and stored as HTML without escaping. Only the owner should run the importer or add files under `content/`. Do not accept notebooks from learners or render untrusted notebook HTML in the application.
