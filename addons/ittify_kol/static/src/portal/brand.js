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

    // The last day can't be before the first.
    const start = document.getElementById("n-start"), end = document.getElementById("n-end");
    if (start && end) { start.addEventListener("change", () => { end.min = start.value; if (end.value && end.value < start.value) { end.value = start.value; } }); }
})();
