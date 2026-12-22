// Nine: eyes that follow, moods that change, and the budget you drag it along. No dependencies.
(function () {
    "use strict";
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const cats = Array.from(document.querySelectorAll("svg.nine"));

    // ---- eyes: look at a point on the page
    function look(x, y) {
        for (const cat of cats) {
            const box = cat.getBoundingClientRect();
            if (!box.width || box.bottom < -200 || box.top > window.innerHeight + 200) { continue; }
            const dx = x - (box.left + box.width / 2), dy = y - (box.top + box.height * 0.42);
            const far = Math.hypot(dx, dy) || 1, pull = Math.min(1, far / 260);
            cat.style.setProperty("--ex", `${(dx / far) * 14 * pull}px`);
            cat.style.setProperty("--ey", `${(dy / far) * 11 * pull}px`);
        }
    }
    let typing = false;
    if (!calm) {
        let queued = false;
        window.addEventListener("pointermove", (ev) => {
            if (queued || typing || ev.pointerType === "touch") { return; }
            queued = true;
            requestAnimationFrame(() => { queued = false; look(ev.clientX, ev.clientY); });
        }, { passive: true });
        // While someone types, Nine reads along.
        document.addEventListener("input", (ev) => {
            const field = ev.target;
            if (!field.matches("input:not([type=range]):not([type=checkbox]):not([type=radio]), textarea")) { return; }
            typing = true;
            const box = field.getBoundingClientRect(), size = parseFloat(getComputedStyle(field).fontSize);
            look(box.left + Math.min(box.width, field.value.length * size * 0.52), box.top + box.height / 2);
            clearTimeout(look.timer); look.timer = setTimeout(() => { typing = false; }, 900);
        });
    }

    // ---- sign in: no peeking at passwords
    document.querySelectorAll("[data-nine-shy]").forEach((scene) => {
        const cat = scene.querySelector("svg.nine"), rest = cat && cat.dataset.mood;
        if (!cat) { return; }
        document.addEventListener("focusin", (ev) => { cat.dataset.mood = ev.target.type === "password" ? "sleep" : rest; });
    });

    // ---- the wait: shown when a form takes a while
    document.querySelectorAll("form[data-nine-wait]").forEach((form) => {
        const screen = document.getElementById("nine-wait");
        form.addEventListener("submit", () => {
            if (!screen) { return; }
            const say = screen.querySelector("p"), lines = JSON.parse(screen.dataset.lines);
            let i = 0;
            say.textContent = lines[0];
            screen.hidden = false;
            setInterval(() => { i = Math.min(i + 1, lines.length - 1); say.textContent = lines[i]; }, 2400);
        });
        window.addEventListener("pageshow", () => { if (screen) { screen.hidden = true; } });
    });

    // ---- the budget: drag Nine along the bar
    const stage = document.querySelector("[data-nine-stage]");
    if (stage) {
        const form = stage.closest("form"), cat = stage.querySelector("svg.nine");
        const range = stage.querySelector("input[type=range]"), field = form.querySelector("[name=budget]");
        const bar = stage.querySelector("[data-nine-bar]"), say = stage.querySelector("[data-nine-say]");
        const data = JSON.parse(stage.querySelector("script").textContent);
        const low = data.low, high = data.high, steps = 1000;
        const toBudget = (t) => {
            const raw = low * Math.pow(high / low, t / steps);
            const step = raw < 5000 ? 100 : raw < 20000 ? 500 : 1000;
            return Math.max(low, Math.min(high, Math.round(raw / step) * step));
        };
        const toStep = (b) => Math.round(steps * Math.log(Math.max(low, Math.min(high, b)) / low) / Math.log(high / low));
        const text = (n) => Math.round(n).toLocaleString("en-MY");
        const short = (n) => n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M` : n >= 1000 ? `${Math.round(n / 1000)}K` : `${n}`;

        function paint(budget, held) {
            const at = toStep(budget) / steps;
            stage.style.setProperty("--p", at);
            stage.classList.toggle("is-far", at > 0.52);
            range.setAttribute("aria-valuetext", `${data.symbol} ${text(budget)}`);
            let hit = null;
            for (const point of data.curve) { if (point.budget <= budget) { hit = point; } }
            const mix = hit ? hit.mix : [];
            while (bar.children.length > Math.max(mix.length, 1)) { bar.lastElementChild.remove(); }
            for (let i = 0; i < Math.max(mix.length, 1); i++) {
                const block = bar.children[i] || bar.appendChild(document.createElement("i"));
                block.textContent = data.names[mix[i]] || "";
            }
            const big = say.querySelector("b"), small = say.querySelector("span");
            if (!data.open) {
                big.textContent = `${data.symbol} ${text(budget)}`; small.textContent = "Tell me the product and I'll go find your creators.";
            } else if (hit && hit.creators) {
                big.textContent = `${hit.creators} ${hit.creators === 1 ? "creator" : "creators"}`; small.textContent = `and about ${short(hit.views)} views. That's what I can catch for you.`;
            } else {
                big.textContent = "A bit more"; small.textContent = "I can't catch a creator for that yet.";
            }
            cat.dataset.mood = held ? "locked" : !data.open ? "curious" : !hit || !hit.creators ? "hmm" : at > 0.62 ? "gotcha" : "curious";
        }
        let held = false;
        range.addEventListener("input", () => { const b = toBudget(+range.value); field.value = text(b); paint(b, held); });
        for (const name of ["pointerdown", "touchstart"]) { range.addEventListener(name, () => { held = true; stage.classList.add("is-held"); }, { passive: true }); }
        for (const name of ["pointerup", "pointercancel", "touchend", "change"]) {
            range.addEventListener(name, () => { held = false; stage.classList.remove("is-held"); paint(toBudget(+range.value), false); });
        }
        const typed = () => Number(field.value.replace(/[^\d.]/g, "")) || 0;
        field.addEventListener("input", () => { range.value = toStep(typed()); paint(typed(), false); });
        field.addEventListener("blur", () => { if (typed()) { field.value = text(Math.max(low, typed())); paint(typed(), false); } });
        const start = typed() || 5000;
        range.value = toStep(start);
        if (!calm && !sessionStorageSeen()) {
            // One entrance: Nine rides the bar out to the starting budget.
            stage.style.setProperty("--p", 0);
            requestAnimationFrame(() => requestAnimationFrame(() => paint(start, false)));
        } else { paint(start, false); }
    }
    function sessionStorageSeen() {
        try { const seen = sessionStorage.getItem("nine"); sessionStorage.setItem("nine", "1"); return seen; } catch { return false; }
    }
})();
