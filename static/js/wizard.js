// Start page: shows the reading form one step at a time (question, spread, significator,
// options, then a review with the Draw button). Runs after index.js and uses its
// hasSigPosition() and positionsData. Without this script every field shows at once.
// The guided answers (the g_* radios, outside the form so never sent) only set the real
// fields: the question box and the spread select. The tradition (mapping)
// is not asked: it stays Thoth unless changed in its own fold.
(function () {
    const form = document.getElementById("readingForm");
    const el = id => document.getElementById(id);
    if (!form || !el("wizRail")) return;

    const allSteps = Array.from(form.querySelectorAll(".wiz-step"));
    let current = 0;

    // The gentler first screen (a Garden experiment, web.GARDEN_GENTLE_FRONT): only the question
    // box and Draw, for the default spread and new cards. A visitor whose remembered settings, or
    // a link, choose another spread or a seed starts on the full steps (index.js has applied them).
    let quick = "gentle" in form.dataset && el("spreadSelect").value === form.dataset.gentle
        && !el("seedInput").value.trim();

    // The significator step only counts when the chosen spread has a significator position.
    function activeSteps() {
        return allSteps.filter(s => s.dataset.step !== "significator" || hasSigPosition());
    }
    function stepIndex(name) { return activeSteps().findIndex(s => s.dataset.step === name); }

    function selectedText(select) {
        const o = select.options[select.selectedIndex];
        return o ? o.text : "";
    }

    // ---------- guided answers ----------
    const radios = name => Array.from(document.querySelectorAll(`input[name="${name}"]`));
    const picked = name => { const r = radios(name).find(r => r.checked); return r ? r.value : ""; };
    const setPicked = (name, value) => radios(name).forEach(r => r.checked = r.value === value);
    // The plain answer, without its small print.
    const answerText = (name, value) => {
        const r = radios(name).find(r => r.value === value);
        return r ? r.nextElementSibling.firstChild.textContent.trim() : "";
    };
    const smallText = (name, value) => {
        const r = radios(name).find(r => r.value === value), s = r && r.nextElementSibling.querySelector("small");
        return s ? s.firstChild.textContent.trim() : "";
    };

    // Question: "Help me" opens the helper, "No question" sets the box aside (disabled, so it
    // is not sent, but kept in case they change their mind).
    function syncAsk() {
        const how = picked("g_ask");
        el("topicInput").disabled = how === "none";
        // Until one is chosen only the three answers show.
        form.querySelector(".ask-own").hidden = how !== "own";
        el("askHelper").hidden = how !== "help";
        if (how === "help" && !el("askHelper").open) el("askHelper").open = true;
    }
    function startAsk() {
        if (el("topicInput").value.trim()) setPicked("g_ask", "own");
        syncAsk();
    }
    radios("g_ask").forEach(r => r.addEventListener("change", () => {
        if (picked("g_ask") === "own") el("askHelper").open = false;
        syncAsk();
        render();
    }));
    // "Use this question" puts the finished question in the box and moves on to the spread it
    // suggests; Back comes back to the box to read or edit it.
    el("askHelper").addEventListener("ask:used", () => {
        setPicked("g_ask", "own");
        syncAsk();
        go(stepIndex("spread"));
    });
    // While the helper is open, the wizard's Back and Next step through its questions, so
    // there is only one pair of buttons (static/js/ask.js hides its own).
    const ask = window.ootkAsk;
    function inHelper() {
        return !!ask && activeSteps()[current].dataset.step === "question" && picked("g_ask") === "help";
    }
    el("askHelper").addEventListener("ask:step", () => render());
    el("askHelper").addEventListener("input", () => render());

    // Spread: how deep, then the spreads at that depth. Follows the select, which saved
    // settings, links and the question helper may have set; a new depth starts on its first spread.
    function syncSpreadGuide() {
        const key = el("spreadSelect").value;
        const opt = radios("g_spread").find(r => r.value === key);
        const depth = opt ? opt.closest("label").dataset.depth : "";
        setPicked("g_depth", depth);
        setPicked("g_spread", key);
        form.querySelector('[data-g="spread"]').hidden = !depth;
        radios("g_spread").forEach(r => {
            const label = r.closest("label");
            label.hidden = label.dataset.depth !== depth;
            label.querySelector(".g-suggested").hidden = r.value !== el("spreadSelect").dataset.suggested;
        });
    }
    radios("g_depth").forEach(r => r.addEventListener("change", () => {
        const first = radios("g_spread").find(s => s.closest("label").dataset.depth === r.value);
        if (first) setSelect("spreadSelect", first.value);
    }));
    radios("g_spread").forEach(r => r.addEventListener("change", () => setSelect("spreadSelect", r.value)));

    function setSelect(id, value) {
        el(id).value = value;
        el(id).dispatchEvent(new Event("change", { bubbles: true }));
    }

    // Options: the seed box shows only for a repeat.
    function syncOptions() {
        if (!picked("g_seed")) setPicked("g_seed", el("seedInput").value.trim() ? "own" : "new");
        form.querySelector(".seed-box").hidden = picked("g_seed") === "new";
    }
    radios("g_seed").forEach(r => r.addEventListener("change", () => {
        if (picked("g_seed") === "new") el("seedInput").value = "";
        syncOptions();
        if (picked("g_seed") !== "new") el("seedInput").focus({ preventScroll: true });
    }));

    function renderSpreadPreview() {
        const positions = positionsData[el("spreadSelect").value] || [];
        const names = positions.slice(0, 6).map(p => p.replace(/^\[Op \d+\]\s*/, "").replace(/^\d+\.\s*/, "").split(" (")[0]);
        const more = positions.length > 6 ? `, and ${positions.length - 6} more` : "";
        el("spreadPreview").textContent = positions.length ? `Positions: ${names.join(", ")}${more}.` : "";
    }

    function renderReview() {
        const key = el("spreadSelect").value;
        const seed = el("seedInput").value.trim();
        const rows = [
            ["Question", (!el("topicInput").disabled && el("topicInput").value.trim()) || "None: a general reading", "question"],
            // "Triad · 3 cards", as the spread list words it.
            ["Spread", smallText("g_spread", key).split(" · ").slice(0, 2).join(", "), "spread"],
        ];
        if (hasSigPosition()) rows.push(["Significator", el("significatorInput").value || "Not chosen yet", "significator"]);
        if (!el("bookTBox").hidden) {
            const opt = id => el(id).options[el(id).selectedIndex].text.split(":")[0];
            rows.push(["Expected in", `${opt("btPack")} pack, ${opt("btHouse")}, ${opt("btSign")}, ${opt("btSephira").replace(/^\d+\.\s*/, "")}`, "significator"]);
        }
        rows.push(["Cards", seed ? `Seed ${seed}` : "New cards, random seed", "options"]);
        el("wizReview").replaceChildren(...rows.flatMap(([label, value, step]) => {
            const dt = document.createElement("dt"), dd = document.createElement("dd");
            const edit = document.createElement("button");
            dt.textContent = label;
            dd.textContent = value;
            if (step === "question") dd.className = "q";
            edit.type = "button";
            edit.textContent = "Edit";
            edit.setAttribute("aria-label", `Edit ${label.toLowerCase()}`);
            edit.addEventListener("click", () => go(stepIndex(step)));
            return [dt, dd, edit];
        }));
    }

    // Blocks leaving a step that isn't complete; only the significator can be.
    function stepError(step) {
        if (step.dataset.step === "significator" && hasSigPosition() && !el("significatorInput").value)
            return "This spread needs a significator. Choose one to continue.";
        return "";
    }
    function showError(msg) {
        el("wizError").textContent = msg;
        el("wizError").hidden = !msg;
    }

    function render() {
        form.classList.toggle("quick", quick);
        form.querySelectorAll(".quick-only").forEach(q => q.hidden = !quick);
        el("wizRail").hidden = el("wizNav").hidden = quick;
        if (quick) {
            allSteps.forEach(s => s.toggleAttribute("data-hidden", s.dataset.step !== "question"));
            form.classList.remove("wiz-not-last");
            el("topicInput").disabled = false;
            form.querySelector(".ask-own").hidden = false;
            return;
        }
        const steps = activeSteps();
        current = Math.max(0, Math.min(current, steps.length - 1));
        const step = steps[current], last = current === steps.length - 1;
        allSteps.forEach(s => s.toggleAttribute("data-hidden", s !== step));
        form.classList.toggle("wiz-not-last", !last);
        const helper = inHelper(), helperLast = helper && ask.step === ask.count - 1;
        el("wizBack").disabled = current === 0 && !(helper && ask.step > 0);
        el("wizCount").textContent = helper ? `${ask.step + 1} of ${ask.count}` : `Step ${current + 1} of ${steps.length}`;
        el("wizNext").textContent = !helper ? "Next" : helperLast ? "Use this question"
            : ask.step === ask.count - 2 ? "See my question" : "Next";
        el("wizNext").disabled = helperLast && !ask.canUse();
        el("wizRail").replaceChildren(...steps.map((s, i) => {
            const li = document.createElement("li"), b = document.createElement("button"), n = document.createElement("span");
            b.type = "button";
            n.textContent = i + 1;
            b.append(n, s.dataset.title);
            if (i === current) b.setAttribute("aria-current", "step");
            if (i < current) b.className = "done";
            b.addEventListener("click", () => go(i));
            li.append(b);
            return li;
        }));
        if (step.dataset.step === "question") syncAsk();
        if (step.dataset.step === "spread") { syncSpreadGuide(); renderSpreadPreview(); }
        if (step.dataset.step === "options") syncOptions();
        if (last) renderReview();
    }

    function go(i) {
        // Moving forward past an incomplete step stops on that step instead.
        const steps = activeSteps();
        for (let k = current; k < i && k < steps.length; k++) {
            const msg = stepError(steps[k]);
            if (msg) { current = k; render(); showError(msg); return; }
        }
        showError("");
        current = i;
        render();
        const field = activeSteps()[current].querySelector("textarea, select, input:not([type=hidden])");
        // Not on touch screens, where focusing a field pops up the keyboard.
        if (field && !field.closest("[hidden]") && matchMedia("(pointer: fine)").matches) field.focus({ preventScroll: true });
        form.scrollIntoView({ block: "nearest" });
    }

    // Turn the wizard on: the review step was hidden for visitors without JavaScript.
    form.classList.add("wizard");
    form.querySelector('.wiz-step[data-step="review"]').hidden = false;
    el("moreOptions").open = true;

    // Leaving the gentler screen: the full steps, or the question helper on the first step.
    // A question already typed counts as "I know what I want to ask", so it moves on to the spread.
    if (quick) {
        el("quickFull").addEventListener("click", () => {
            quick = false;
            startAsk();
            go(el("topicInput").value.trim() ? stepIndex("spread") : 0);
        });
        el("quickHelp").addEventListener("click", () => {
            quick = false;
            setPicked("g_ask", "help");
            syncAsk();
            go(0);
        });
    }

    el("wizBack").addEventListener("click", () => {
        if (inHelper() && ask.step > 0) { ask.go(ask.step - 1); form.scrollIntoView({ block: "nearest" }); }
        else go(current - 1);
    });
    el("wizNext").addEventListener("click", () => {
        if (!inHelper()) go(current + 1);
        else if (ask.step < ask.count - 1) { ask.go(ask.step + 1); form.scrollIntoView({ block: "nearest" }); }
        else ask.use();
    });
    el("spreadSelect").addEventListener("change", () => { renderSpreadPreview(); render(); });
    el("sigPicker").addEventListener("change", () => showError(""));

    // Enter in the question box, or in a one-line field, moves on until the last step,
    // where it draws as before. Runs before index.js's own submit handler.
    document.addEventListener("submit", e => {
        if (e.target !== form || quick) return;      // the gentler screen draws at once
        const steps = activeSteps();
        if (current < steps.length - 1) {
            e.preventDefault();
            e.stopImmediatePropagation();
            go(current + 1);
            return;
        }
        const missing = steps.find(stepError);
        if (missing) {
            e.preventDefault();
            e.stopImmediatePropagation();
            go(steps.indexOf(missing));
            showError(stepError(missing));
        }
    }, true);

    startAsk();
    render();
})();
