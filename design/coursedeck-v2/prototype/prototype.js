const courses = [
    {
        title: "Python for Data", level: "Foundations", hours: "5 hours", next: 1,
        summary: "Clean, combine and visualize data with NumPy, pandas and Matplotlib.",
        code: "P", lessons: ["NumPy arrays", "pandas basics", "Loading and cleaning data", "groupby, merge and reshape", "Visualization"]
    },
    {
        title: "SQL and Data Management", level: "Foundations", hours: "5 hours", next: 2,
        summary: "Query relational data with SQLite and see how the same work translates to MongoDB.",
        code: "S", lessons: ["Relational model and SELECT", "Filtering and aggregation", "JOINs", "CTEs and window functions", "MongoDB aggregation and Python"]
    },
    {
        title: "Math for Data Science", level: "Foundations", hours: "5 hours", next: 3,
        summary: "Build an intuition for vectors, gradients, probability and distributions.",
        code: "M", lessons: ["Vectors and matrices", "Matrix operations", "Derivatives and gradients", "Probability and Bayes’ theorem", "Random variables and distributions"]
    },
    {
        title: "Exploratory data analysis", level: "Project", hours: "3 hours",
        summary: "Take a dataset from its first inspection to a short report with charts and conclusions.",
        code: "E", lessons: ["Exploratory data analysis"]
    }
];

// These practice prompts drive the prototype only. The course finals are authored separately.
const samples = [
    ["Which pandas method gives you the number of missing values in each column?", ["df.isna().sum()", "df.dropna().sum()", "df.count()", "df.describe()"]],
    ["What is the shape of a two-dimensional array with 3 rows and 4 columns?", ["(3, 4)", "(4, 3)", "(12,)", "(7,)"]],
    ["Which operation selects rows by a label?", [".loc", ".iloc", ".count()", ".head()"]],
    ["Which chart helps you inspect how values spread across numeric bins?", ["Histogram", "Line chart", "Pie chart", "Stacked bar"]],
    ["What does an inner merge keep?", ["Rows with a match", "Every left row", "Every right row", "Unmatched rows only"]],
    ["What does errors='coerce' do when pandas parses an invalid date?", ["Produces NaT", "Returns today", "Drops the row", "Returns zero"]],
    ["Which operation gives each row its group’s mean while keeping the original row count?", ["transform", "agg", "sort_values", "pivot"]],
    ["What should you inspect before removing rows with missing values?", ["How many rows and which groups would be lost", "Only the row index type", "Only the maximum value", "The chart title"]],
    ["Which chart helps you see a relationship between two numeric variables?", ["Scatter plot", "Pie chart", "Count table", "Histogram of one variable"]],
    ["What does pandas melt do to measurement columns?", ["Moves them into rows", "Sorts them alphabetically", "Replaces them with their sum", "Converts them into dates"]],
    ["Which statistic is generally less sensitive to a single very large outlier?", ["Median", "Mean", "Maximum", "Range"]],
    ["Why check join keys for duplicates before merging two tables?", ["Duplicate keys can multiply rows", "Duplicates eliminate every match", "Merges always deduplicate", "Key order changes the data type"]]
];

const content = document.querySelector("#content");
const review = document.querySelector(".review");
const screenControl = document.querySelector("#screen");
const stateControl = document.querySelector("#state");
const header = document.querySelector("#header");
const outline = document.querySelector("#outline");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 767px)");
const wide = matchMedia("(min-width: 992px)");
const screens = Array.from(screenControl.options, option => option.value);
const demoDone = [new Set([0, 1]), new Set([0, 1, 2, 3, 4]), new Set(), new Set()];
let courseIndex = 0;
let lessonIndex = 2;
let screen = "home";
let state = "default";
let previousScroll = 0;
let attempt = null;
let attemptNumber = 0;
let passed = false;
let certificateName = "Alex Lim";

const params = new URLSearchParams(location.search);
if (params.get("review") === "0") review.hidden = true;
if (["light", "dark"].includes(params.get("theme"))) {
    themeChoice = params.get("theme");
    applyTheme();
}

