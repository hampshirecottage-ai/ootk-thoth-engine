// Start page: shows the reading form one step at a time (question, spread, significator,
// options, then a review with the Draw button). Runs after index.js and uses its
// hasSigPosition() and positionsData. Without this script every field shows at once.
// The question is one box. The guided answers (the g_* radios, outside the form so never
// sent) only set the real fields: the spread select and the seed. The tradition (mapping)
// is not asked: it stays Thoth unless changed in its own fold.
(function () {
    const form = document.getElementById("readingForm");
    const el = id => document.getElementById(id);
    if (!form || !el("wizRail")) return;

    const allSteps = Array.from(form.querySelectorAll(".wiz-step"));
    let current = 0;

    // Step counts for the owner (Umami funnels): a fixed event name per step, sent only where
    // the visit counter is on (window.umami exists only then). Nothing typed or chosen is sent
    // but the spread number and whether the question box was filled; never the question itself,
    // the seed, the significator or the cards. Each step counts once per page visit.
    const counted = new Set();
    function countStep(name, data) {
        if (counted.has(name) || !window.umami || typeof window.umami.track !== "function") return;
        counted.add(name);
        try { window.umami.track(name, data); } catch (err) { /* counting never blocks a reading */ }
    }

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
    const smallText = (name, value) => {
        const r = radios(name).find(r => r.value === value), s = r && r.nextElementSibling.querySelector("small");
        return s ? s.firstChild.textContent.trim() : "";
    };

    // Spread: how deep, then the spreads at that depth. Follows the select, which saved
    // settings and links may have set; a new depth starts on its first spread.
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
            ["Question", el("topicInput").value.trim() || "None: a general reading", "question"],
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
            // The question, and the significator too when the default spread needs one.
            allSteps.forEach(s => s.toggleAttribute("data-hidden",
                !(s.dataset.step === "question" || (s.dataset.step === "significator" && hasSigPosition()))));
            form.classList.remove("wiz-not-last");
            return;
        }
        const steps = activeSteps();
        current = Math.max(0, Math.min(current, steps.length - 1));
        const step = steps[current], last = current === steps.length - 1;
        allSteps.forEach(s => s.toggleAttribute("data-hidden", s !== step));
        form.classList.toggle("wiz-not-last", !last);
        el("wizBack").disabled = current === 0;
        el("wizCount").textContent = `Step ${current + 1} of ${steps.length}`;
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
        if (current > 0) countStep("wizard-" + step.dataset.step);
        if (step.dataset.step === "spread") { syncSpreadGuide(); renderSpreadPreview(); }
        if (step.dataset.step === "options") syncOptions();
        if (last) renderReview();
    }

    function go(i) {
        // Moving forward past an incomplete step stops on that step instead.
        const steps = activeSteps();
        for (let k = current; k < i && k < steps.length; k++) {
            const msg = stepError(steps[k]);
            if (msg) { current = k; render(); showError(msg); countStep("wizard-needs-significator"); return; }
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

    // Leaving the gentler screen: "More choices" goes on to the spread, keeping the question
    // typed so far (Back returns to it).
    if (quick) {
        el("quickFull").addEventListener("click", () => {
            countStep("more-choices");
            quick = false;
            go(stepIndex("spread"));
        });
    }

    el("wizBack").addEventListener("click", () => go(current - 1));
    el("wizNext").addEventListener("click", () => go(current + 1));
    el("spreadSelect").addEventListener("change", () => { renderSpreadPreview(); render(); });
    el("sigPicker").addEventListener("change", () => showError(""));

    // Enter in the question box, or in a one-line field, moves on until the last step,
    // where it draws as before. Runs before index.js's own submit handler.
    document.addEventListener("submit", e => {
        if (e.target !== form) return;
        const draw = () => countStep("draw", { spread: el("spreadSelect").value, screen: quick ? "gentle" : "wizard",
            question: el("topicInput").value.trim() ? "yes" : "no" });
        if (quick) { draw(); return; }               // the gentler screen draws at once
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
            return;
        }
        draw();
    }, true);

    // The fortune teller draws (the owner's idea, January 2027): pressing the machine's glass is
    // a Draw button (a submit button for the form). Where Draw would start the reading now, three
    // cards leave the deck on her table and land face up, the ball flares and a face-down card
    // slides out of the slot, and then the form is sent. The three faces are picked for show,
    // fresh each time; the reading's own cards are drawn by the server afterwards. Mid-wizard,
    // or for visitors who ask for less motion, the glass simply does what Draw does.
    const glass = el("machineGlass");
    const table = el("machineTable");

    // The cards' flight, worked out ahead in small fixed steps: each is flicked off the deck,
    // turns over under gravity, and a damped spring brings it down onto its place. Positions are
    // in the table's own pixels (twice the picture's 864 by 549).
    const TABLE_STEP = 1 / 240, TABLE_DECK = { x: 676, y: 880 };
    const TABLE_PLACES = [{ x: 752, y: 908, turn: -24 }, { x: 861, y: 914, turn: 0 }, { x: 1057, y: 893, turn: 16 }];
    const TABLE_GAP = 0.6, TABLE_SECONDS = 0.15 + 2 * TABLE_GAP + 1.25;
    function tableFlight() {
        const cards = TABLE_PLACES.map((place, i) => ({ start: 0.15 + i * TABLE_GAP, place, out: false,
            x: TABLE_DECK.x, y: TABLE_DECK.y, z: 0, vx: 0, vy: 0, vz: 0, tilt: 85, flip: 0, turn: -10, wTilt: 0, wFlip: 0, wTurn: 0 }));
        const frames = [];
        for (let k = 0; k <= TABLE_SECONDS / TABLE_STEP; k++) {
            const t = k * TABLE_STEP;
            for (const c of cards) {
                if (!c.out && t >= c.start) { c.out = true; c.vx = (c.place.x - c.x) * 1.1; c.vy = -820; c.vz = 120; c.wTilt = -260; c.wFlip = 330; }
                if (!c.out) continue;
                const pull = Math.min(1, Math.max(0, (t - c.start - 0.22) / 0.3));       // the spring takes over after the toss
                const ks = 210 * pull, kd = 2.5 + 24 * pull, kr = 150 * pull, dr = 1 + 19 * pull;
                c.vx += (ks * (c.place.x - c.x) - kd * c.vx) * TABLE_STEP;
                c.vy += (2400 * (1 - pull) + ks * (c.place.y - c.y) - kd * c.vy) * TABLE_STEP;
                c.vz += (ks * (3 - c.z) - kd * c.vz) * TABLE_STEP;
                c.x += c.vx * TABLE_STEP; c.y += c.vy * TABLE_STEP; c.z += c.vz * TABLE_STEP;
                c.wTilt += (kr * (86 - c.tilt) - dr * c.wTilt) * TABLE_STEP;
                c.wFlip += (kr * (180 - c.flip) - dr * c.wFlip) * TABLE_STEP;
                c.wTurn += (kr * (c.place.turn - c.turn) - dr * c.wTurn) * TABLE_STEP;
                c.tilt += c.wTilt * TABLE_STEP; c.flip += c.wFlip * TABLE_STEP; c.turn += c.wTurn * TABLE_STEP;
            }
            frames.push(cards.map(c => ({ out: c.out, x: c.x, y: c.y, z: c.z, tilt: c.tilt, flip: c.flip, turn: c.turn })));
        }
        return frames;
    }
    function clearTable() { if (table) table.replaceChildren(); }
    function playTable(picture) {
        const faces = JSON.parse(table.dataset.faces), picked = [];
        if (faces.length < TABLE_PLACES.length) return false;             // no pictures to show
        while (picked.length < TABLE_PLACES.length) {
            const face = faces[Math.floor(Math.random() * faces.length)];
            if (!picked.includes(face)) picked.push(face);
        }
        clearTable();
        table.style.setProperty("--table-scale", picture.clientWidth / 1728);
        const parts = TABLE_PLACES.map((place, i) => {
            const shadow = document.createElement("div"), card = document.createElement("div");
            shadow.className = "table-shadow"; card.className = "table-card";
            card.innerHTML = '<i class="back"></i><i class="face"></i>';
            card.lastChild.style.backgroundImage = `url("${picked[i]}")`;
            shadow.hidden = card.hidden = true;
            table.append(shadow, card);
            return { shadow, card, place };
        });
        // Her hands go back on top: the raised one, then the one resting on the table.
        for (const [src, left, top, width, height] of [[table.dataset.raised, 656, 692, 180, 112], [table.dataset.resting, 932, 808, 116, 92]]) {
            const hand = new Image();
            hand.src = src; hand.alt = "";
            hand.style.cssText = `left:${left}px;top:${top}px;width:${width}px;height:${height}px`;
            table.append(hand);
        }
        const frames = tableFlight(), began = performance.now();
        (function step(now) {
            if (!parts[0].card.isConnected) return;                       // the table was cleared
            const t = Math.min(TABLE_SECONDS, (now - began) / 1000);
            frames[Math.min(frames.length - 1, Math.round(t / TABLE_STEP))].forEach((c, i) => {
                const { shadow, card, place } = parts[i];
                shadow.hidden = card.hidden = !c.out;
                card.style.transform = `translate3d(${c.x}px,${c.y}px,${c.z}px) rotateX(${c.tilt}deg) rotateY(${c.flip}deg) rotateZ(${c.turn}deg)`;
                const height = Math.max(0, place.y - c.y);
                shadow.style.left = c.x + "px"; shadow.style.top = (place.y + 6) + "px";
                shadow.style.opacity = Math.max(0.15, 0.75 - height / 200); shadow.style.width = (92 + height * 0.3) + "px";
            });
            if (t < TABLE_SECONDS) requestAnimationFrame(step);
        })(began);
        return true;
    }

    if (glass) glass.addEventListener("click", e => {
        const picture = glass.closest(".front-picture");
        const drawsNow = quick || current === activeSteps().length - 1;
        if (!drawsNow || matchMedia("(prefers-reduced-motion: reduce)").matches || picture.classList.contains("summoning") || picture.classList.contains("dealing")) return;
        e.preventDefault();
        countStep("machine");
        picture.classList.add("dealing");
        const wait = table && playTable(picture) ? TABLE_SECONDS * 1000 - 500 : 0;
        setTimeout(() => picture.classList.add("summoning"), wait);
        setTimeout(() => form.requestSubmit(glass), wait + 1500);
        // Clear the table and put the card back if the reading did not start (a missing
        // significator) or the visitor comes back to this page.
        setTimeout(() => { picture.classList.remove("summoning", "dealing"); clearTable(); }, wait + 6000);
    });
    addEventListener("pageshow", () => { if (glass) { glass.closest(".front-picture").classList.remove("summoning", "dealing"); clearTable(); } });

    render();
})();
