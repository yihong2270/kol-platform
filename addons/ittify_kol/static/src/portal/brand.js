// Brand channel: the budget turns into creators as it is typed. Without this script the page shows a fixed estimate.
(function () {
    "use strict";
    const NAMES = { instagram: "Instagram", tiktok: "TikTok", youtube: "YouTube", facebook: "Facebook", xhs: "XiaoHongShu" };

    // The small line under a fold says what is chosen inside it. Each field brings its own words (`data-line`, and `data-line-off` for a box without a tick).
    const folds = [...document.querySelectorAll("details.kb-fold")].map((fold) => [fold, fold.querySelector("summary small"), [...fold.querySelectorAll("[data-line]:not(option)")]]).filter(([, small, fields]) => small && fields.length);
    if (folds.length) {
        const there = (field, fold) => { for (let e = field; e !== fold; e = e.parentElement) { if (getComputedStyle(e).display === "none") { return false; } } return true; };
        const says = (field) => {
            if (field.type === "radio" || field.type === "checkbox") { return field.checked ? field.dataset.line : field.dataset.lineOff; }
            if (field.tagName === "SELECT") { const one = field.selectedOptions[0]; return !one ? "" : "line" in one.dataset ? one.dataset.line : one.text.charAt(0).toLowerCase() + one.text.slice(1); }
            if (field.type === "number") { const n = Number(field.value || field.placeholder); return n ? field.dataset.line.replace("% days", n === 1 ? "1 day" : `${n} days`) : ""; }
            return field.value.trim() ? field.dataset.line : "";
        };
        const write = () => folds.forEach(([fold, small, fields]) => {
            const line = fields.filter((field) => there(field, fold)).map(says).filter(Boolean).join(", ") || small.dataset.none || "";
            if (line) { small.textContent = line.charAt(0).toUpperCase() + line.slice(1); }
        });
        ["input", "change"].forEach((what) => document.addEventListener(what, write));
        window.addEventListener("pageshow", write);  // the browser may put old answers back
        write();
    }

    // A brand that picks its creators itself: what the ticked ones cost together, next to the budget.
    document.querySelectorAll("[data-kb-sum]").forEach((form) => {
        const out = form.querySelector("[data-kb-count]"), over = form.querySelector("[data-kb-over]"), budget = Number(form.dataset.budget || 0);
        const money = (value) => `${form.dataset.symbol}\u00a0${Math.round(value).toLocaleString("en-MY")}`;
        const refresh = () => {
            const ticked = Array.from(form.querySelectorAll("input[type=checkbox]:checked")), total = ticked.reduce((sum, box) => sum + Number(box.dataset.price || 0), 0);
            out.textContent = `${ticked.length} ${ticked.length === 1 ? "creator" : "creators"}, ${money(total)}`;
            over.textContent = total > budget ? `${money(total - budget)} over your budget` : `${money(budget - total)} left`;
        };
        form.addEventListener("change", refresh);
        window.addEventListener("pageshow", refresh);  // the browser may put old ticks back
        refresh();
    });

    document.querySelectorAll("[data-kb-ask]").forEach((form) => {
        const budget = form.querySelector("[data-kb-budget]");
        const split = form.querySelector("[data-kb-split]");
        if (!budget || !split) { return; }
        const bar = split.querySelector(".kb-split-bar");
        const say = split.querySelector("[data-kb-say]");
        const minimum = Number(budget.dataset.min || 0);
        let timer, last = 0;

        const amount = () => Number(budget.value.replace(/[^\d.]/g, "")) || 0;
        const line = (...parts) => say.replaceChildren(...parts.map((p) => {
            if (typeof p === "string") { return p; }
            const b = document.createElement("b"); b.textContent = p[0]; return b;
        }));

        async function refresh() {
            const ticket = ++last;
            const value = amount();
            if (value < minimum) {
                bar.replaceChildren();
                line(`The smallest budget is ${split.dataset.symbol} ${minimum.toLocaleString("en-MY")}.`);
                return;
            }
            const codes = Array.from(form.querySelectorAll("[name=platform]:checked")).map((c) => c.dataset.code).join(","), chosen = (name) => (form.querySelector(`[name=${name}]:checked`) || {}).value || "";
            let data;
            try {
                data = await (await fetch(`/brand/estimate?budget=${value}&platforms=${codes}&ads=${chosen("ads")}&quiet=${chosen("quiet")}`)).json();
            } catch { return; }
            if (ticket !== last) { return; }
            split.hidden = !data.open && !codes;
            // Keep the blocks that stay, so only new creators slide in.
            while (bar.children.length > data.mix.length) { bar.lastElementChild.remove(); }
            data.mix.forEach((code, i) => {
                let block = bar.children[i];
                if (!block) {
                    block = document.createElement("i");
                    block.append(document.createElement("span"));
                    bar.append(block);
                }
                block.className = `is-${code}`;
                block.firstElementChild.textContent = NAMES[code] || code;
            });
            if (data.creators) {
                line("About ", [`${data.creators} ${data.creators === 1 ? "creator" : "creators"}`], ...(data.views ? [" and ", [`${data.views_text} views`]] : []));
            } else {
                line(codes ? "Nobody on those platforms fits this budget yet." : "Not enough for a creator yet. Try a bigger budget.");
            }
        }

        budget.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 220); });
        budget.addEventListener("blur", () => { if (amount()) { budget.value = amount().toLocaleString("en-MY", { maximumFractionDigits: 0 }); } });
        form.addEventListener("change", (ev) => { if (["platform", "ads", "quiet"].includes(ev.target.name)) { refresh(); } });
    });

    // A brief about one creator: what they cost for what is chosen so far. The server works it out, the same way as for the plan.
    document.querySelectorAll("[data-kb-costs]").forEach((box) => {
        const form = box.closest("form"), { budget, who, like, hours } = form.elements, rest = form.querySelector("[data-kb-rest]"), price = box.querySelector("[data-kb-price]"), before = rest.textContent;
        const chosen = (name) => form.querySelector(`[name=${name}]:checked`), amount = () => Number(budget.value.replace(/[^\d.]/g, "")) || 0;
        let last = 0, costs = Number(box.dataset.costs), text = price.textContent;
        const write = () => {
            box.hidden = !costs;
            box.querySelector("[data-kb-what]").textContent = chosen("shape").dataset.name;
            price.textContent = text;
            rest.textContent = !costs ? before : amount() < costs ? `${box.dataset.who} alone costs ${text}. Type at least that much.` : `${text} for ${box.dataset.who}, the rest for others.`;
        };
        async function refresh() {
            const ticket = ++last, asks = new URLSearchParams({ who: who.value, like: like?.value || "", shape: chosen("shape").value, hours: hours.value, ads: chosen("ads").value, quiet: chosen("quiet").value });
            let data = { costs: 0, text: "" };
            try { data = await (await fetch(`/brand/estimate?${asks}`)).json(); } catch { /* no price is better than the one of something else */ }
            if (ticket === last) { ({ costs, text } = data); write(); }
        }
        budget.addEventListener("input", write);
        budget.addEventListener("blur", () => { if (amount()) { budget.value = amount().toLocaleString("en-MY", { maximumFractionDigits: 0 }); } });
        form.addEventListener("change", (ev) => { if (["shape", "hours", "ads", "quiet"].includes(ev.target.name)) { refresh(); } });
        window.addEventListener("pageshow", (ev) => { if (ev.persisted || performance.getEntriesByType("navigation")[0]?.type === "back_forward") { refresh(); } });  // the browser may put old answers back
        write();
    });

    // Building a plan takes a while: say what is happening.
    document.querySelectorAll("form[data-kb-wait]").forEach((form) => {
        const screen = document.getElementById("kb-wait");
        if (!screen) { return; }
        form.addEventListener("submit", () => {
            const say = screen.querySelector("p"), lines = JSON.parse(screen.dataset.lines);
            let i = 0;
            say.textContent = lines[0];
            screen.hidden = false;
            setInterval(() => { i = Math.min(i + 1, lines.length - 1); say.textContent = lines[i]; }, 2400);
        });
        window.addEventListener("pageshow", () => { screen.hidden = true; });
    });

    // Landing page: the budget brings posts to the pile, the product's name goes on the box.
    document.querySelectorAll("[data-lp-ask]").forEach((form) => {
        const { low, high, symbol, open, curve } = JSON.parse(form.querySelector("script").textContent), pile = document.querySelector("[data-lp=pile]");
        const range = form.querySelector("input[type=range]"), slide = range.parentElement, field = form.querySelector("[name=budget]"), product = form.querySelector("[name=product]");
        const at = (name) => pile.querySelector(`[data-lp=${name}]`), small = at("small"), names = document.querySelectorAll("[data-lp=name]"), text = (n) => Math.round(n).toLocaleString("en-MY");
        const short = (n) => n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M` : n >= 1000 ? `${Math.round(n / 1000)}K` : `${n}`;
        const toBudget = (t) => {
            const raw = low * Math.pow(high / low, t / 1000), step = raw < 5000 ? 100 : raw < 20000 ? 500 : 1000;
            return Math.max(low, Math.min(high, Math.round(raw / step) * step));
        };
        const toStep = (b) => Math.round(1000 * Math.log(Math.max(low, Math.min(high, b)) / low) / Math.log(high / low));

        function paint(budget) {  // the same reading as _landing_offer() in controllers/brand.py
            let hit = { creators: 0, views: 0 };
            for (const point of curve) { if (point.budget <= budget) { hit = point; } }
            const posts = Math.max(0, hit.creators - 1);
            slide.style.setProperty("--p", toStep(budget) / 1000);
            range.setAttribute("aria-valuetext", `${symbol} ${text(budget)}`);
            at("about").textContent = !hit.creators ? "A bit more, and you get" : open ? "About" : "For example";
            at("creators").textContent = hit.creators || 1;
            at("people").textContent = hit.creators > 1 ? "creators" : "creator";
            const seen = hit.creators ? hit.views : (curve[0] || hit).views;
            at("views").textContent = short(seen);
            at("views").parentElement.hidden = !seen;  // XiaoHongShu tells nobody how often a note was seen
            pile.classList.toggle("is-many", hit.creators > 5);
            pile.offer = { budget, creators: hit.creators || 1, views: seen };
            pile.dispatchEvent(new Event("offer"));  // landing.js plays on with it
            while (small.children.length > posts) { small.lastElementChild.remove(); }
            while (small.children.length < posts) {
                const post = new Image(90, 160);
                post.alt = ""; post.src = `${pile.dataset.art}post-${small.children.length % 12 + 1}.svg?v=${pile.dataset.v}`;
                small.append(post);
            }
        }
        function label() {
            const said = product.value.trim() || product.placeholder, most = Math.max(...said.split(/\s+/).map((word) => word.length));
            names.forEach((name) => {
                name.textContent = said.length > 60 ? `${said.slice(0, 58)}…` : said;
                name.style.setProperty("--fit", Math.min(1, 9.5 / most, said.length > 44 ? .62 : said.length > 30 ? .74 : said.length > 20 ? .88 : 1).toFixed(2));
            });
        }
        const typed = () => Number(field.value.replace(/[^\d.]/g, "")) || 0;
        range.addEventListener("input", () => { const b = toBudget(+range.value); field.value = text(b); paint(b); });
        field.addEventListener("input", () => { range.value = toStep(typed()); paint(typed()); });
        field.addEventListener("blur", () => { if (typed()) { field.value = text(Math.max(low, typed())); paint(Math.max(low, typed())); } });
        product.addEventListener("input", label);
        range.value = toStep(typed() || 5000);
        paint(typed() || 5000); label();
    });

    // Nine looks at whatever the visitor points at, or types in. Not at passwords.
    document.querySelectorAll("[data-nine]").forEach((nine) => {
        const secret = () => nine.classList.toggle("is-shy", document.activeElement.type === "password");
        document.addEventListener("focusin", secret); document.addEventListener("focusout", () => setTimeout(secret));
        if (matchMedia("(prefers-reduced-motion: reduce)").matches) { return; }
        let next = 0;
        const look = (x, y) => { cancelAnimationFrame(next); next = requestAnimationFrame(() => {
            const box = nine.getBoundingClientRect(), dx = x - box.left - box.width / 2, dy = y - box.top - box.height * .46, far = Math.hypot(dx, dy) || 1, pull = Math.min(1, far / 160);
            nine.style.setProperty("--look-x", (dx / far * pull).toFixed(2)); nine.style.setProperty("--look-y", (dy / far * pull).toFixed(2));
        }); };
        document.addEventListener("pointermove", (ev) => look(ev.clientX, ev.clientY), { passive: true });
        document.addEventListener("focusin", (ev) => { const box = ev.target.getBoundingClientRect(); look(box.left + box.width / 2, box.top + box.height / 2); });
    });

    // On a phone the price and the way to pay stay in view, until the real button is.
    document.querySelectorAll(".kb-paybar").forEach((bar) => {
        const pay = document.querySelector(bar.dataset.for || bar.getAttribute("href"));
        if (pay && window.IntersectionObserver) { new IntersectionObserver(([it]) => bar.classList.toggle("is-away", it.isIntersecting), { threshold: .15 }).observe(pay); }
    });

    // A long form, one part at a time. Without this script every part is on the page at once, each under its own heading.
    document.querySelectorAll("form[data-st]").forEach((form) => {
        const parts = Array.from(form.querySelectorAll(".st-part")), last = parts.length - 1, nav = document.createElement("ol"), free = form.dataset.st === "edit";  // free: everything is filled in already, so any part can be opened and saved
        const wants = (box) => !box.querySelector(":checked") && !(box.dataset.stUnless && form.querySelector(box.dataset.stUnless));  // a question that isn't asked for this kind of campaign needs no answer
        let now = 0;
        nav.className = free ? "st-tabs" : "kb-stages st-nav";
        form.prepend(nav);
        form.noValidate = true;  // a field of a part that isn't shown would stop the form without saying why

        const show = (i, moved) => {
            now = i;
            form.classList.toggle("is-first", free || !i);
            form.classList.toggle("is-last", free || i === last);
            parts.forEach((part, k) => part.classList.toggle("is-on", k === i));
            nav.replaceChildren(...parts.map((part, k) => {
                const li = document.createElement("li"), name = part.querySelector("h2").textContent;
                li.className = k < i ? "is-done" : k === i ? "is-now" : "";
                if (k === i) { li.setAttribute("aria-current", "step"); }
                if (free ? k === i : k >= i) { li.textContent = name; return li; }
                const back = document.createElement("button");
                back.type = "button"; back.textContent = name; back.addEventListener("click", () => go(k));
                li.append(back);
                return li;
            }));
            if (moved) {
                const title = parts[i].querySelector("h2");
                title.tabIndex = -1; title.focus({ preventScroll: true });
                if (form.getBoundingClientRect().top < 0) { form.scrollIntoView({ block: "start" }); }
            }
        };
        const go = (i) => { history.pushState({ st: i }, ""); show(i, true); };

        /** What still has to be filled in on this part, and pointed at. */
        const stuck = (part) => {
            const need = Array.from(part.querySelectorAll("[data-st-need]")).find(wants);
            const field = Array.from(form.elements).find((f) => (part.contains(f) || !f.closest(".st-part")) && f.willValidate && !f.checkValidity());
            part.querySelectorAll("[data-st-need]").forEach((box) => box.classList.toggle("is-missing", box === need));
            if (field && !(need && need.compareDocumentPosition(field) & Node.DOCUMENT_POSITION_FOLLOWING)) {
                const fold = field.closest("details"); if (fold) { fold.open = true; }
                field.reportValidity();
                return true;
            }
            if (need) { need.scrollIntoView({ block: "center" }); need.querySelector("input").focus({ preventScroll: true }); }
            return Boolean(need);
        };
        form.addEventListener("submit", (ev) => {
            const hold = () => { ev.preventDefault(); ev.stopImmediatePropagation(); };
            if (stuck(parts[now])) { hold(); return; }
            if (now < last && !free) { hold(); go(now + 1); return; }
            const missed = parts.findIndex((part) => Array.from(form.elements).some((f) => part.contains(f) && f.willValidate && !f.checkValidity()) || Array.from(part.querySelectorAll("[data-st-need]")).some(wants));
            if (missed >= 0) { hold(); go(missed); stuck(parts[missed]); }
        }, true);
        form.addEventListener("change", (ev) => { const box = ev.target.closest("[data-st-need].is-missing"); if (box) { box.classList.remove("is-missing"); } });
        const back = form.querySelector(".st-back");
        if (back) { back.addEventListener("click", () => go(now - 1)); }
        addEventListener("popstate", (ev) => { if (ev.state && Number.isInteger(ev.state.st)) { show(Math.min(ev.state.st, last), true); } });
        const from = Math.min(form.dataset.stAt ? Number(form.dataset.stAt) : history.state && Number.isInteger(history.state.st) ? history.state.st : 0, last);  // `stAt`: something was wrong there
        history.replaceState({ st: from }, "");
        form.classList.add("is-stepping");
        show(from);
    });

    // Printing needs a script, so its button only shows with one.
    document.querySelectorAll("[data-print]").forEach((button) => { button.hidden = false; button.addEventListener("click", () => print()); });

    // The last day can't be before the first.
    const start = document.getElementById("n-start"), end = document.getElementById("n-end");
    if (start && end) { start.addEventListener("change", () => { end.min = start.value; if (end.value && end.value < start.value) { end.value = start.value; } }); }
})();