const course = () => courses[courseIndex];
const selection = () => course().lessons[lessonIndex];
const doneCount = (index = courseIndex) => demoDone[index].size;
const lessonLink = (index, lesson) => `#lesson/${index}/${lesson}`;
const courseLink = index => `#course/${index}`;
function navigate(link) {
    if (location.hash === link) renderRoute();
    else location.hash = link;
}

function progress(index = courseIndex) {
    const total = courses[index].lessons.length;
    const count = doneCount(index);
    return `<div class="progress-line"><span>${count} of ${total} lessons done</span>
        <progress max="${total}" value="${count}" aria-label="Lessons done"></progress></div>`;
}

function courseMeta(item) {
    return `${item.level} · ${item.hours} · ${item.lessons.length} ${item.lessons.length === 1 ? "lesson" : "lessons"}`;
}

function courseCards() {
    return `<div class="course-grid">${courses.map((item, index) => {
        const count = doneCount(index);
        const finished = index === 1 || (index === 0 && passed && count === item.lessons.length);
        return `<article class="card course-card">
            <h3>${item.title}</h3>
            <p>${item.summary}</p><div class="meta">${courseMeta(item)}</div>
            <div class="card-footer"><div class="card-status">${finished ? '<span class="complete">✓ Completed</span>'
                : count ? progress(index) : '<span class="small muted">Not started</span>'}</div>
                <a class="btn" href="${courseLink(index)}">View <span class="sr-only">${item.title}</span><span aria-hidden="true">→</span></a>
            </div>
        </article>`;
    }).join("")}</div>`;
}

function resumeCard(home) {
    const item = courses[0];
    const next = item.lessons.findIndex((_, index) => !demoDone[0].has(index));
    const lesson = next < 0 ? item.lessons.length - 1 : next;
    const heading = home ? "h1" : "h2";
    return `<section class="card resume" aria-label="Continue reading">
        <div><p class="eyebrow">Continue reading</p><${heading}>${item.lessons[lesson]}</${heading}>
        <p class="muted">${item.title} · Lesson ${lesson + 1} of ${item.lessons.length}</p></div>
        ${progress(0)}<a class="btn primary" href="${lessonLink(0, lesson)}">${next < 0 ? "Review lesson" : "Continue lesson"} <span aria-hidden="true">→</span></a>
    </section>`;
}

function homePage() {
    return `<div class="shell">${resumeCard(true)}
        <section class="section"><div class="section-head"><h2>Explore courses</h2><a href="#catalog">All courses <span aria-hidden="true">→</span></a></div>${courseCards()}</section>
    </div>`;
}

function catalogPage() {
    return `<div class="shell"><div class="page-heading"><h1>Courses</h1>
        <p class="lede">Learn data science with notebook lessons, hands-on exercises and a final quiz.</p></div>
        ${resumeCard(false)}<section class="section"><div class="section-head"><h2>All courses</h2><span class="meta">4 courses</span></div>${courseCards()}</section>
    </div>`;
}

function lessonRows(active = -1) {
    const item = course();
    return `<ol class="chapters">${item.lessons.map((title, index) => {
        const done = demoDone[courseIndex].has(index);
        const status = done ? "Done" : index === active ? "Current lesson" : "Not done";
        return `<li><a class="chapter" href="${lessonLink(courseIndex, index)}" ${active === index ? 'aria-current="page"' : ""}>
            <span class="${done ? "tick" : "muted"}" aria-hidden="true">${done ? "✓" : index === active ? "●" : "○"}</span>
            <span><strong>${title}</strong><small class="muted"><span class="mono">${item.code}${index + 1}</span> · ${status}</small></span>
            <span aria-hidden="true">›</span>
        </a></li>`;
    }).join("")}</ol>`;
}

