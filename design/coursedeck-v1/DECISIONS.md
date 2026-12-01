# coursedeck v1 design decisions

Status: approved by the owner on 2026-12-01.

- Prototype: `design/coursedeck-v1/prototype/index.html` (the dark bar at the bottom switches screens and states; it and the Decisions panel are prototype-only and are not built).
- Direction exploration: `design/coursedeck-v1/directions/index.html`.
- Tokens and components: `DESIGN.md`.

Phases B and C build their pages to this file and the prototype.

## Screens

| Screen | Route | Layout |
|---|---|---|
| Landing | `/` | Short intro, the Term 1 card, a Continue card for signed-in learners, links to GitHub and reelhost |
| Catalog | `/courses` | Heading and intro, Continue card (signed in), grid of six term cards: Term 1 open with progress, Terms 2 to 6 "Coming later" with their courses |
| Course | `/courses/<slug>` | Header with eyebrow, title, one-line summary, course progress; Continue card; lesson rows (tick, mono code, title, weeks and quiz score, minutes) |
| Lesson | `/lessons/<slug>` | Sticky outline left, main column right: breadcrumb, title, meta, actions, video, notebook, quiz, previous and next |

## Design decisions

| # | Decision | Why | Alternative | Trade-off |
|---|---|---|---|---|
| 1 | Lab bench look | Owner's pick; data-tool feel, distinct from sibling repos | Lecture notes, graph paper, native | None material |
| 2 | Sticky course outline, a toggle on phones | Learners always see where they are | Top tabs | Narrower main column on laptops |
| 3 | Mark as done, Download, Colab under the title | The three lesson actions before scrolling | Footer actions | Pushes the video down slightly |
| 4 | Video first, notebook below; plain notice when reelhost is down | Intro frames the lesson; lesson survives outages | Video in a side panel | Long page |
| 5 | Dark code cells, light outputs | Code and output stay distinct | Light code cells | Strong contrast in a light page |
| 6 | 70ch reading measure | Comfortable long reading | Full width | White space on wide screens |
| 7 | Solutions in `<details>` | Try first, then check | Always visible | One extra click |
| 8 | Quiz graded on submit with explanations, best score kept | Teaches; matches server grading | Instant per-question feedback | Feedback comes all at once |
| 9 | Continue card on landing, catalog and course | Resume is the most common return action | Only in the navbar | Repeats on several pages |
| 10 | Later terms as "Coming later" syllabus | Shows the programme honestly | Hide them | More cards to scan |
| 11 | Visitors read everything; sign-in adds tracking | Recruiters can try it without an account | Gate lessons behind sign-in | No progress for visitors |

## States to build

- Signed-in vs visitor: visitors see "Sign in to track progress" in place of Mark as done, no progress bars or Continue cards, and the quiz result says "Sign in to keep your best score".
- Video: playing (embed from reelhost) or unavailable notice (reelhost down, no video id, or no API key).
- Mark as done: toggles to "✓ Done" (soft accent) and ticks the outline row; `aria-pressed` reflects it.
- Quiz: unanswered, submitted (right and wrong marked, explanations shown, score in a `role="status"` line), retry.
- A lesson without a quiz file shows no quiz section.
- Unpublished or unknown lesson: the themed 404 page.
- Empty progress: the Continue card points at the first lesson of Term 1.

## Accessibility requirements

- No horizontal scrolling at 390 px; the outline collapses below 992 px.
- 3 px focus outline on every focusable element; quiz uses real `fieldset`, `legend` and radio inputs with labels.
- Control borders and text meet WCAG AA; code syntax colours meet 4.5:1 on the code background.
- Charts from notebooks keep their alt text where the notebook provides it.
