// Tips under the Question box (templates/_settings_fields.html), on the start page and /pick.
// As the visitor types, they suggest a more open wording. They only advise: nothing here
// changes the question, the form or which cards are drawn.
(function () {
    const box = document.getElementById("topicInput"), out = document.getElementById("askHints");
    if (!box || !out) return;

    // Plain words: the visitor may never have had a reading before.
    const YES_NO = "A yes/no question boxes every card into one answer. Try asking how or what instead.";
    const WHEN = "Timing is hard to read. Ask what needs to happen instead.";
    const OTHER = "This centres someone else. The reading speaks best to you, so ask about your part in it.";
    const SHORT = "A short question gives your AI little to go on. A line about the situation helps.";

    function tips(t) {
        const found = [];
        if (!t) return found;
        if (/^(will|should|is|are|does|do|did|can|could|am|would|has|have|was)\b/i.test(t)) found.push(["warn", YES_NO]);
        if (/\bwhen\b/i.test(t)) found.push(["warn", WHEN]);
        if (/\b(he|she|they|him|her|them|his|hers|their)\b/i.test(t) && !/\b(i|me|my|we|us|our)\b/i.test(t))
            found.push(["", OTHER]);
        if (t.split(/\s+/).length < 5) found.push(["", SHORT]);
        return found;
    }

    function render() {
        out.replaceChildren(...tips(box.value.trim()).map(([cls, text]) => {
            const p = document.createElement("p");
            if (cls) p.className = cls;
            p.textContent = text;
            return p;
        }));
    }
    // Wait for a pause in typing, so the tips don't flicker with every letter.
    let timer;
    box.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(render, 600); });
    render();
})();