function coursePage() {
    const item = course();
    const next = item.lessons.findIndex((_, index) => !demoDone[courseIndex].has(index));
    return `<div class="shell narrow">
        <nav class="breadcrumb" aria-label="Breadcrumb"><a href="#catalog">Courses</a><span aria-hidden="true">/</span><span>${item.title}</span></nav>
        <header class="page-heading"><div class="meta">${courseMeta(item)}</div><h1>${item.title}</h1><p class="lede">${item.summary}</p></header>
        <div class="card stack">${progress(courseIndex)}
            <a class="btn primary" href="${lessonLink(courseIndex, Math.max(0, next))}">${next < 0 ? "Review lessons" : next === 0 ? "Start course" : "Continue lesson"} <span aria-hidden="true">→</span></a>
        </div>
        <section class="section"><div class="section-head"><h2>Lessons</h2><span class="meta">${item.lessons.length} total</span></div>${lessonRows()}</section>
        <section class="section"><div class="card">
            <h2>Final quiz</h2><p class="muted">Take a 12-question quiz. Complete the lessons and pass the quiz to earn your course certificate.</p>
            <div class="actions"><a class="btn" href="#final">View final quiz <span aria-hidden="true">→</span></a>
            ${passed && courseIndex === 0 && doneCount(0) === courses[0].lessons.length ? '<button class="btn primary" data-action="claim">Claim certificate</button>' : ""}</div>
        </div></section>
        ${item.next === undefined ? "" : `<section class="section card"><h2>Recommended next</h2>
            <a href="${courseLink(item.next)}">${courses[item.next].title} <span aria-hidden="true">→</span></a></section>`}
    </div>`;
}

function outlinePanel(inSheet) {
    return `<div class="outline-card">
        <div class="${inSheet ? "dialog-head" : ""}"><div><p class="eyebrow muted">Course outline</p><h2>${course().title}</h2></div>
        ${inSheet ? '<form method="dialog"><button class="btn" aria-label="Close outline" autofocus>×</button></form>' : ""}</div>
        ${progress()}${lessonRows(lessonIndex)}
        <a class="btn" href="${courseLink(courseIndex)}">Course overview <span aria-hidden="true">→</span></a>
    </div>`;
}

function notebookBody() {
    if (courseIndex !== 0 || lessonIndex !== 2) {
        return `<article class="notebook"><h2>Why this matters</h2><p>${course().summary}</p>
            <p class="muted">This preview uses Loading and cleaning data for the full notebook example.</p>
            <a href="#lesson/0/2">Open the notebook example <span aria-hidden="true">→</span></a></article>`;
    }
    return `<article class="notebook" aria-label="Notebook lesson">
        <h2>Why this matters</h2>
        <p>Raw files rarely agree on date formats, missing values or even what counts as a duplicate. An explicit cleaning pipeline keeps those choices visible and makes the next run repeatable.</p>
        <h2>Read defensively</h2>
        <p>Read the source columns as text first. Parse dates with <code>errors="coerce"</code> so invalid dates are visible as missing values. Count those failures before deciding what to keep.</p>
        <div class="code"><div class="code-head"><span class="meta">In [1] · Python</span><button class="btn" data-action="copy">Copy</button></div>
            <div class="scrollbox" tabindex="0" role="region" aria-label="Scrollable Python code"><pre><code><span class="kw">import</span> pandas <span class="kw">as</span> pd

orders = pd.read_csv(<span class="str">"orders.csv"</span>, dtype={<span class="str">"order_id"</span>: <span class="str">"string"</span>})
<span class="comment"># Keep a copy of the original dates for the audit.</span>
orders[<span class="str">"ordered_at_parsed"</span>] = pd.to_datetime(orders[<span class="str">"ordered_at"</span>], errors=<span class="str">"coerce"</span>)
orders[[<span class="str">"order_id"</span>, <span class="str">"ordered_at"</span>, <span class="str">"ordered_at_parsed"</span>]].head(<span class="num">3</span>)</code></pre></div></div>
        <div class="output"><p class="meta">Out [1]</p><div class="scrollbox" tabindex="0" role="region" aria-label="Scrollable output table">
            <table><thead><tr><th scope="col">order_id</th><th scope="col">ordered_at</th><th scope="col">ordered_at_parsed</th></tr></thead>
            <tbody><tr><td>A-001</td><td>2026-11-01</td><td>2026-11-01</td></tr>
            <tr><td>A-002</td><td>not recorded</td><td>NaT</td></tr><tr><td>A-003</td><td>2026-11-03</td><td>2026-11-03</td></tr></tbody></table></div></div>
        <h2>Measure the missing values</h2><p>Compare the share of missing values before and after parsing so new failures are easy to spot.</p>
        <div class="scrollbox math" tabindex="0" role="region" aria-label="Scrollable missing rate formula">
            <math display="block"><mrow><mtext>missing rate</mtext><mo>=</mo><mfrac><mtext>rows with a missing value</mtext><mtext>total rows inspected</mtext></mfrac><mo>×</mo><mn>100</mn><mo>%</mo></mrow></math></div>
        <aside class="callout"><strong>Common mistake</strong><p>Keep the raw strings until you know which source values failed and why.</p></aside>
        <h2>Exercise</h2><p>Count how many date strings were present in the source but could not be parsed.</p>
        <details class="solution"><summary>Show solution</summary><p><code>(orders["ordered_at"].notna() &amp; orders["ordered_at_parsed"].isna()).sum()</code> returns 1 for the three sample rows.</p></details>
    </article>`;
}

