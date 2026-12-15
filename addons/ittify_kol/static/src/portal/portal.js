// KOL portal: small, dependency-free helpers. Everything works without them; they only make it nicer.
(function () {
    "use strict";

    const HOSTS = {
        instagram: ["instagram.com"], tiktok: ["tiktok.com"], youtube: ["youtube.com", "youtu.be"],
        facebook: ["facebook.com", "fb.watch"], xhs: ["xiaohongshu.com", "xhslink.com"],
    };
    const NAMES = { instagram: "Instagram", tiktok: "TikTok", youtube: "YouTube", facebook: "Facebook", xhs: "XiaoHongShu" };
    const DEFAULT_FORMAT = { instagram: "reel", tiktok: "reel", youtube: "video", facebook: "post", xhs: "note" };

    function platformOf(value) {
        let host;
        try { host = new URL(value).hostname.toLowerCase(); } catch { return null; }
        for (const [platform, hosts] of Object.entries(HOSTS)) {
            if (hosts.some((h) => host === h || host.endsWith("." + h))) { return platform; }
        }
        return null;
    }

    // Post link: recognise the platform as soon as the link is pasted, and pick the usual post type.
    document.querySelectorAll("[data-kp-link]").forEach((form) => {
        const input = form.querySelector("input[name=url]");
        const select = form.querySelector("select[name=content_format]");
        const hint = form.querySelector("[data-kp-link-hint]");
        const original = hint ? hint.textContent : "";
        input.addEventListener("input", () => {
            const platform = platformOf(input.value.trim());
            if (platform) {
                if (hint) { hint.textContent = NAMES[platform] + " ✓"; }
                if (select && !select.dataset.touched) { select.value = DEFAULT_FORMAT[platform]; }
            } else if (hint) {
                hint.textContent = original;
            }
        });
        if (select) { select.addEventListener("change", () => { select.dataset.touched = "1"; }); }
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
