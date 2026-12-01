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