function questionMarkup(question, number, answer, correct, offset = 0) {
    const [prompt, choices] = question;
    return `<fieldset class="question" id="question-${number}"><legend>${number}. ${prompt}</legend>
        ${choices.map((_, index) => {
            const value = (index + offset) % choices.length;
            return `<label><input type="radio" name="q${number}" value="${value}" ${value === answer ? "checked" : ""}>
                <span>${choices[value]}${correct && value === 0 ? ' <strong class="complete">✓ Correct</strong>' : ""}</span></label>`;
        }).join("")}</fieldset>`;
}

function lessonPage() {
    const item = course();
    const previous = lessonIndex > 0 ? lessonLink(courseIndex, lessonIndex - 1) : "";
    const next = lessonIndex < item.lessons.length - 1 ? lessonLink(courseIndex, lessonIndex + 1) : "";
    const done = demoDone[courseIndex].has(lessonIndex);
    const fileActions = '<button class="btn" data-action="download">Download notebook</button><button class="btn" data-action="colab">Open in Colab</button>';
    const barLink = (target, label, symbol) => target
        ? `<a href="${target}"><strong aria-hidden="true">${symbol}</strong>${label}</a>`
        : `<span class="inactive"><strong aria-hidden="true">${symbol}</strong>${label}</span>`;
    return `<div class="shell reader">
        <aside class="outline-side card" aria-label="Course outline">${outlinePanel(false)}</aside>
        <div class="reader-main">
            <header class="reader-head">
                <nav class="breadcrumb" aria-label="Breadcrumb"><a href="${courseLink(courseIndex)}">${item.title}</a><span aria-hidden="true">/</span><span>Lesson ${lessonIndex + 1} of ${item.lessons.length}</span></nav>
                <h1>${selection()}</h1>
                <div class="meta">${item.code}${lessonIndex + 1} · About 40 min · Lesson quiz</div>
                <div class="actions">
                    <button class="btn ${done ? "" : "primary"}" data-action="done" aria-pressed="${done}">${done ? "✓ Done" : "Mark as done"}</button>
                    <details class="overflow"><summary class="btn" aria-label="Notebook actions">⋯</summary><div class="popover">${fileActions}</div></details>
                    <div class="actions desktop-file">${fileActions}</div>
                    <button class="btn inline-outline" data-dialog="outline">Course outline</button>
                    <span id="action-status" class="small muted" role="status"></span>
                </div>
            </header>
            <div class="video" aria-label="Lesson video preview">
                <p class="eyebrow">Lesson intro</p>
                <strong>${selection()}</strong>
                <button class="btn" data-action="video"><span aria-hidden="true">▶</span> Play intro</button>
            </div>
            ${notebookBody()}
            <section class="card lesson-quiz" id="lesson-quiz" tabindex="-1">
                <h2>Lesson quiz</h2><form class="assessment" id="practice-form">${questionMarkup(samples[0], 1)}
                    <button type="submit" class="btn primary">Check answer</button><div role="status" id="practice-feedback"></div>
                </form>
            </section>
            <nav class="pagination" aria-label="Lesson navigation">${previous ? `<a class="btn" href="${previous}">← Previous</a>` : "<span></span>"}
                ${next ? `<a class="btn" href="${next}">Next →</a>` : `<a class="btn" href="${courseLink(courseIndex)}">Course overview →</a>`}</nav>
        </div>
        <nav class="reader-bar" aria-label="Lesson shortcuts">
            ${barLink(previous, "Previous", "←")}
            <button class="active" data-dialog="outline" aria-label="Course outline, ${doneCount()} of ${item.lessons.length} lessons done"><span class="mono count">${doneCount()}/${item.lessons.length} done</span><span>Outline <span aria-hidden="true">⌃</span></span></button>
            ${barLink(next, "Next", "→")}
            <button data-action="jump-quiz"><strong aria-hidden="true">✓</strong>Quiz</button>
        </nav>
    </div>`;
}

