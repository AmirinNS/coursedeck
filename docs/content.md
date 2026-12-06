# Adding course content

Course content is owner-managed data. The application never writes notebooks, manifests or
quizzes. See the [README content layout](../README.md#content-layout) for every manifest
field and the [authoring steps](../README.md#add-a-course-or-lesson).

## Directory layout

```text
content/
  site.json
  courses/
    <course-slug>/
      course.json
      data/
      assets/
      lessons/
        <NN>-<lesson-slug>/
          lesson.json
          lesson.ipynb
          quiz.json
```

The folder names define course and lesson slugs. The `NN-` prefix defines lesson order.
A published lesson needs a valid notebook. Unpublished lessons may omit it while drafting.
Unpublished courses and lessons are not served, even if an old database record says otherwise.

## Add a course and lesson

```bash
uv run python scripts/new_course.py statistics "Statistics for Data"
uv run python scripts/new_lesson.py statistics "Sampling and uncertainty"
```

Both commands create unpublished content. The course scaffold leaves optional summary,
level, hours and recommended-next fields out for the author to fill in.

1. Write the lesson notebook and optional quiz.
2. Fill in the manifests, including the reelhost video id when one exists.
3. Put datasets in `data/` and images in `assets/`.
4. Set `published: true` on the course and lesson.
5. Validate and import.

```bash
uv run python scripts/validate_content.py
uv run python scripts/import_content.py
```

Validation does not need MongoDB. To use another content folder, pass
`--content-root <path>` to either command or set `CONTENT_ROOT`.

## Quizzes

`quiz.json` has no top-level `lesson` key. It contains 3 to 5 questions:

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

Each question needs 2 to 5 choices, a zero-based `answer` index and an `explanation`.
Visitors can submit quizzes. Only signed-in learners have best scores saved.

## Trust boundary

Notebooks are trusted owner content. They are rendered with nbconvert at import time and
stored as HTML without escaping. Only the owner should run the importer or add files under
`content/`. Do not accept notebooks from learners or render untrusted notebook HTML.
