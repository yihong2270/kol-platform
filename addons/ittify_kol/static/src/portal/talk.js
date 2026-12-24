// A conversation that's open: new messages appear by themselves while someone looks at it. Without this they appear when the page is opened again.
(function () {
    "use strict";
    const list = document.getElementById("talk"), here = list && list.dataset.kxTalk;
    if (!here) { return; }
    const last = () => document.getElementById("last");
    const low = () => innerHeight + scrollY > document.documentElement.scrollHeight - 400;

    const look = async () => {
        if (document.visibilityState !== "visible") { return; }
        try {
            const said = await fetch(`${here}?since=${list.dataset.last || 0}`, { credentials: "same-origin" });
            if (!said.ok || !(await said.json()).new) { return; }
            const page = new DOMParser().parseFromString(await (await fetch(here, { credentials: "same-origin" })).text(), "text/html"), fresh = page.getElementById("talk");
            if (!fresh) { return; }
            const follow = low();
            list.replaceChildren(...fresh.children); list.dataset.last = fresh.dataset.last || 0;
            if (follow && last()) { last().scrollIntoView({ block: "center" }); }
        } catch (_gone) { /* no connection: the next look may do better */ }
    };
    setInterval(look, 15000);
    document.addEventListener("visibilitychange", look);
    if (last() && !location.hash) { last().scrollIntoView({ block: "center" }); }
})();