let quizMode = "page";

function newAttempt() {
    const shift = attemptNumber++ % samples.length;
    attempt = {
        questions: [...samples.slice(shift), ...samples.slice(0, shift)],
        answers: {},
        current: 0,
        score: null
    };
    render(true);
}

function finalPage() {
    const intro = `<div class="page-heading"><h1>Final quiz</h1>
        <p class="lede">Show what you can do with arrays, data cleaning, joins and charts.</p></div>`;
    let body;
    if (!attempt) {
        body = `<section class="card stack">
            <h2>Before you start</h2><div class="meta">12 questions · 70% to pass</div>
            <p>Answer at least 9 correctly. You can retry as often as you like. Each retry draws from the course’s question pool.</p>
            <div class="actions"><button class="btn primary" data-action="start">Start final quiz</button></div>
        </section>`;
    } else if (attempt.score !== null) {
        const success = attempt.score >= 9;
        const wrong = attempt.questions.flatMap((_, index) => attempt.answers[index] === 0 ? [] : [index + 1]);
        const eligible = doneCount(0) === courses[0].lessons.length && success;
        body = `<section class="card stack"><h2>${success ? "✓ Passed" : "Keep practising"}</h2>
            <p class="lede">${attempt.score} of 12 correct · ${Math.round(attempt.score / 12 * 100)}%</p>
            ${wrong.length ? `<p>Review questions ${wrong.join(", ")}.</p>` : ""}
            ${success && !eligible ? `<p>Finish the ${courses[0].lessons.length - doneCount(0)} remaining lessons to claim your certificate.</p>` : ""}
            <div class="actions">
                ${eligible ? '<button class="btn primary" data-action="claim">Claim certificate</button>' : success ? '<a class="btn primary" href="#course/0">Continue course</a>' : ""}
                <button class="btn ${success ? "" : "primary"}" data-action="start">Try again</button>
                ${success ? "" : '<a class="btn" href="#course/0">Review lessons</a>'}
            </div></section>`;
    } else {
        const single = quizMode === "step";
        const questions = attempt.questions
            .map((question, index) => single && index !== attempt.current ? "" :
                `<section class="card">${questionMarkup(question, index + 1, attempt.answers[index], false, (index + attemptNumber) % 4)}</section>`)
            .join("");
        body = `<form class="assessment" id="final-form">
            <div class="attempt-head"><h2>${single ? `Question ${attempt.current + 1} of 12` : "Your attempt"}</h2>
                <span class="meta" id="answer-count" role="status">${Object.keys(attempt.answers).length} of 12 answered</span></div>
            ${single ? `<nav class="question-nav" aria-label="Jump to question">${samples.map((_, index) =>
                `<button class="btn" type="button" data-question="${index}" ${index === attempt.current ? 'aria-current="step"' : ""} aria-label="Question ${index + 1}">${index + 1}</button>`).join("")}</nav>` : ""}
            ${questions}
            <div role="status" class="feedback error" id="final-feedback" hidden></div>
            <div class="attempt-actions">
                ${single && attempt.current > 0 ? `<button class="btn" type="button" data-question="${attempt.current - 1}">← Previous</button>` : ""}
                ${single && attempt.current < 11 ? `<button class="btn primary" type="button" data-question="${attempt.current + 1}">Next question →</button>`
                    : '<button type="submit" class="btn primary">Submit final quiz</button>'}
            </div>
        </form>`;
    }
    return `<div class="shell narrow"><nav class="breadcrumb" aria-label="Breadcrumb"><a href="#course/0">Python for Data</a><span aria-hidden="true">/</span><span>Final quiz</span></nav>
        ${intro}${body}</div>`;
}

