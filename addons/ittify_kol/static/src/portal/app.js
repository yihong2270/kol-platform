// Staff app helpers. Every page works without them.
(function () {
    "use strict";

    // Filters apply as soon as they change. Typing waits for Enter or the button.
    document.querySelectorAll("form[data-ia-auto]").forEach((form) => {
        form.addEventListener("change", (ev) => { if (ev.target.type !== "text") { form.requestSubmit(); } });
    });

    // A wide table that scrolls sideways can be reached and moved with the keyboard.
    const wide = () => document.querySelectorAll(".ia-scroll, .ia-run").forEach((box) => {
        if (box.scrollWidth > box.clientWidth + 1) { box.tabIndex = 0; } else { box.removeAttribute("tabindex"); }
    });
    window.addEventListener("resize", wide);
    wide();

    // Ask before anything that is hard to undo.
    document.addEventListener("click", (ev) => {
        const button = ev.target.closest("[data-ia-confirm]");
        if (button && !window.confirm(button.dataset.iaConfirm)) { ev.preventDefault(); }
    });

    // Copy a link.
    document.querySelectorAll("[data-ia-copy]").forEach((button) => {
        const label = button.textContent;
        button.addEventListener("click", async () => {
            const field = document.getElementById(button.dataset.iaCopy);
            field.select();
            try { await navigator.clipboard.writeText(field.value); } catch { document.execCommand("copy"); }
            button.textContent = "Copied";
            setTimeout(() => { button.textContent = label; }, 1800);
        });
    });

    // Tick everyone, and add up the ticked payments.
    document.querySelectorAll("[data-ia-all]").forEach((all) => {
        const form = all.closest("form");
        const boxes = Array.from(form.querySelectorAll(`input[name="${all.dataset.iaAll}"]:not(:disabled)`));
        const sum = form.querySelector("[data-ia-sum]");
        const idle = sum && sum.textContent;
        function refresh() {
            const ticked = boxes.filter((b) => b.checked);
            all.checked = ticked.length > 0 && ticked.length === boxes.length;
            all.indeterminate = ticked.length > 0 && ticked.length < boxes.length;
            if (sum) {
                const total = ticked.reduce((t, b) => t + Number(b.dataset.amount || 0), 0);
                sum.textContent = ticked.length
                    ? `${ticked.length} ticked, ${sum.dataset.iaSum} ${total.toLocaleString("en-MY", { minimumFractionDigits: 2 })}` : idle;
            }
        }
        all.addEventListener("change", () => { boxes.forEach((b) => { b.checked = all.checked; }); refresh(); });
        boxes.forEach((b) => b.addEventListener("change", refresh));
        window.addEventListener("pageshow", refresh);  // some may be ticked from the start
    });

    // What can be done with ticked rows shows once something is ticked.
    document.querySelectorAll("[data-ia-ticked]").forEach((bar) => {
        const form = bar.closest("form"), count = bar.querySelector("[data-ia-count]");
        const refresh = () => {
            const n = form.querySelectorAll(`input[name="${bar.dataset.iaTicked}"]:checked`).length;
            bar.hidden = !n;
            if (count) { count.textContent = `${n} ticked`; }
        };
        form.addEventListener("change", refresh);
        window.addEventListener("pageshow", refresh);  // the browser may put old ticks back
        refresh();
    });

    // A part of the page that is folded opens when a link points at it.
    const reveal = () => { const spot = location.hash.length > 1 && document.getElementById(location.hash.slice(1)), fold = spot && (spot.matches("details") ? spot : spot.querySelector(":scope > details")); if (fold) { fold.open = true; spot.scrollIntoView(); } };
    window.addEventListener("hashchange", reveal);
    reveal();

    // A way to save shows once there's something to save.
    document.querySelectorAll("[data-ia-changed]").forEach((box) => {
        box.hidden = true;
        box.closest("form").addEventListener("input", (ev) => { if (ev.target.name.startsWith(box.dataset.iaChanged)) { box.hidden = false; } });
    });

    // Show the chosen file's name.
    document.querySelectorAll("[data-ia-file]").forEach((input) => {
        const text = input.closest("label").querySelector(".kp-drop-main");
        input.addEventListener("change", () => { if (input.files[0]) { text.textContent = input.files[0].name; } });
    });

    // Typed changes on a sheet are not lost by accident.
    document.querySelectorAll("form[action$='/sheet']").forEach((form) => {
        let dirty = false;
        form.addEventListener("input", () => { dirty = true; });
        form.addEventListener("submit", () => { dirty = false; });
        window.addEventListener("beforeunload", (ev) => { if (dirty) { ev.preventDefault(); } });
    });

    // Jump to anything: Ctrl or Cmd + K.
    const palette = document.getElementById("ia-palette");
    if (palette && palette.showModal) {
        const box = palette.querySelector("input"), list = palette.querySelector("ul");
        const pages = Array.from(document.querySelectorAll(".ia-nav a, .ia-me a")).map((a) => ({
            title: (a.querySelector("span") || a).textContent.trim(), note: "Page", url: a.getAttribute("href") }));
        pages.splice(1, 0, { title: "New campaign", note: "Create", url: "/app/campaigns/new" }, { title: "Add creators", note: "Create", url: "/app/creators/add" });
        let at = 0, timer, ticket = 0;
        function draw(rows) {
            at = 0;
            list.replaceChildren(...rows.map((row, i) => {
                const li = document.createElement("li"), a = document.createElement("a");
                const strong = document.createElement("strong"), small = document.createElement("small");
                li.setAttribute("role", "option"); li.setAttribute("aria-selected", i === 0);
                a.href = row.url; strong.textContent = row.title; small.textContent = row.note;
                a.append(strong, small); li.append(a); return li;
            }));
            if (!rows.length) { const p = document.createElement("p"); p.textContent = "Nothing by that name."; list.append(p); }
        }
        function move(by) {
            const rows = list.querySelectorAll("li");
            if (!rows.length) { return; }
            rows[at].setAttribute("aria-selected", "false");
            at = (at + by + rows.length) % rows.length;
            rows[at].setAttribute("aria-selected", "true"); rows[at].scrollIntoView({ block: "nearest" });
        }
        const open = () => { box.value = ""; draw(pages); palette.showModal(); box.focus(); };
        document.querySelectorAll("[data-ia-jump]").forEach((b) => b.addEventListener("click", open));
        document.addEventListener("keydown", (ev) => {
            if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); palette.open ? palette.close() : open(); }
        });
        palette.addEventListener("click", (ev) => { if (ev.target === palette) { palette.close(); } });
        box.addEventListener("keydown", (ev) => {
            if (ev.key === "ArrowDown") { ev.preventDefault(); move(1); } else if (ev.key === "ArrowUp") { ev.preventDefault(); move(-1); }
            else if (ev.key === "Enter") { ev.preventDefault(); const a = list.querySelector("li[aria-selected=true] a"); if (a) { a.click(); } }
        });
        box.addEventListener("input", () => {
            const q = box.value.trim().toLowerCase(), near = pages.filter((p) => p.title.toLowerCase().includes(q));
            clearTimeout(timer);
            if (q.length < 2) { draw(near); return; }
            timer = setTimeout(async () => {
                const mine = ++ticket;
                try {
                    const found = await (await fetch(`/app/search?q=${encodeURIComponent(q)}`)).json();
                    if (mine === ticket) { draw(near.concat(found)); }
                } catch { draw(near); }
            }, 140);
        });
    }

    // A campaign calendar wider than the screen opens where something happens: at its first stage, or at today once it has begun.
    document.querySelectorAll(".kc-scroll:not([id])").forEach((box) => {
        const bars = Array.from(box.querySelectorAll(".kc-bar"), (bar) => bar.offsetLeft), now = box.querySelector(".kc-now"), who = box.querySelector(".kc-who");
        if (!bars.length || !who) { return; }
        const spot = Math.max(Math.min(...bars), now ? now.offsetLeft : 0);
        if (spot > (box.clientWidth - who.offsetWidth) * 0.6) { box.scrollLeft = spot - 24; }
    });
})();
