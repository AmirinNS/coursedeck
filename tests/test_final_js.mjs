import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

test("final quiz counts answers, focuses the first missing choice and allows a completed form", () => {
    const script = readFileSync(new URL("../static/js/final.js", import.meta.url), "utf8");
    const count = {};
    const feedback = { hidden: true };
    let focusedQuestion;
    const questions = [0, 1, 2].map((index) => {
        const input = { focus() { focusedQuestion = index; } };
        return {
            answered: false,
            querySelector(selector) {
                if (selector === "input") return input;
                if (selector === "input:checked" && this.answered) return input;
                return null;
            },
        };
    });
    const listeners = {};
    const form = {
        querySelectorAll: () => questions,
        querySelector: (selector) => selector === "[data-final-count]" ? count : feedback,
        addEventListener: (name, listener) => { listeners[name] = listener; },
    };
    runInNewContext(script, { document: { querySelector: () => form } });
    assert.equal(form.noValidate, true);
    assert.equal(count.textContent, "0 of 3 answered");

    questions[0].answered = true;
    listeners.change();
    assert.equal(count.textContent, "1 of 3 answered");
    let prevented = false;
    const event = { preventDefault() { prevented = true; } };
    listeners.submit(event);
    assert.equal(prevented, true);
    assert.equal(feedback.hidden, false);
    assert.equal(focusedQuestion, 1);

    questions[1].answered = questions[2].answered = true;
    listeners.change();
    assert.equal(count.textContent, "3 of 3 answered");
    assert.equal(feedback.hidden, true);
    prevented = false;
    listeners.submit(event);
    assert.equal(prevented, false);
});