function certificatePage() {
    return `<div class="shell narrow">
        <nav class="breadcrumb" aria-label="Breadcrumb"><a href="#course/0">Python for Data</a><span aria-hidden="true">/</span><span>Certificate</span></nav>
        <div class="page-heading"><h1>Course certificate</h1>
            <p class="lede">Print or save as PDF. Anyone with the public link can view this certificate and the name on it.</p></div>
        <article class="certificate" aria-labelledby="cert-heading"><div class="certificate-inner">
            <p class="cert-brand">coursedeck</p><h2 id="cert-heading">Certificate of completion</h2>
            <p class="cert-name"></p><p>completed <strong>Python for Data</strong></p>
            <p class="meta">6 December 2026 · 5 lessons · Final quiz passed</p>
            <p class="cert-id mono">coursedeck.amirinns.site/certificates/7Qm4vZk1pT9nX2bL</p>
        </div></article>
        <div class="actions certificate-tools"><button class="btn primary" data-action="print">Print or save PDF</button><button class="btn" data-action="share">Copy link</button><span class="muted" id="share-status" role="status"></span></div>
    </div>`;
}

function statePage() {
    const entries = {
        home: ["Your next lesson will appear here", "Choose a course and start reading.", "#catalog", "Browse courses"],
        catalog: ["No published courses yet", "Check back when a course is available.", "#home", "Back to home"],
        course: ["No published lessons yet", "Choose another course in the catalog.", "#catalog", "Browse courses"],
        lesson: ["Lesson unavailable", "This lesson is unavailable. You can return to the course outline.", courseLink(courseIndex), "Back to course"],
        final: ["Final quiz unavailable", "The final quiz is still being prepared.", "#course/0", "Back to course"],
        certificate: ["Certificate unavailable", "Complete the lessons and pass the final quiz to earn a certificate.", "#course/0", "Back to course"]
    };
    const [title, detail, link, label] = entries[screen];
    const name = screenControl.options[screenControl.selectedIndex].text;
    if (state === "loading") {
        return `<div class="shell narrow"><section class="card status-card" role="status"><h1>${name}</h1><p class="muted">Loading…</p></section></div>`;
    }
    if (state === "error" && screen === "lesson") {
        return lessonPage().replace(/<div class="video"[\s\S]*?<\/div>/,
            '<div class="card status-card error" role="status"><h2>Video unavailable</h2><p>The written lesson is available below.</p></div>');
    }
    return `<div class="shell narrow"><section class="card status-card ${state === "error" ? "error" : ""}">
        <h1>${state === "error" ? `Could not load ${name.toLowerCase()}` : title}</h1>
        <p class="muted">${state === "error" ? "Try again or return to the previous screen." : detail}</p>
        <div class="actions">${state === "error" ? '<button class="btn primary" data-action="retry-state">Try again</button>' : ""}
        <a class="btn" href="${link}">${label}</a></div>
    </section></div>`;
}

function render(focus = false) {
    const views = { home: homePage, catalog: catalogPage, course: coursePage, lesson: lessonPage, final: finalPage, certificate: certificatePage };
    content.innerHTML = state === "default" ? views[screen]() : statePage();
    document.querySelector(".nav-link").toggleAttribute("aria-current", screen === "catalog");
    if (screen === "catalog") document.querySelector(".nav-link").setAttribute("aria-current", "page");
    const certificate = document.querySelector(".cert-name");
    if (certificate) certificate.textContent = certificateName;
    if (focus) {
        window.scrollTo(0, 0);
        content.focus({ preventScroll: true });
    }
}

