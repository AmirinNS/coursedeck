import { headerShouldHide, isOverflowing, resolvedTheme, saveTheme } from "./theme.js";

const header = document.querySelector(".cd-nav");
const desktop = matchMedia("(min-width: 992px)");
const phone = matchMedia("(max-width: 767.98px)");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const sheetElement = document.getElementById("course-outline");
let themeChoice = window.coursedeckTheme?.choice ?? "system";
let previousScroll = Math.max(0, scrollY);

function applyTheme() {
    window.coursedeckTheme?.apply();
    document.querySelectorAll("[data-theme-choice]").forEach((button) => {
        button.setAttribute("aria-pressed", String(button.dataset.themeChoice === themeChoice));
    });
    document.querySelector('meta[name="theme-color"]')?.setAttribute(
        "content", resolvedTheme(themeChoice, systemTheme.matches) === "dark" ? "#111827" : "#f6f8fa",
    );
}

function updateOutlineLabels() {
    const toggle = document.querySelector(".outline-toggle");
    if (toggle) toggle.setAttribute("aria-expanded", String(sheetElement.classList.contains("show")));
    const shortcut = document.querySelector(".outline-shortcut");
    if (shortcut) shortcut.setAttribute("aria-expanded", String(sheetElement.classList.contains("show")));
}

function closeDesktopOutline() {
    if (desktop.matches && sheetElement?.classList.contains("show")) {
        window.bootstrap?.Offcanvas.getInstance(sheetElement)?.hide();
    }
}

sheetElement?.addEventListener("show.bs.offcanvas", () => header?.classList.remove("reader-hidden"));
sheetElement?.addEventListener("shown.bs.offcanvas", () => {
    updateOutlineLabels();
    closeDesktopOutline();
});
sheetElement?.addEventListener("hidden.bs.offcanvas", () => {
    updateOutlineLabels();
    if (desktop.matches && (sheetElement.contains(document.activeElement) || document.activeElement === document.body)) {
        document.getElementById("lesson-title")?.focus({ preventScroll: true });
    }
});
desktop.addEventListener("change", closeDesktopOutline);

document.querySelectorAll("[data-theme-choice]").forEach((button) => {
    button.addEventListener("click", () => {
        themeChoice = button.dataset.themeChoice;
        try {
            saveTheme(localStorage, themeChoice);
        } catch {
            // Some contexts block access to the storage object itself.
        }
        if (window.coursedeckTheme) window.coursedeckTheme.choice = themeChoice;
        applyTheme();
        const dropdown = button.closest(".dropdown");
        const toggle = dropdown.querySelector("[data-bs-toggle]");
        window.bootstrap?.Dropdown.getInstance(toggle)?.hide();
        toggle.focus();
    });
});
systemTheme.addEventListener("change", applyTheme);
document.querySelectorAll("details.notebook-overflow").forEach((menu) => {
    menu.addEventListener("toggle", () => {
        if (menu.open) menu.querySelector("a")?.focus();
    });
    menu.querySelectorAll("a").forEach((link) => {
        link.addEventListener("click", () => {
            menu.open = false;
            menu.querySelector("summary").focus();
        });
    });
});
document.addEventListener("click", (event) => {
    document.querySelectorAll("details.notebook-overflow[open]").forEach((menu) => {
        if (!menu.contains(event.target)) menu.open = false;
    });
});

const doneForm = document.querySelector("[data-done-form]");
if (doneForm) {
    doneForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const button = doneForm.querySelector("button");
        const status = document.getElementById("done-status");
        const original = button.textContent;
        button.disabled = true;
        status.textContent = "Saving progress…";
        try {
            const response = await fetch(doneForm.action, {
                method: "POST",
                body: new FormData(doneForm),
                headers: { "Accept": "application/json" },
            });
            if (!response.ok) throw new Error("Could not save progress");
            const result = await response.json();
            button.textContent = result.done ? "✓ Done" : "Mark as done";
            button.setAttribute("aria-pressed", String(result.done));
            button.classList.toggle("btn-done", result.done);
            button.classList.toggle("btn-cd", !result.done);
            doneForm.action = result.done
                ? doneForm.action.replace("/done", "/undone")
                : doneForm.action.replace("/undone", "/done");
            document.querySelectorAll(".progress-track").forEach((bar) => {
                const percent = result.total ? Math.round(100 * result.done_count / result.total) : 0;
                bar.dataset.done = result.done_count;
                bar.dataset.total = result.total;
                bar.setAttribute("aria-valuenow", String(percent));
                bar.querySelector("span").style.width = `${percent}%`;
            });
            document.querySelectorAll(".progress-count").forEach((label) => {
                label.textContent = `${result.done_count} of ${result.total} lessons done`;
            });
            document.querySelectorAll(".outline-lessons a[aria-current='page'] .tick").forEach((tick) => {
                tick.classList.toggle("done", result.done);
                tick.setAttribute("aria-label", result.done ? "Done" : "Not done");
            });
            document.querySelectorAll("[data-bar-progress]").forEach((label) => {
                label.textContent = `${result.done_count}/${result.total} done`;
            });
            const shortcut = document.querySelector(".outline-shortcut");
            shortcut?.setAttribute("aria-label", `Course outline, ${result.done_count} of ${result.total} lessons done`);
            status.textContent = result.done ? "Lesson marked done." : "Lesson marked not done.";
        } catch {
            button.textContent = original;
            status.textContent = "Could not save progress. Try again.";
        } finally {
            button.disabled = false;
        }
    });
}

