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

    // The last day can't be before the first.
    const start = document.getElementById("n-start"), end = document.getElementById("n-end");
    if (start && end) { start.addEventListener("change", () => { end.min = start.value; if (end.value && end.value < start.value) { end.value = start.value; } }); }
})();
