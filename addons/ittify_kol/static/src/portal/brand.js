// Brand channel: the budget turns into creators as it is typed. Without this script the page shows a fixed estimate.
(function () {
    "use strict";
    const NAMES = { instagram: "Instagram", tiktok: "TikTok", youtube: "YouTube", facebook: "Facebook", xhs: "XiaoHongShu" };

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
            const codes = Array.from(form.querySelectorAll("[name=platform]:checked")).map((c) => c.dataset.code).join(",");
            let data;
            try {
                data = await (await fetch(`/brand/estimate?budget=${value}&platforms=${codes}`)).json();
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
                line("About ", [`${data.creators} ${data.creators === 1 ? "creator" : "creators"}`], " and ", [`${data.views_text} views`]);
            } else {
                line(codes ? "Nobody on those platforms fits this budget yet." : "Not enough for a creator yet. Try a bigger budget.");
            }
        }

        budget.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 220); });
        budget.addEventListener("blur", () => { if (amount()) { budget.value = amount().toLocaleString("en-MY", { maximumFractionDigits: 0 }); } });
        form.addEventListener("change", (ev) => { if (ev.target.name === "platform") { refresh(); } });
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

    // Landing page: moving the budget redraws what it buys.
    document.querySelectorAll("[data-lp-ask]").forEach((form) => {
        const data = JSON.parse(form.querySelector("script").textContent), { low, high, symbol } = data;
        const range = form.querySelector("input[type=range]"), slide = range.parentElement, field = form.querySelector("[name=budget]");
        const at = (name) => document.querySelector(`[data-lp=${name}]`);
        const text = (n) => Math.round(n).toLocaleString("en-MY"), money = (n) => `${symbol} ${text(n)}`;
        const short = (n) => n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M` : n >= 1000 ? `${Math.round(n / 1000)}K` : `${n}`;
        const el = (tag, value) => { const node = document.createElement(tag); node.textContent = value; return node; };
        const toBudget = (t) => {
            const raw = low * Math.pow(high / low, t / 1000), step = raw < 5000 ? 100 : raw < 20000 ? 500 : 1000;
            return Math.max(low, Math.min(high, Math.round(raw / step) * step));
        };
        const toStep = (b) => Math.round(1000 * Math.log(Math.max(low, Math.min(high, b)) / low) / Math.log(high / low));

        // The same two readings as _landing_offer() in controllers/brand.py.
        function offer(budget) {
            if (data.open) {
                let hit = null;
                for (const point of data.curve) { if (point.budget <= budget) { hit = point; } }
                const mix = (hit && hit.mix) || [], count = {};
                mix.forEach((code) => { count[code] = (count[code] || 0) + 1; });
                const rows = Object.entries(count).sort((x, y) => y[1] - x[1]).map(([code, n]) => ({ key: String(n), size: n, title: data.names[code] || code, sub: n === 1 ? "1 creator" : `${n} creators`, views: "", price: "" }));
                const cost = hit ? hit.spent : 0;
                return { rows, creators: mix.length, views: hit ? hit.views : 0, spent: `${money(cost)} of ${money(budget)}`, cost };
            }
            const rows = []; let spent = 0, views = 0;
            for (const c of data.example) {
                if (spent + c.price > budget) { continue; }
                spent += c.price; views += c.views;
                rows.push({ key: String.fromCharCode(65 + rows.length), size: c.price, title: c.title, sub: c.sub, views: `${short(c.views)} views`, price: money(c.price) });
            }
            return { rows, creators: rows.length, views, spent: `${money(spent)} of ${money(budget)}`, cost: spent };
        }
        function paint(budget) {
            const now = offer(budget), list = at("rows"), share = at("share");
            slide.style.setProperty("--p", toStep(budget) / 1000);
            range.setAttribute("aria-valuetext", money(budget));
            at("spent").textContent = now.spent;
            while (share.children.length > now.rows.length) { share.lastElementChild.remove(); }
            now.rows.forEach((row, i) => { const block = share.children[i] || share.appendChild(document.createElement("i")); block.style.flexGrow = row.size; block.textContent = row.key; });
            list.replaceChildren(...now.rows.slice(0, 4).map((row) => {
                const li = document.createElement("li"), what = document.createElement("span");
                what.append(el("strong", row.title), el("small", row.sub));
                li.append(el("b", row.key), what, el("em", row.views), el("strong", row.price));
                return li;
            }));
            at("more").textContent = now.rows.length > 4 ? `and ${now.rows.length - 4} more` : now.rows.length ? "" : "Not enough for a creator yet. Try a bigger budget.";
            at("creators").textContent = now.creators;
            at("views").textContent = short(now.views);
            at("cpv").textContent = now.views ? `${symbol} ${(now.cost / now.views).toFixed(3)}` : "0";
        }
        const typed = () => Number(field.value.replace(/[^\d.]/g, "")) || 0;
        range.addEventListener("input", () => { const b = toBudget(+range.value); field.value = text(b); paint(b); });
        field.addEventListener("input", () => { range.value = toStep(typed()); paint(typed()); });
        field.addEventListener("blur", () => { if (typed()) { field.value = text(Math.max(low, typed())); paint(Math.max(low, typed())); } });
        range.value = toStep(typed() || 5000);
        paint(typed() || 5000);
    });

    // On a phone the price and the way to pay stay in view, until the real button is.
    document.querySelectorAll(".kb-paybar").forEach((bar) => {
        const pay = document.querySelector(bar.dataset.for || bar.getAttribute("href"));
        if (pay && window.IntersectionObserver) { new IntersectionObserver(([it]) => bar.classList.toggle("is-away", it.isIntersecting), { threshold: .15 }).observe(pay); }
    });

    // A long form, one part at a time. Without this script every part is on the page at once, each under its own heading.
    document.querySelectorAll("form[data-st]").forEach((form) => {
        const parts = Array.from(form.querySelectorAll(".st-part")), last = parts.length - 1, nav = document.createElement("ol"), free = form.dataset.st === "edit";  // free: everything is filled in already, so any part can be opened and saved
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
            const need = Array.from(part.querySelectorAll("[data-st-need]")).find((box) => !box.querySelector(":checked"));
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
            const missed = parts.findIndex((part) => Array.from(form.elements).some((f) => part.contains(f) && f.willValidate && !f.checkValidity()) || Array.from(part.querySelectorAll("[data-st-need]")).some((box) => !box.querySelector(":checked")));
            if (missed >= 0) { hold(); go(missed); stuck(parts[missed]); }
        }, true);
        form.addEventListener("change", (ev) => { const box = ev.target.closest("[data-st-need].is-missing"); if (box) { box.classList.remove("is-missing"); } });
        const back = form.querySelector(".st-back");
        if (back) { back.addEventListener("click", () => go(now - 1)); }
        addEventListener("popstate", (ev) => { if (ev.state && Number.isInteger(ev.state.st)) { show(Math.min(ev.state.st, last), true); } });
        const from = history.state && Number.isInteger(history.state.st) ? Math.min(history.state.st, last) : 0;
        history.replaceState({ st: from }, "");
        form.classList.add("is-stepping");
        show(from);
    });

    // The last day can't be before the first.
    const start = document.getElementById("n-start"), end = document.getElementById("n-end");
    if (start && end) { start.addEventListener("change", () => { end.min = start.value; if (end.value && end.value < start.value) { end.value = start.value; } }); }
})();
