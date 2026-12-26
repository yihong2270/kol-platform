// A creator's own page: hand out its link. A phone opens its own list of apps for that, anything else copies it. Without this script the link stands there to be marked by hand.
document.querySelectorAll("[data-ko-share]").forEach((button) => {
    const field = document.getElementById(button.dataset.koShare), link = { url: field.value }, passes = Boolean(navigator.share && matchMedia("(pointer: coarse)").matches && (!navigator.canShare || navigator.canShare(link)));
    if (!passes) { button.textContent = button.dataset.koCopy; }
    button.hidden = false;
    field.addEventListener("focus", () => field.select());
    button.addEventListener("click", async () => {
        if (passes) {
            try { await navigator.share(link); return; } catch (no) { if (no.name === "AbortError") { return; } }  // closed again without choosing anybody
        }
        try { await navigator.clipboard.writeText(field.value); } catch (_no) { field.focus(); field.select(); document.execCommand("copy"); }
        const label = button.textContent;
        button.textContent = button.dataset.koDone;
        setTimeout(() => { button.textContent = label; }, 1800);
    });
});
