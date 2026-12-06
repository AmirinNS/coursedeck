export function savedTheme(value) {
    return ["system", "light", "dark"].includes(value) ? value : "system";
}

export function readTheme(storage) {
    try {
        return savedTheme(storage.getItem("coursedeck-theme"));
    } catch {
        return "system";
    }
}

export function saveTheme(storage, choice) {
    try {
        storage.setItem("coursedeck-theme", savedTheme(choice));
        return true;
    } catch {
        return false;
    }
}

export function resolvedTheme(choice, systemDark) {
    return choice === "system" ? (systemDark ? "dark" : "light") : choice;
}

export function isOverflowing(element) {
    return element.scrollWidth > element.clientWidth + 1;
}

export function headerShouldHide({ phone, reducedMotion, current, previous, focusInside, hidden = false }) {
    if (!phone || reducedMotion || focusInside || current <= 56) return false;
    const delta = current - previous;
    if (Math.abs(delta) <= 8) return hidden;
    return delta > 8 && current > 96;
}