document.querySelectorAll("[data-jump-quiz]").forEach((button) => {
    button.addEventListener("click", () => {
        const quiz = document.getElementById("lesson-quiz");
        quiz.scrollIntoView({ block: "start", behavior: reducedMotion.matches ? "auto" : "smooth" });
        quiz.focus({ preventScroll: true });
    });
});

const enhancedScrollboxes = new Map();
let scrollFrame;
function updateScrollboxes() {
    scrollFrame = undefined;
    scrollboxes.forEach((element) => {
        if (isOverflowing(element)) {
            if (!element.hasAttribute("tabindex")) {
                element.tabIndex = 0;
                const added = ["tabindex"];
                if (!element.matches("table") && !element.hasAttribute("role")) {
                    element.setAttribute("role", "region");
                    added.push("role");
                }
                if (!element.hasAttribute("aria-label") && !element.hasAttribute("aria-labelledby")) {
                    const kind = element.matches(".input_area") ? "code"
                        : element.matches("table") ? "output table"
                        : element.classList.contains("katex-display") ? "display maths" : "output";
                    element.setAttribute("aria-label", `Scrollable ${kind}`);
                    added.push("aria-label");
                }
                enhancedScrollboxes.set(element, added);
            }
        } else if (enhancedScrollboxes.has(element)) {
            enhancedScrollboxes.get(element).forEach((attribute) => element.removeAttribute(attribute));
            enhancedScrollboxes.delete(element);
        }
    });
}
function scheduleScrollboxes() {
    scrollFrame ??= requestAnimationFrame(updateScrollboxes);
}
window.addEventListener("resize", scheduleScrollboxes, { passive: true });
window.addEventListener("load", scheduleScrollboxes);
document.fonts?.ready.then(scheduleScrollboxes);
document.querySelector(".notebook")?.addEventListener("toggle", scheduleScrollboxes, true);

document.querySelectorAll(".notebook .code_cell .input").forEach((input) => {
    const code = input.querySelector("pre");
    if (!code) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy-code";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy code");
    button.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(code.innerText);
            button.textContent = "Copied";
            setTimeout(() => { button.textContent = "Copy"; }, 1500);
        } catch {
            button.textContent = "Copy failed";
        }
    });
    input.append(button);
});

if (window.renderMathInElement) {
    renderMathInElement(document.querySelector(".notebook"), {
        delimiters: [
            { left: "$$", right: "$$", display: true },
            { left: "$", right: "$", display: false },
        ],
        throwOnError: false,
    });
}
// KaTeX replaces the source nodes, so measure the rendered display maths too.
const scrollboxes = [...document.querySelectorAll(".notebook .input_area, .notebook .output_wrapper, .notebook table, .notebook .katex-display")];

window.addEventListener("scroll", () => {
    const current = Math.max(0, scrollY);
    const delta = current - previousScroll;
    const menuOpen = Boolean(document.querySelector(".cd-nav .dropdown-menu.show"));
    const hide = headerShouldHide({
        phone: phone.matches && document.body.classList.contains("lesson-page") && !menuOpen,
        reducedMotion: reducedMotion.matches,
        current,
        previous: previousScroll,
        focusInside: header.contains(document.activeElement) || menuOpen,
        hidden: header.classList.contains("reader-hidden"),
    });
    header?.classList.toggle("reader-hidden", hide);
    if (Math.abs(delta) > 8 || current <= 56) previousScroll = current;
}, { passive: true });
header?.addEventListener("focusin", () => header.classList.remove("reader-hidden"));
document.addEventListener("focusin", (event) => {
    if (scrollboxes.includes(event.target)) event.target.scrollIntoView({ block: "nearest" });
});

applyTheme();
updateScrollboxes();

// "Show password" switches every password field in its form between hidden and visible.
document.querySelectorAll("[data-reveal-password]").forEach((toggle) => {
    const fields = toggle.form?.querySelectorAll('input[name^="password"]') ?? [];
    const sync = () => fields.forEach((field) => { field.type = toggle.checked ? "text" : "password"; });
    toggle.addEventListener("change", sync);
    // Hide the passwords again before submit so browsers store them as passwords.
    toggle.form?.addEventListener("submit", () => { toggle.checked = false; sync(); });
    sync();
});