function renderRoute() {
    const [target, coursePart, lessonPart] = location.hash.slice(1).split("/");
    screen = screens.includes(target) ? target : "home";
    if (/^[0-3]$/.test(coursePart) && ["course", "lesson"].includes(screen)) courseIndex = Number(coursePart);
    if (screen === "lesson" && /^[0-4]$/.test(lessonPart)) lessonIndex = Number(lessonPart);
    lessonIndex = Math.min(lessonIndex, course().lessons.length - 1);
    screenControl.value = screen;
    state = stateControl.value = "default";
    header.classList.remove("reader-hidden");
    previousScroll = 0;
    outline.close();
    render(true);
}

function status(message) {
    document.querySelector("#action-status").textContent = message;
}

function selectTheme(choice) {
    themeChoice = choice;
    try { localStorage.setItem("coursedeck-prototype-theme", choice); } catch {}
    applyTheme();
    updateThemeMenu();
    const menu = document.querySelector(".theme-menu");
    menu.open = false;
    menu.querySelector("summary").focus();
}

function updateThemeMenu() {
    document.querySelectorAll("[data-theme]").forEach(button =>
        button.setAttribute("aria-pressed", String(button.dataset.theme === themeChoice))
    );
}

const actions = {
    done(button) {
        const entries = demoDone[courseIndex];
        if (entries.has(lessonIndex)) entries.delete(lessonIndex);
        else entries.add(lessonIndex);
        const complete = entries.has(lessonIndex);
        button.classList.toggle("primary", !complete);
        button.setAttribute("aria-pressed", complete);
        button.textContent = complete ? "✓ Done" : "Mark as done";
        const side = document.querySelector(".outline-side");
        side.innerHTML = outlinePanel(false);
        const outlineButton = document.querySelector(".reader-bar [data-dialog]");
        outlineButton.querySelector(".count").textContent = `${doneCount()}/${course().lessons.length} done`;
        outlineButton.setAttribute("aria-label", `Course outline, ${doneCount()} of ${course().lessons.length} lessons done`);
        status(complete ? "Lesson marked done." : "Lesson marked unfinished.");
    },
    "jump-quiz"() {
        const quiz = document.querySelector("#lesson-quiz");
        quiz.scrollIntoView({ block: "start" });
        quiz.focus({ preventScroll: true });
    },
    "retry-state"() {
        state = stateControl.value = "default";
        render(true);
    },
    video(button) {
        button.closest(".video").innerHTML = '<strong>Lesson intro preview</strong><p>Video playback is represented here. Scroll down to read the notebook.</p>';
    },
    colab(button) {
        const menu = button.closest("details");
        if (menu) {
            menu.open = false;
            menu.querySelector("summary").focus();
        }
        status("This would open the notebook in a new Colab tab.");
    },
    download(button) {
        const code = document.querySelector(".code pre");
        const data = { cells: [{ cell_type: "code", execution_count: null, metadata: {}, outputs: [], source: code?.textContent ?? "# Sample notebook" }], metadata: {}, nbformat: 4, nbformat_minor: 4 };
        const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = "coursedeck-prototype.ipynb";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        const menu = button.closest("details");
        if (menu) {
            menu.open = false;
            menu.querySelector("summary").focus();
        }
        status("Sample notebook downloaded.");
    },
    async copy(button) {
        try {
            await navigator.clipboard.writeText(button.closest(".code").querySelector("pre").textContent);
            button.textContent = "Copied";
        } catch { button.textContent = "Select code to copy"; }
    },
    start: newAttempt,
    claim() {
        const dialog = document.createElement("dialog");
        dialog.innerHTML = '<form method="dialog" class="stack"><h2>Name on your certificate</h2><label for="cert-name-input">Display name</label><input id="cert-name-input" name="display_name" maxlength="80" required autofocus><div class="actions"><button class="btn primary" value="issue">Issue certificate</button><button class="btn" value="cancel" formnovalidate>Cancel</button></div></form>';
        document.body.append(dialog);
        dialog.querySelector("input").value = certificateName;
        dialog.addEventListener("close", () => {
            const name = dialog.querySelector("input").value.trim();
            const issued = dialog.returnValue === "issue" && name;
            dialog.remove();
            if (issued) {
                certificateName = name;
                navigate("#certificate");
            }
        }, { once: true });
        dialog.showModal();
    },
    print() { window.print(); },
    async share() {
        const response = document.querySelector("#share-status");
        try {
            await navigator.clipboard.writeText(new URL("#certificate", location.href).href);
            response.textContent = "Prototype link copied.";
        } catch { response.textContent = "Copy the public URL shown on the certificate."; }
    }
};

