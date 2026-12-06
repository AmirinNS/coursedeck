# Design system: coursedeck

Approved 2026-12-01. The approved prototype is `design/coursedeck-v1/prototype/index.html`, and the screen spec is `design/coursedeck-v1/DECISIONS.md`. This file is binding for every page.

The owner approved the mobile-first Lab bench prototype on 2026-12-06. The [v2 screen specification](design/coursedeck-v2/DECISIONS.md) defines the reader, catalog, final quiz and certificate changes for Phases B0 through D.

## Product and audience

- Domain: online course platform for a data science curriculum.
- Users: self-taught learners who already write Python, studying 12 to 15 hours a week, mostly on a laptop; recruiters skimming a lesson or two.
- Core jobs: read a lesson and run its code, watch the short intro video, check understanding with a quiz, see progress and resume.
- Audience needs: a comfortable reading measure for 40 minute lessons, code that is easy to tell apart from prose and outputs, rendered maths, keyboard access, and a clear "where am I in the course".

## Vibe

"Lab bench": a data-tool look. Navy navigation bar, IBM Plex Sans and Mono, dark code cells with light output areas, and a teal-green accent. Chosen by the owner from four directions (lecture notes, lab bench, graph paper, native Bootstrap). Built as a customised Bootstrap 5.3.

## Tokens

All colours are CSS variables on `:root` in `static/css/theme.css`.

- Fonts: IBM Plex Sans (400, 500, 600, 700) for text, IBM Plex Mono (400, 500) for code, lesson codes and labels. Google Fonts.
- Type scale: 28 / 21 / 19 / 18 / 15 / 14 / 13 / 12. Headings 600 weight.
- Reading measure: prose paragraphs max 70ch.

| Token | Value | Use |
|---|---|---|
| `--cd-canvas` | #f6f8fa | Page background |
| `--cd-surface` | #ffffff | Cards, outline, quiz, outputs |
| `--cd-nav` | #0f172a | Navbar |
| `--cd-nav-text` | #cbd5e1 | Navbar links |
| `--cd-text` | #0f172a | Headings and body |
| `--cd-text2` | #334155 | Lesson prose |
| `--cd-muted` | #5b6678 | Meta lines, labels |
| `--cd-line` | #e2e8f0 | Decorative dividers only |
| `--cd-control` | #7b8698 | Borders of buttons, inputs, quiz choices (3:1 or more) |
| `--cd-accent` | #0f7b5f | Primary buttons, progress, focus outline, current lesson |
| `--cd-accent-strong` | #0b5f49 | Accent hover, links on light surfaces |
| `--cd-accent-soft` | #e6f4ee | Current lesson row, continue card, done state |
| `--cd-mint` | #5eead4 | Brand "deck" and active nav underline on the navbar only |
| `--cd-code-bg` / `--cd-code-fg` | #0f172a / #e2e8f0 | Code cells |
| `--cd-code-kw` / `-str` / `-num` / `-cm` | #7dd3fc / #fcd34d / #fda4af / #94a3b8 | Syntax colours |
| `--cd-ok` | #0f7b5f | Done ticks, right answers |
| `--cd-bad` / `--cd-bad-soft` | #b42318 / #fde4e1 | Wrong answers, errors |
| `--cd-warn` / `--cd-warn-soft` | #8a5300 / #fdefd9 | "Common mistake" callouts |

- Spacing: 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 48.
- Radius: sm 4, md 6, lg 10. Pills 999.
- Controls at least 40 px tall; inline targets at least 24 px.
- Focus: 3 px `--cd-accent` outline with 2 px offset on every focusable element.

## Components

- Navbar: navy, brand `course` + mint `deck`, Courses and My progress links, avatar or Sign in on the right. Below 576 px the links wrap to a second row.
- Buttons: `.btn-cd` primary, `.btn-line` secondary with the control border, `.btn-done` (soft accent) for the done state of Mark as done.
- Course outline: sticky left column (272 px) with the course title, progress bar, and lessons (tick, mono code, title); the current lesson has `aria-current="page"`. Below 992 px it collapses behind a full-width toggle button.
- Lesson header: eyebrow breadcrumb (term, course, weeks), title, meta line (code, time, quiz size), then the action row: Mark as done (signed-in only), Download notebook, Open in Colab, or "Sign in to track progress" for visitors.
- Video: 16:9, rounded, from reelhost. When unavailable, a dashed notice box says the written lesson is complete.
- Notebook: rendered markdown with KaTeX maths; code cells dark with an "In [n]" label and a Copy button; outputs on white below; charts on white; solutions inside `<details>` "Show solution".
- Callout: left warn border for "Common mistake".
- Quiz: a card with fieldsets and radio choices; after submit, right choices turn soft green, wrong ones soft red, each question shows its explanation, and a status line gives the score. "Try again" resets it.
- Continue card: soft accent box with the next lesson and a primary Continue button.
- Term cards: the open term has an accent border and a "View course" button; later terms show a "Coming later" badge and their courses.

## Do / Don't

- Do keep code cells dark and outputs light.
- Do show maths with KaTeX, never as images.
- Do keep every lesson readable for visitors; sign-in only adds tracking.
- Don't use the mint colour outside the navbar.
- Don't use `--cd-line` for control borders.
- Don't use Bootstrap's default blue.

## Decision log

- 2026-12-06 coursedeck v2. Continue reading takes priority on phones. The owner approved the fixed lesson bar with an outline sheet below 768 px, published course cards, all final quiz questions on one page and the A4 landscape certificate. The global theme control supports System, Light and Dark.
- 2026-12-01 coursedeck v1: Lab bench direction, because it reads as a data tool and is distinct from reelhost and tradebook (alternatives: lecture notes, graph paper, native Bootstrap).
- 2026-12-01 coursedeck v1: sticky course outline, video first, actions under the title, solutions hidden, quiz with explanations, continue card, later terms as syllabus (see `design/coursedeck-v1/DECISIONS.md`).

## Likes / Dislikes

- Likes: chapter-style lesson lists and Previous and Next controls that stay within reach while reading on a phone.
- Likes: a distinct look per product, customised Bootstrap.
