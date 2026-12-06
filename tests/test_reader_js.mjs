import assert from "node:assert/strict";
import test from "node:test";

import {
    headerShouldHide,
    isOverflowing,
    readTheme,
    resolvedTheme,
    savedTheme,
    saveTheme,
} from "../static/js/theme.js";

test("theme storage failures still allow an in-session preference", () => {
    assert.equal(readTheme({ getItem() { throw new Error("blocked"); } }), "system");
    assert.equal(saveTheme({ setItem() { throw new Error("blocked"); } }, "dark"), false);
    const values = new Map();
    assert.equal(saveTheme({ setItem(key, value) { values.set(key, value); } }, "dark"), true);
    assert.equal(readTheme({ getItem: (key) => values.get(key) }), "dark");
    assert.equal(savedTheme("invalid"), "system");
    assert.equal(resolvedTheme("system", true), "dark");
    assert.equal(resolvedTheme("system", false), "light");
    assert.equal(resolvedTheme("light", true), "light");
});

test("scroll containers become keyboard targets only when they overflow", () => {
    assert.equal(isOverflowing({ scrollWidth: 362, clientWidth: 360 }), true);
    assert.equal(isOverflowing({ scrollWidth: 361, clientWidth: 360 }), false);
    assert.equal(isOverflowing({ scrollWidth: 300, clientWidth: 360 }), false);
});

test("header hides only after a phone downward threshold and stays safe for focus", () => {
    const base = { phone: true, reducedMotion: false, current: 120, previous: 112, focusInside: false };
    assert.equal(headerShouldHide(base), false);
    assert.equal(headerShouldHide({ ...base, hidden: true }), true);
    assert.equal(headerShouldHide({ ...base, previous: 90 }), true);
    assert.equal(headerShouldHide({ ...base, previous: 90, focusInside: true }), false);
    assert.equal(headerShouldHide({ ...base, previous: 90, reducedMotion: true }), false);
    assert.equal(headerShouldHide({ ...base, previous: 90, phone: false }), false);
    assert.equal(headerShouldHide({ ...base, previous: 130 }), false);
    assert.equal(headerShouldHide({ ...base, current: 56, previous: 0 }), false);
});
