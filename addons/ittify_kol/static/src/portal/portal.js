// KOL portal: small, dependency-free helpers. Everything works without them; they only make it nicer.
(function () {
    "use strict";

    // Post link: say which platform it is as soon as a link is pasted, even with the app's own words around it.
    const SITES = [["Instagram", /instagram\.com|instagr\.am/i], ["TikTok", /tiktok\.com/i], ["YouTube", /youtube\.com|youtu\.be/i], ["Facebook", /facebook\.com|fb\.watch|fb\.com/i],
        ["XiaoHongShu", /xiaohongshu\.com|xhslink\.com|rednote\.com/i]];
    document.querySelectorAll("[data-kp-link]").forEach((form) => {
        const input = form.querySelector("input[name=url]"), hint = form.querySelector("[data-kp-link-hint]");
        if (!input || !hint) { return; }
        const original = hint.textContent;
        input.addEventListener("input", () => {
            const site = SITES.find(([, test]) => test.test(input.value));
            hint.textContent = site ? `${site[0]} ✓` : original;
        });
    });

    // A deal with several parts: the price follows the one that's picked, until somebody types their own.
    const asked = document.getElementById("d-price");
    if (asked) {
        const start = asked.value;
        let typed = false;
        asked.addEventListener("input", () => { typed = asked.value !== start; });
        document.querySelectorAll("input[name=group][data-price]").forEach((way) => way.addEventListener("change", () => { if (!typed) { asked.value = way.dataset.price; } }));
    }

    // A part of the page that is folded opens when a link points at it.
    const open = () => { const spot = location.hash.length > 1 && document.getElementById(location.hash.slice(1)); if (spot && spot.tagName === "DETAILS") { spot.open = true; } };
    window.addEventListener("hashchange", open);
    open();

    // A way to save shows once there's something to save.
    document.querySelectorAll("[data-kp-changed]").forEach((button) => { button.hidden = true; button.form.addEventListener("input", () => { button.hidden = false; }); });

    // Printing needs a script, so its button only shows with one.
    document.querySelectorAll("[data-print]").forEach((button) => { button.hidden = false; button.addEventListener("click", () => print()); });

    // Screenshot upload: previews, limits checked before sending, drag and drop.
    document.querySelectorAll("[data-kp-upload]").forEach((form) => {
        const input = form.querySelector("input[type=file]");
        const drop = form.querySelector(".kp-drop");
        const thumbs = form.querySelector("[data-kp-thumbs]");
        const error = form.querySelector("[data-kp-upload-error]");
        const button = form.querySelector("button[type=submit]");
        const maxFiles = Number(form.dataset.maxFiles || 10);
        const maxBytes = Number(form.dataset.maxMb || 15) * 1024 * 1024, maxTotal = Number(form.dataset.maxTotal || 150) * 1024 * 1024;
        const label = button.textContent, tooBig = form.querySelector("[data-kp-too-big]").textContent, mb = (size) => `${Math.ceil(size / 1048576)} MB`;

        function fail(message) {
            error.textContent = message;
            error.hidden = !message;
        }

        function render() {
            thumbs.replaceChildren();
            let files = Array.from(input.files || []), problem = "";
            const big = files.find((file) => file.size > maxBytes), all = files.reduce((sum, file) => sum + file.size, 0);
            if (files.length > maxFiles) { problem = `${files.length} / ${maxFiles}`; }
            if (big) { problem = `${big.name}: ${mb(big.size)}. ${tooBig}`; } else if (all > maxTotal) { problem = `${mb(all)}. ${tooBig}`; }
            if (problem) { input.value = ""; files = []; }  // so that a link can go in its place
            files.forEach((file) => {
                const figure = document.createElement("figure");
                if (file.type.startsWith("image/")) {
                    const img = document.createElement("img");
                    img.src = URL.createObjectURL(file);
                    img.alt = "";
                    img.onload = () => URL.revokeObjectURL(img.src);
                    figure.append(img);
                } else {
                    const box = document.createElement("div");
                    box.className = "kp-thumb-video";
                    box.textContent = "▶";
                    figure.append(box);
                }
                const caption = document.createElement("figcaption");
                caption.textContent = file.name;
                figure.append(caption);
                thumbs.append(figure);
            });
            fail(problem);
            if (files.length) { button.textContent = `${label} (${files.length})`; } else { button.textContent = label; }
        }

        input.addEventListener("change", render);
        ["dragenter", "dragover"].forEach((name) => drop.addEventListener(name, (ev) => { ev.preventDefault(); drop.classList.add("is-over"); }));
        ["dragleave", "drop"].forEach((name) => drop.addEventListener(name, () => drop.classList.remove("is-over")));
        form.addEventListener("submit", () => { button.disabled = true; button.textContent = "…"; });
    });

    // Copy a script. Without this script the button isn't there: the words can be marked by hand.
    const copies = () => document.querySelectorAll("[data-kx-copy][hidden]").forEach((button) => {
        const label = button.textContent;
        button.hidden = false;
        button.addEventListener("click", async () => {
            const field = document.getElementById(button.dataset.kxCopy);
            try { await navigator.clipboard.writeText(field.value); } catch (_no) { field.closest("details").open = true; field.select(); document.execCommand("copy"); }
            button.textContent = button.dataset.kxDone;
            setTimeout(() => { button.textContent = label; }, 1800);
        });
    });
    copies();

    // An answer that's being looked up, or a script that's being written, appears by itself.
    const soon = document.querySelector("[data-kx-soon]");
    if (soon) {
        let left = 25;
        const look = async () => {
            if (!left--) { return; }
            try {
                const page = new DOMParser().parseFromString(await (await fetch(location.pathname, { credentials: "same-origin" })).text(), "text/html"), fresh = page.getElementById(soon.id);
                if (fresh && !fresh.dataset.kxSoon) { document.getElementById(soon.id).replaceWith(fresh); copies(); return; }
            } catch (_gone) { /* no connection: the next look may do better */ }
            setTimeout(look, 3000);
        };
        setTimeout(look, 3000);
    }
})();