document.addEventListener("click", event => {
    const trigger = event.target.closest("button");
    for (const menu of document.querySelectorAll("details[open]:is(.theme-menu, .overflow)")) {
        if (!menu.contains(event.target)) menu.open = false;
    }
    if (event.target.closest("a[href^='#']") && outline.open) outline.close();
    if (!trigger) return;
    const { action, dialog, theme, question, mode } = trigger.dataset;
    if (theme) selectTheme(theme);
    if (dialog) {
        if (dialog === "outline") {
            outline.setAttribute("aria-label", `Course outline for ${course().title}`);
            outline.innerHTML = outlinePanel(true);
        }
        document.getElementById(dialog).showModal();
    }
    if (action) actions[action](trigger);
    if (mode) {
        quizMode = mode;
        document.querySelector("#rationale").close();
        if (screen === "final") render(true);
        else navigate("#final");
    }
    if (question !== undefined) {
        attempt.current = Number(question);
        render();
        const questionTitle = document.querySelector("#final-form legend");
        questionTitle.tabIndex = -1;
        questionTitle.focus();
    }
});

document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    const menu = event.target.closest("details[open]:is(.theme-menu, .overflow)");
    if (!menu) return;
    menu.open = false;
    menu.querySelector("summary").focus();
});

document.addEventListener("change", event => {
    if (!attempt || !event.target.matches("#final-form input")) return;
    attempt.answers[Number(event.target.name.slice(1)) - 1] = Number(event.target.value);
    document.querySelector("#answer-count").textContent = `${Object.keys(attempt.answers).length} of 12 answered`;
    document.querySelector("#final-feedback").hidden = true;
});

document.addEventListener("submit", event => {
    if (event.target.id === "practice-form") {
        event.preventDefault();
        const selected = new FormData(event.target).get("q1");
        const note = document.querySelector("#practice-feedback");
        note.className = selected === "0" ? "feedback" : "feedback error";
        note.textContent = selected === "0"
            ? "Correct. isna() creates a mask and sum() counts missing values by column."
            : selected === null ? "Choose an answer first." : "Check which method returns a mask of missing values and try again.";
    }
    if (event.target.id !== "final-form") return;
    event.preventDefault();
    if (Object.keys(attempt.answers).length !== attempt.questions.length) {
        const feedback = document.querySelector("#final-feedback");
        feedback.hidden = false;
        feedback.textContent = "Answer every question before submitting.";
        return;
    }
    attempt.score = Object.values(attempt.answers).filter(answer => answer === 0).length;
    passed ||= attempt.score >= 9;
    render(true);
});

screenControl.addEventListener("change", () => navigate(screenControl.value === "lesson" ? "#lesson/0/2" : `#${screenControl.value}`));
stateControl.addEventListener("change", () => {
    state = stateControl.value;
    render(true);
});
window.addEventListener("hashchange", renderRoute);
window.addEventListener("scroll", () => {
    const current = Math.max(0, scrollY);
    const delta = current - previousScroll;
    const enabled = phone.matches && !reducedMotion.matches && screen === "lesson";
    if (!enabled || current <= 56 || delta < -8 || header.matches(":focus-within")) header.classList.remove("reader-hidden");
    else if (delta > 8 && current > 96) header.classList.add("reader-hidden");
    if (Math.abs(delta) > 8 || current <= 56) previousScroll = current;
}, { passive: true });
wide.addEventListener("change", () => { if (wide.matches && outline.open) outline.close(); });
updateThemeMenu();
renderRoute();
