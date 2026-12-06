# coursedeck v2 design decisions

Approved by the owner on 2026-12-06. This specification guides Phases B0 through D of [the engine plan](../../plans/coursedeck-v2.md). The [clickable prototype](prototype/index.html) shows the approved Lab bench direction. Its screen and state controls and Decisions panel are for design review.

## Screens and breakpoints

| Screen | Route | Layout |
|---|---|---|
| Home | `/` | Signed-in learners see Continue reading first, with the course, next lesson and progress. Visitors start with the course list. |
| Catalog | `/courses` | Continue reading for returning learners, followed by the published course grid. First-time learners start with the grid. |
| Course | `/courses/<slug>` | Course details, progress and a Start or Continue action, followed by chapter-style lesson rows, the final quiz and a published Recommended next link where configured. |
| Lesson | `/lessons/<slug>` | Course breadcrumb, lesson title, time, completion action, intro video, notebook, lesson quiz and Previous and Next navigation. |
| Final quiz | `/courses/<slug>/final` and attempt URLs | Start screen with 12 questions and a 70% pass mark. Show all questions on one page during the attempt. Show score, outcome, wrongly answered question numbers and a retry action after grading. |
| Certificate | `/certificates/<id>` | Name as issued, course, issue date, lesson count and final quiz result. Include the public URL on the certificate and Print or save PDF and Copy link controls on the page. |

| Width | Reader | Catalog |
|---|---|---|
| Below 768 px | Single column. Fixed bottom bar with Previous, Outline and course progress, Next, and Quiz. Outline opens a bottom sheet. Colab and Download are in the overflow beside Mark as done. | One column. |
| 768–991 px | Wider single column, an outline button that opens the sheet, inline notebook actions, and Previous and Next at the end. | Two columns. |
| From 992 px | Sticky 272 px outline alongside the notebook, inline actions under the title, and Previous and Next at the end. | Two columns in the 1140 px container. |

The 390 px layout sets the hierarchy. At 360 px the page still fits the viewport. Keep wide code, tables and display maths in their own scrollable regions. At 768 px and 1440 px use the same content order and maintain the 70ch prose measure.

## Decisions

| Decision | Why | Alternative and trade-off |
|---|---|---|
| Continue reading first | Returning learners can reopen their lesson in one tap. | A course grid first prioritizes discovery and makes resuming slower. |
| Thumb-reachable reader controls | Previous, Outline and progress, Next, and Quiz stay available while reading. The sheet preserves scroll position when closed. | An inline chapter list reduces taps but pushes the notebook down. |
| Theme in the global header | Light, Dark and System are available across the app. First visit uses System and a saved preference applies before first paint. | Per-lesson controls would make the setting harder to find elsewhere. |
| Notebook actions beside completion | Keep Mark as done visible and put Colab and Download in the phone overflow. Display them inline from 768 px. | All three actions above the video would use more of the first phone viewport. |
| Separate input and output surfaces | IBM Plex Mono and syntax colors set code apart from prose. Light mode uses navy inputs and white outputs. Dark mode uses navy inputs and lighter slate outputs with readable text. | A shared surface makes it harder to tell the code and output apart. |
| Published course cards only | Course cards show level, estimated hours and lesson count together. In-progress courses show the done count and a bar. Completed courses show a tick and the label Completed. | Coming soon cards create dead ends in a catalog for starting study. |
| All 12 final questions on one page | Learners can scan, skip and revisit questions before committing answers. An answered count and an incomplete-submit message support review. | A question per screen shortens each view and adds taps when moving between answers. |
| Printable A4 landscape certificate | A light paper surface, navy type, green rule and Plex typography fit the Lab bench style. The layout leaves room for long names and the public URL. | Portrait fits the phone preview more closely and gives the print layout less room across the page. |
| Reader header responds to scroll | On phones, the header hides after a short downward scroll and returns on upward scroll. Keep it visible while focused, and with reduced motion. | A persistently visible header takes space from the reader. |

## States and accessibility

- Visitors can read all published lessons. Where progress controls appear for signed-in learners, show a sign-in action for visitors. Sign-in is required to start a final.
- Keep Previous and Next positionally stable at course boundaries. Omit the Quiz shortcut when the lesson has no quiz. Keep existing lesson quiz feedback distinct from the final result.
- The outline sheet uses modal focus containment, an accessible close button, Escape, and focus return. Use `aria-current="page"` for the current lesson. Keep focus visible during header transitions, when jumping to the quiz, and near the fixed bar.
- Phone controls have a 44 px minimum target and the bottom bar includes safe-area padding. Preserve 3 px focus outlines and WCAG AA contrast in each theme. Draw status from text and icons as well as color.
- While a video is unavailable, show a short notice and leave the notebook readable. Empty catalog and course views give learners a clear next action.
- Preserve answered final questions while learners move around the page. Provide a visible unanswered check before grading, a pass or retry action afterwards, and the next step if lessons remain. Show question numbers for wrong answers and keep the answer key private.
- Ask for a display name when needed before claiming a certificate. Make clear that anyone with the public URL can see the name on it. Print in light colors from either theme on one A4 landscape page.
- The prototype uses sample progress, course metadata, video, quiz and certificate details. It demonstrates navigation and layout with local state.

## Prototype verification

Chrome previews cover all six screens at 390, 768 and 1440 px in both themes, plus the reader at 360 px. The review exercised the outline sheet and Escape, scroll direction and reduced motion, persisted and system themes, the final quiz fail and retry flow, and certificate claiming. Chrome printed the certificate on one A4 landscape page.
