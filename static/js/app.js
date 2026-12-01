// Vanilla JS. No framework. Keep it small.
document.addEventListener("DOMContentLoaded", () => {
    const outlineToggle = document.querySelector(".outline-toggle");
    const outline = document.getElementById("course-outline");
    if (outlineToggle && outline) {
        outlineToggle.addEventListener("click", () => {
            const open = outline.classList.toggle("open");
            outlineToggle.setAttribute("aria-expanded", String(open));
        });
    }

    const doneForm = document.querySelector("[data-done-form]");
    if (doneForm) {
        doneForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const button = doneForm.querySelector("button");
            const status = document.getElementById("done-status");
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
                document.querySelectorAll(".progress-count, .continue .muted").forEach((label) => {
                    label.textContent = `${result.done_count} of ${result.total} lessons done`;
                });
                document.querySelectorAll(".outline a[aria-current='page'] .tick").forEach((tick) => {
                    tick.classList.toggle("done", result.done);
                    tick.setAttribute("aria-label", result.done ? "Done" : "Not done");
                });
                status.textContent = result.done ? "Lesson marked done." : "Lesson marked not done.";
            } catch {
                status.textContent = "Could not save progress. Try again.";
            } finally {
                button.disabled = false;
            }
        });
    }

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
});
