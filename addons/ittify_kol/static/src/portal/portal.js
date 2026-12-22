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

    // Screenshot upload: previews, limits checked before sending, drag and drop.
    document.querySelectorAll("[data-kp-upload]").forEach((form) => {
        const input = form.querySelector("input[type=file]");
        const drop = form.querySelector(".kp-drop");
        const thumbs = form.querySelector("[data-kp-thumbs]");
        const error = form.querySelector("[data-kp-upload-error]");
        const button = form.querySelector("button[type=submit]");
        const maxFiles = Number(form.dataset.maxFiles || 10);
        const maxBytes = Number(form.dataset.maxMb || 15) * 1024 * 1024;
        const label = button.textContent;

        function fail(message) {
            error.textContent = message;
            error.hidden = !message;
        }

        function render() {
            thumbs.replaceChildren();
            const files = Array.from(input.files || []);
            let problem = "";
            if (files.length > maxFiles) { problem = `${files.length} / ${maxFiles}`; }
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
                if (file.size > maxBytes) { problem = `${file.name}: ${(file.size / 1048576).toFixed(0)} MB`; }
            });
            fail(problem);
            button.disabled = Boolean(problem);
            if (files.length) { button.textContent = `${label} (${files.length})`; } else { button.textContent = label; }
        }

        input.addEventListener("change", render);
        ["dragenter", "dragover"].forEach((name) => drop.addEventListener(name, (ev) => { ev.preventDefault(); drop.classList.add("is-over"); }));
        ["dragleave", "drop"].forEach((name) => drop.addEventListener(name, () => drop.classList.remove("is-over")));
        form.addEventListener("submit", () => { button.disabled = true; button.textContent = "…"; });
    });
})();
