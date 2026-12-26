// Client report and a creator's page: the "Save as PDF" button. Pictures further down only load once somebody gets there, and paper has all of them: they start as soon as a hand is near the button.
const later = [...document.querySelectorAll("img[loading=lazy]")], load = () => later.forEach((picture) => { picture.loading = "eager"; });
document.querySelectorAll("[data-print]").forEach((button) => {
    ["pointerenter", "touchstart", "focus"].forEach((when) => button.addEventListener(when, load, { once: true, passive: true }));
    button.addEventListener("click", async () => {
        load();
        if (later.some((picture) => !picture.complete)) {
            await Promise.race([Promise.allSettled(later.map((picture) => picture.decode())), new Promise((done) => setTimeout(done, 3000))]);
        }
        window.print();
    });
});
// What is folded away is on paper too.
const fold = document.querySelector(".kv-more");
let shut = false;
window.addEventListener("beforeprint", () => { load(); shut = Boolean(fold && !fold.open); if (shut) fold.open = true; });
window.addEventListener("afterprint", () => { if (shut) fold.open = false; });

// A picture on a creator's page that doesn't come: then the words below it are what there is to see. Who it is stands next to their photo.
const without = (picture) => picture.closest?.(".kv-pic, .kv-face") && picture.remove();
document.addEventListener("error", (event) => without(event.target), true);
document.querySelectorAll(".kv-pic img:not([loading]), .kv-face img").forEach((picture) => picture.complete && !picture.naturalWidth && without(picture));

// On a phone the price and the main button of a creator's page stay in view, until the real button is.
document.querySelectorAll(".kb-paybar").forEach((bar) => {
    const real = document.querySelector(bar.dataset.for);
    if (real && window.IntersectionObserver) { new IntersectionObserver(([it]) => bar.classList.toggle("is-away", it.isIntersecting), { threshold: .15 }).observe(real); }
});

// The page where a client picks its creators: how many are ticked, and what they cost together.
const pick = document.getElementById("kr-pick");
if (pick) {
    const ticks = [...document.querySelectorAll("input[form=kr-pick]")], [count, total] = ["count", "total"].map((what) => pick.querySelector(`[data-kr-${what}]`));
    const number = (text) => Number(text.replace(/[^\d.]/g, "")) || 0, sum = () => ticks.reduce((all, t) => all + (t.checked ? Number(t.dataset.cost) : 0), 0);
    const fixed = [number(count.textContent) - ticks.filter((t) => t.checked).length, number(total.textContent) - sum()];  // those the team booked already
    const show = () => {
        count.textContent = fixed[0] + ticks.filter((t) => t.checked).length;
        total.textContent = `${pick.dataset.symbol} ${Math.round(fixed[1] + sum()).toLocaleString("en-MY")}`;
    };
    // Looking at somebody's page in between loses nothing: what was ticked and typed waits in this tab until it's sent. Who has another price or other work by then is asked anew.
    const place = `answer ${location.pathname}`, typed = [...pick.querySelectorAll("textarea, input:not([type=hidden])")], about = (t) => `${t.dataset.cost} ${t.dataset.work}`;
    const keep = () => { try { sessionStorage.setItem(place, JSON.stringify([ticks.map((t) => [t.value, about(t), t.checked]), typed.map((f) => [f.name, f.value])])); } catch { /* a browser that keeps nothing */ } };
    try {
        const [had, wrote] = JSON.parse(sessionStorage.getItem(place)) || [[], []];
        had.forEach(([key, what, on]) => ticks.filter((t) => t.value === key && about(t) === what).forEach((t) => { t.checked = on; }));
        wrote.forEach(([name, value]) => typed.filter((f) => f.name === name).forEach((f) => { f.value = value; }));
    } catch { /* the same */ }
    // "Tick Aisyah" on her own page: the server has ticked her, and what was kept above knew nothing of it yet. Said once, so taking it back again stays that way.
    const pressed = new URLSearchParams(location.search).get("tick"), now = pressed && document.getElementById(pressed)?.querySelector("input[form=kr-pick]");
    if (now) {
        now.checked = true;
        keep();
        history.replaceState(null, "", location.pathname + location.hash);
    }
    ticks.forEach((t) => t.addEventListener("change", () => { show(); keep(); }));
    pick.addEventListener("input", keep);
    pick.addEventListener("submit", () => { try { sessionStorage.removeItem(place); } catch { /* the same */ } });
    show();
}
