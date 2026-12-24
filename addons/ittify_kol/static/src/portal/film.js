// The engine of the two front pages, /brand and /creator. Each is a film with the scroll as its clock: an act says what stands where after how many screens of scrolling, and the
// browser draws what lies between. What happens is in landing.js and creators.js. Without scripts, or for people who ask for less motion, the same pages stand still as posters
// (first half of landing.scss).
window.kolFilm = (function () {
    "use strict";
    const film = document.querySelector("[data-lp-film]"), body = document.body;
    const one = (sel, root = document) => root.querySelector(sel), all = (sel, root = document) => Array.from(root.querySelectorAll(sel));
    const mix = (a, b, t) => a + (b - a) * t, held = (x, low = 0, high = 1) => Math.max(low, Math.min(high, x));
    const GO = "cubic-bezier(.16, 1, .3, 1)", LAND = "cubic-bezier(.3, 1.35, .5, 1)", FALL = "cubic-bezier(.55, 0, .9, .5)", TURN = "cubic-bezier(.65, 0, .3, 1)", EVEN = "linear";
    const soft = (t) => t * t * t * (t * (t * 6 - 15) + 10);  // a camera that starts and stops gently
    const acts = [], page = {};

    /** Where an element stands inside `root`, whatever is moving it right now. */
    function spot(el, root) {
        const box = { x: 0, y: 0, w: el.offsetWidth, h: el.offsetHeight };
        for (let at = el; at && at !== root; at = at.offsetParent) { box.x += at.offsetLeft; box.y += at.offsetTop; }
        return box;
    }
    const middle = (box) => [box.x + box.w / 2, box.y + box.h / 2];
    const between = (a, b, t) => ({ x: mix(a.x, b.x, t), y: mix(a.y, b.y, t), w: mix(a.w, b.w, t), h: mix(a.h, b.h, t) });

    // ------------------------------------------------------------ acts

    class Act {
        /** `from`: when it starts, in screens. 0 is the moment its track reaches the top, -1 the moment it comes into view. `play(act, set, size)` says what happens. */
        constructor(track, from, play) { Object.assign(this, { track, from, play, runs: [], each: [] }); if (track) { acts.push(this); } }

        lay() {
            this.runs.forEach((run) => run.cancel());
            this.runs = []; this.each = []; this.was = null;
            const set = one(".lp-set", this.track);
            this.top = this.track.getBoundingClientRect().top + scrollY;
            this.to = (this.track.offsetHeight - (set ? set.offsetHeight : 0)) / F.high;
            this.play(this, set || this.track, F);
        }

        /** What `prop` of an element is over the whole act: [when, value, how it gets there]... */
        move(el, prop, ...stops) {
            const at = (when) => held((when - this.from) / (this.to - this.from));
            const frames = stops.map(([when, value], i) => ({ offset: at(when), [prop]: value, easing: (stops[i + 1] || [])[2] || GO }));
            if (frames[0].offset > 0) { frames.unshift({ ...frames[0], offset: 0, easing: EVEN }); }
            if (frames[frames.length - 1].offset < 1) { frames.push({ ...frames[frames.length - 1], offset: 1 }); }
            const run = el.animate(frames, { duration: 1000, fill: "both" });
            run.pause();
            this.runs.push(run);
        }

        /** A class for as long as the act is between two moments. */
        while(el, name, start, end = Infinity) { this.each.push((t) => el.classList.toggle(name, t >= start && t < end)); }

        /** Seen only between two moments. */
        show(el, start, end = Infinity) { this.each.push((t) => { el.style.visibility = t > start && t < end ? "visible" : "hidden"; }); }

        /** The words of a heading rise out of their line one by one, and leave the same way. Before and after, a screen reader still finds them. */
        say(box, start, end) {
            const words = all(".lp-word > span", box), under = all("p, a, small", box).filter((el) => !el.closest(".lp-word"));
            this.each.push((t) => { box.style.opacity = t >= start && (!end || t < end + .5) ? "" : "0"; });
            words.forEach((word, i) => this.move(word, "translate", [start + i * .05, "0 125%"], [start + .3 + i * .05, "0 0"], ...(end ? [[end + i * .03, "0 0"], [end + .2 + i * .03, "0 -125%", FALL]] : [])));
            under.forEach((el, i) => {
                this.move(el, "translate", [start + .14 + i * .07, "0 40px"], [start + .44 + i * .07, "0 0"], ...(end ? [[end, "0 0"], [end + .2, "0 -40px", FALL]] : []));
                this.move(el, "opacity", [start + .14 + i * .07, 0], [start + .34 + i * .07, 1, EVEN], ...(end ? [[end, 1], [end + .16, 0, EVEN]] : []));
            });
        }

        seek(y) {
            const t = held((y - this.top) / F.high, this.from, this.to);
            if (t === this.was) { return; }
            this.was = t;
            const now = (t - this.from) / (this.to - this.from) * 1000;
            this.runs.forEach((run) => { run.currentTime = now; });
            this.each.forEach((tell) => tell(t));
        }
    }

    /** How both films begin: the big post in the pile grows until it is the whole screen. The rest of the pile is pushed along, and Nine rides up on its edge. A page can let the
        camera go on from there: it adds to `stops`, then calls play(). `edge` is the frame around the picture, in pixels of the screen, when there is one. */
    function open(act, set, edge = 0) {
        const { wide, high } = F, hero = one(".lp-hero"), cam = one(".lp-cam", set), scene = one(".lp-poster", cam), star = one(".lp-star", scene), bezel = one(".lp-bezel", cam), stage = one(".lp-top", hero), nine = one(".nine", hero);
        const whole = { x: 0, y: 0, w: wide, h: set.offsetHeight }, seat = spot(star, set), tile = spot(one(".lp-card", hero), hero), rim = .6, steps = 18;
        tile.y += high - hero.offsetHeight;  // the first screen holds still with its last line at the bottom of the window
        const [sx, sy] = middle(seat), [tx, ty] = middle(tile);

        /** The scene as a camera sees it: `box` is where its star stands, `seen` how much of the world shows, `turn` how far the camera leans. */
        const shot = (box, seen, round, turn) => {
            const zoom = box.w / seat.w, [x, y] = middle(box), left = sx + (seen.x - x) / zoom, top = sy + (seen.y - y) / zoom, right = whole.w - left - seen.w / zoom, bottom = whole.h - top - seen.h / zoom;
            const cut = (grow, dx, dy, r) => `inset(${[top - grow + dy, right - grow + dx, bottom - grow + dy, left - grow + dx].map((n) => `${n.toFixed(2)}px`).join(" ")} round ${(r / zoom).toFixed(2)}px)`;
            return { translate: `${(x - sx).toFixed(2)}px ${(y - sy).toFixed(2)}px`, scale: zoom.toFixed(4), rotate: `${turn.toFixed(2)}deg`, scene: cut(0, 0, 0, round), bezel: cut(edge / zoom, whole.w * rim, whole.h * rim, round * 1.16) };
        };
        const stops = { translate: [], scale: [], rotate: [], scene: [], bezel: [], pushMove: [], pushScale: [], ride: [] };
        for (let i = 0; i <= steps; i++) {
            const t = soft(i / steps), when = i / steps * .95, box = between(tile, seat, t), seen = between(tile, whole, t), view = shot(box, seen, mix(14, 0, t), 0), push = box.w / tile.w, [x, y] = middle(box);
            Object.keys(view).forEach((key) => stops[key].push([when, view[key], EVEN]));
            stops.pushMove.push([when, `${(x - tx).toFixed(2)}px ${(y - ty).toFixed(2)}px`, EVEN]); stops.pushScale.push([when, push.toFixed(4), EVEN]);
            stops.ride.push([when, `0 ${((seen.y - box.y) / push).toFixed(2)}px`, EVEN]);
        }
        const play = () => {
            cam.style.transformOrigin = `${sx}px ${sy}px`; stage.style.transformOrigin = `${tx}px ${ty - (high - hero.offsetHeight)}px`;
            act.move(cam, "translate", ...stops.translate); act.move(cam, "scale", ...stops.scale); act.move(cam, "rotate", ...stops.rotate);
            act.move(scene, "clipPath", ...stops.scene); if (bezel) { act.move(bezel, "clipPath", ...stops.bezel); }
            act.move(stage, "translate", ...stops.pushMove); act.move(stage, "scale", ...stops.pushScale); act.move(nine, "translate", ...stops.ride);
            act.show(cam, .004);
            act.each.push((t) => { hero.style.opacity = t < .97 ? "" : "0"; hero.style.pointerEvents = t < .3 ? "" : "none"; body.classList.toggle("is-under", t > .3); });
        };
        return { cam, scene, star, bezel, whole, seat, shot, stops, steps, play };
    }

    /** How both end: the questions slide in, posts fall into stairs, and Nine comes from the left in one leap and sits down on the top step. */
    function close() {
        new Act(one(".lp-faq"), -1, (act, faq) => all("details", faq).forEach((ask, i) => act.move(ask, "translate", [-1 + i * .05, "0 90px"], [-.6 + i * .05, "0 0", GO])));
        new Act(one(".lp-end"), -1, (act, set, { wide, high }) => {
            const cat = one(".lp-leap", set), stairs = one(".lp-stairs", set), nine = one(".nine", stairs), LEAP = [.06, .52], box = spot(cat, set);
            all("h2 > span", set).forEach((line, i) => {
                act.move(line, "translate", [-.8, `${i ? 46 : -46}vw 0`], [-.06, "0 0", GO]);
                all(".lp-word > span", line).forEach((word, k) => act.move(word, "fontStretch", [-.6, "75%"], [.1 + (i + k) * .06, "100%", GO]));
            });
            act.move(one(".kp-btn", set), "scale", [-.2, 0], [.06, 1, LAND]);
            all("img", stairs).forEach((post, i) => {
                const start = -.74 + i * .1;
                act.move(post, "translate", [start, `0 ${-high * 1.2}px`], [start + .36, "0 0", FALL], [start + .42, "0 -4%", GO], [start + .48, "0 0", FALL]);
                act.move(post, "rotate", [start, `${i % 2 ? 12 : -9}deg`], [start + .36, "0deg", EVEN]);
            });
            const seat = spot(nine.parentElement, set), goal = [seat.x + seat.w / 2 - box.w / 2, seat.y - box.h * .84], from = [-box.w * 1.3, high * (wide > high ? .52 : .72)], path = [], lean = [], steps = 16;
            const door = spot(one(".kp-btn", set), set), roof = wide > high ? -box.h : Math.min(goal[1], door.y + door.h + 10);  // on a phone he passes under the button
            for (let i = 0; i <= steps; i++) {
                const t = i / steps, when = mix(LEAP[0], LEAP[1], t), top = Math.max(roof, Math.min(goal[1], from[1]) - high * .1), y = (1 - t) ** 2 * from[1] + 2 * t * (1 - t) * (2 * top - (from[1] + goal[1]) / 2) + t * t * goal[1];
                path.push([when, `${mix(from[0], goal[0], t).toFixed(1)}px ${Math.max(roof, y).toFixed(1)}px`, EVEN]);
                lean.push([when, `${mix(-24, 20, t).toFixed(1)}deg`, EVEN]);
            }
            act.move(cat, "translate", ...path); act.move(cat, "rotate", ...lean);
            act.move(nine, "scale", [LEAP[1], "1.16 .72"], [LEAP[1] + .1, ".95 1.07", GO], [LEAP[1] + .19, "1 1", TURN]);
            act.each.push((t) => { cat.style.visibility = t > LEAP[0] && t < LEAP[1] ? "visible" : "hidden"; nine.style.visibility = t >= LEAP[1] ? "visible" : "hidden"; });
            act.while(body, "is-end", -.3);
        });
        new Act(one(".lp-sign"), -1, (act, sign) => act.move(one("img", sign), "translate", [-1, "0 62%"], [-1 + sign.offsetHeight / F.high, "0 0", EVEN]));
    }

    // ------------------------------------------------------------ the clock

    let seen = 0, last = 0, awake = false, was = 0, down = true;
    function tick(now) {
        const target = scrollY, step = Math.min(64, now - last || 16);
        last = now;
        seen = Math.abs(target - seen) > F.high * 1.5 ? target : target + (seen - target) * Math.exp(-step / 85);  // a mouse wheel moves in steps, the film doesn't
        awake = Math.abs(target - seen) > .25;
        if (!awake) { seen = target; }
        acts.forEach((act) => act.seek(seen));
        head(target);
        if (awake) { requestAnimationFrame(tick); }
    }
    const wake = () => { if (!awake) { awake = true; last = performance.now(); requestAnimationFrame(tick); } };

    /** The header stays while a screen holds still. Over parts that scroll by it leaves, and comes back on its own ground as soon as somebody scrolls up. */
    const theme = one("meta[name=theme-color]");
    function head(y) {
        if (Math.abs(y - was) > 2) { down = y > was; was = y; }
        const ends = (act) => act.top + act.to * F.high, [take, , stage] = acts, end = acts[acts.length - 2], t = (y - take.top) / F.high;
        const flow = y > ends(stage) + 2 && y < end.top - 2, tail = ends(stage) + F.high - y > 40, final = end.top - y < 40;
        body.classList.toggle("is-away", page.away(t) || (flow && down) || y > ends(end) + 8);
        body.classList.toggle("is-solid", flow); body.classList.toggle("is-tail", tail); body.classList.toggle("is-final", final);
        if (page.night) { body.classList.toggle("is-night", page.night(y, tail)); }
        const ground = page.ground(t, y, tail, final);
        if (theme.content !== ground) { theme.content = ground; }
    }

    const probe = document.createElement("i");
    probe.style.cssText = "position:absolute;top:0;width:0;height:100svh;visibility:hidden";
    function lay() {
        body.append(probe); F.high = probe.offsetHeight; probe.remove();
        F.wide = document.documentElement.clientWidth;
        film.style.setProperty("--hold", `${F.high - one(".lp-hero").offsetHeight}px`);
        acts.forEach((act) => act.lay());
        seen = scrollY;
        acts.forEach((act) => act.seek(seen));
        head(seen);
    }

    /** Start. `away(t)`: when the header makes room. `ground(t, y, tail, final)`: the colour behind it, for the bars of a phone. `night(y, tail)`: when that is ink. `tail`: the last act is
        still on the screen, `final`: the last call is. */
    function roll(said) {
        Object.assign(page, said);
        const hero = one(".lp-hero");
        all(".lp-act .lp-say h2, .lp-own h2, .lp-end h2").flatMap((title) => (title.children.length ? Array.from(title.children) : [title])).forEach((title) => {
            title.replaceChildren(...title.textContent.trim().match(/[\s\u200b]+|[^\s\u200b]+/g).map((word) => {  // Chinese has no spaces: its translation says with a space of no width where a line may end
                if (/^[\s\u200b]/.test(word)) { return word.includes("\u200b") ? "\u200b" : " "; }
                const line = document.createElement("span"), inner = document.createElement("span");
                line.className = "lp-word"; inner.textContent = word; line.append(inner);
                return line;
            }));
        });
        // On paper, and for whoever turns motion off meanwhile, everything stands still again.
        const still = () => {
            body.classList.remove("is-film", "is-away", "is-solid", "is-under", "is-night", "is-end");
            acts.forEach((act) => { act.runs.forEach((run) => run.cancel()); act.runs = []; act.each = []; });
            all(".lp-film [style*=visibility], .lp-end [style*=visibility]").forEach((el) => { el.style.visibility = ""; }); all(".lp-say").forEach((el) => { el.style.opacity = ""; }); hero.style.opacity = hero.style.pointerEvents = "";
        };
        const start = () => { if (innerHeight < 480) { still(); } else { body.classList.add("is-film"); lay(); } };  // a phone on its side is too low for a stage
        start();
        addEventListener("beforeprint", still); addEventListener("afterprint", start);
        matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", (ev) => { if (ev.matches) { location.reload(); } });
        addEventListener("scroll", () => { if (body.classList.contains("is-film")) { wake(); } }, { passive: true });
        let size = `${F.wide}`, wait = 0;
        addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { const now = `${document.documentElement.clientWidth}`; if (now !== size || Math.abs(innerHeight - F.high) > 160) { size = now; start(); } }, 120); });  // a phone's address bar coming and going isn't a new window
        document.fonts.ready.then(start);
        new ResizeObserver(() => { if (!body.classList.contains("is-film")) { return; } const foot = acts[acts.length - 1], top = foot.track.getBoundingClientRect().top + scrollY; if (Math.abs(top - foot.top) > 2) { lay(); } }).observe(one(".kb-main"));  // a question was opened

        document.addEventListener("click", (ev) => {  // back to the sentence at the top
            const again = ev.target.closest('a[href^="#ask-"]');
            if (!again) { return; }
            ev.preventDefault(); scrollTo({ top: 0, behavior: "instant" });
            if (body.classList.contains("is-film")) { seen = 0; acts.forEach((act) => act.seek(0)); head(0); }
            one(again.getAttribute("href")).focus({ preventScroll: true });
        });
        hero.addEventListener("focusin", () => { if (scrollY > F.high * .05) { scrollTo({ top: 0, behavior: "instant" }); } });  // the first screen lies under the film: go back to it before typing
        if (matchMedia("(hover: hover)").matches) {
            document.addEventListener("pointermove", (ev) => { film.style.setProperty("--look-x", (ev.clientX / F.wide * 2 - 1).toFixed(2)); film.style.setProperty("--look-y", (ev.clientY / F.high * 2 - 1).toFixed(2)); }, { passive: true });
            all(".lp-go .kp-btn, .lp-end .kp-btn, .lp-own .kp-btn").forEach((button) => {  // the main buttons lean towards the pointer
                button.addEventListener("pointermove", (ev) => { const box = button.getBoundingClientRect(); button.style.transform = `translate(${((ev.clientX - box.left - box.width / 2) * .14).toFixed(1)}px, ${((ev.clientY - box.top - box.height / 2) * .22).toFixed(1)}px)`; });
                button.addEventListener("pointerleave", () => { button.style.transform = ""; });
            });
        }
    }

    /** Something typed at the top changed what is shown: draw the moment we're at once more. */
    const again = () => acts.forEach((act) => { act.was = null; });
    const able = Boolean(film && film.animate && CSS.supports("translate: 0 1px") && CSS.supports("height: 1svh") && CSS.supports("overflow: clip")) && !document.querySelector(".kb-top + :not(main)");
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, switched = one(".lp-motion");
    let asked = false;  // a device that asks for less motion gets the page standing still, and one press to see it move. Many offices switch animations off for every computer.
    if (able && calm && switched) {
        try {
            asked = localStorage.getItem("kol-film") === "1";
            switched.setAttribute("aria-pressed", asked); switched.hidden = false; Array.from(switched.children).forEach((word, i) => { word.hidden = Boolean(i) !== asked; });
            switched.addEventListener("click", () => { localStorage.setItem("kol-film", asked ? "0" : "1"); scrollTo(0, 0); location.reload(); });
        } catch (err) { switched.hidden = true; }  // nowhere to remember it
    }
    const plays = able && (!calm || asked);
    const F = { plays, wide: 0, high: 0, acts, one, all, mix, held, soft, spot, middle, between, GO, LAND, FALL, TURN, EVEN, Act, open, close, roll, again };
    return F;
})();
