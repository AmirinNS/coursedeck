import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../static/js/certificate.js", import.meta.url), "utf8");

function page(clipboard) {
    const listeners = {};
    const makeButton = (action) => ({ addEventListener: (name, listener) => { listeners[action] = listener; } });
    const print = makeButton("print");
    const copy = makeButton("copy");
    const status = {};
    let printed = 0;
    const url = { textContent: "" };
    runInNewContext(script, {
        document: { querySelector: (selector) => selector.includes("print") ? print : selector.includes("copy-certificate") ? copy : selector.includes("status") ? status : url },
        navigator: { clipboard },
        window: {
            location: { href: "https://example.test/certificates/public-id" },
            print: () => { printed += 1; },
            getSelection: () => ({ selectAllChildren: () => { url.textContent = "selected"; } }),
        },
    });
    return { listeners, status, url, printed: () => printed };
}

test("certificate prints and copies its public URL", async () => {
    let written;
    const ui = page({ writeText: async (text) => { written = text; } });
    ui.listeners.print();
    assert.equal(ui.printed(), 1);
    await ui.listeners.copy();
    assert.equal(written, "https://example.test/certificates/public-id");
    assert.equal(ui.status.textContent, "Certificate link copied.");
});

test("certificate copy failure selects the printed URL", async () => {
    const ui = page({ writeText: async () => { throw new Error("denied"); } });
    await ui.listeners.copy();
    assert.equal(ui.status.textContent, "Copy the public URL printed on the certificate.");
    assert.equal(ui.url.textContent, "selected");
});
