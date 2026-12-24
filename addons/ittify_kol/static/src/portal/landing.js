// The front page as a film: the scroll is its clock. Each act below says what stands where after how many screens of scrolling, and the browser draws what lies between.
// Without this script, or for people who ask for less motion, the same page stands still as posters (first half of landing.scss).
(function () {
    "use strict";
    const film = document.querySelector("[data-lp-film]"), body = document.body;
    const can = film && film.animate && CSS.supports("translate: 0 1px") && CSS.supports("height: 1svh") && CSS.supports("overflow: clip");
    if (!can || matchMedia("(prefers-reduced-motion: reduce)").matches || document.querySelector(".kb-top + :not(main)")) { return; }

    const one = (sel, root = document) => root.querySelector(sel), all = (sel, root = document) => Array.from(root.querySelectorAll(sel));
    const mix = (a, b, t) => a + (b - a) * t, held = (x, low = 0, high = 1) => Math.max(low, Math.min(high, x));
    const GO = "cubic-bezier(.16, 1, .3, 1)", LAND = "cubic-bezier(.3, 1.35, .5, 1)", FALL = "cubic-bezier(.55, 0, .9, .5)", TURN = "cubic-bezier(.65, 0, .3, 1)", EVEN = "linear";
    const soft = (t) => t * t * t * (t * (t * 6 - 15) + 10);  // a camera that starts and stops gently
    let wide = 0, high = 0, offer = null;

    /** Where an element stands inside `root`, whatever is moving it right now. */
    function spot(el, root) {
        const box = { x: 0, y: 0, w: el.offsetWidth, h: el.offsetHeight };
        for (let at = el; at && at !== root; at = at.offsetParent) { box.x += at.offsetLeft; box.y += at.offsetTop; }
        return box;
    }
    const middle = (box) => [box.x + box.w / 2, box.y + box.h / 2];
    const between = (a, b, t) => ({ x: mix(a.x, b.x, t), y: mix(a.y, b.y, t), w: mix(a.w, b.w, t), h: mix(a.h, b.h, t) });

    // ------------------------------------------------------------ acts

    const acts = [];
    class Act {
        /** `from`: when it starts, in screens. 0 is the moment its track reaches the top, -1 the moment it comes into view. */
        constructor(track, from, play) { Object.assign(this, { track, from, play, runs: [], each: [] }); if (track) { acts.push(this); } }

        lay() {
            this.runs.forEach((run) => run.cancel());
            this.runs = []; this.each = []; this.was = null;
            const set = one(".lp-set", this.track);
            this.top = this.track.getBoundingClientRect().top + scrollY;
            this.to = (this.track.offsetHeight - (set ? set.offsetHeight : 0)) / high;
            this.play(this, set || this.track);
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
            const t = held((y - this.top) / high, this.from, this.to);
            if (t === this.was) { return; }
            this.was = t;
            const now = (t - this.from) / (this.to - this.from) * 1000;
            this.runs.forEach((run) => { run.currentTime = now; });
            this.each.forEach((tell) => tell(t));
        }
    }

    all(".lp-act .lp-say h2, .lp-own h2, .lp-end h2 > span").forEach((title) => {
        title.replaceChildren(...title.textContent.trim().split(/\s+/).flatMap((word, i) => {
            const line = document.createElement("span"), inner = document.createElement("span");
            line.className = "lp-word"; inner.textContent = word; line.append(inner);
            return i ? [" ", line] : [line];
        }));
    });

    // ------------------------------------------------------------ 1. a post, a line-up, a phone

    const hero = one(".lp-hero"), GONE = 2.3, SHOT = [2.45, 3.35];
    const people = { priya: 2210, aisyah: 1170, mei: 910, hafiz: 650, jason: 2340 };  // the prices on the page, in the order a budget takes them

    new Act(one(".lp-take"), 0, (act, set) => {
        const cam = one(".lp-cam", set), scene = one(".is-pick", cam), bezel = one(".lp-bezel", cam), star = one(".lp-star", scene), wall = one(".lp-wall", set), stage = one(".lp-top", hero), nine = one(".nine", hero);
        const whole = { x: 0, y: 0, w: wide, h: set.offsetHeight }, seat = spot(star, set), phone = spot(wall, set), tile = spot(one(".lp-card", hero), hero), bar = one(".lp-price", scene).offsetTop;
        tile.y += high - hero.offsetHeight;  // the first screen holds still with its last line at the bottom of the window
        const [sx, sy] = middle(seat), [tx, ty] = middle(tile), rim = .6;

        /** The scene as a camera sees it: `body` is where the creator with the box stands, `seen` how much of her world shows, `turn` how far the camera leans. */
        const shot = (box, seen, round, turn) => {
            const zoom = box.w / seat.w, [x, y] = middle(box), left = sx + (seen.x - x) / zoom, top = sy + (seen.y - y) / zoom, right = whole.w - left - seen.w / zoom, bottom = whole.h - top - seen.h / zoom;
            const cut = (grow, dx, dy, r) => `inset(${[top - grow + dy, right - grow + dx, bottom - grow + dy, left - grow + dx].map((n) => `${n.toFixed(2)}px`).join(" ")} round ${(r / zoom).toFixed(2)}px)`;
            return { translate: `${(x - sx).toFixed(2)}px ${(y - sy).toFixed(2)}px`, scale: zoom.toFixed(4), rotate: `${turn.toFixed(2)}deg`, scene: cut(0, 0, 0, round), bezel: cut(phone.w * .032 / zoom, whole.w * rim, whole.h * rim, round * 1.16) };
        };
        const stops = { translate: [], scale: [], rotate: [], scene: [], bezel: [], pushMove: [], pushScale: [], ride: [] };
        const steps = 18, corner = phone.w * .11;
        for (let i = 0; i <= steps; i++) {  // in: the post in the pile grows into the whole screen
            const t = soft(i / steps), when = i / steps * .95, box = between(tile, seat, t), seen = between(tile, whole, t), view = shot(box, seen, mix(14, 0, t), 0), push = box.w / tile.w, [x, y] = middle(box);
            Object.keys(view).forEach((key) => stops[key].push([when, view[key], EVEN]));
            stops.pushMove.push([when, `${(x - tx).toFixed(2)}px ${(y - ty).toFixed(2)}px`, EVEN]); stops.pushScale.push([when, push.toFixed(4), EVEN]);
            stops.ride.push([when, `0 ${((seen.y - box.y) / push).toFixed(2)}px`, EVEN]);  // Nine rides up on its edge
        }
        for (let i = 0; i <= steps; i++) {  // out: the whole screen turns out to be a phone
            const t = soft(i / steps), when = mix(SHOT[0], SHOT[1], i / steps), view = shot(between(seat, phone, t), between(whole, phone, t), mix(0, corner, Math.min(1, t * 1.6)), -7 * t);
            Object.keys(view).forEach((key) => stops[key].push([when, view[key], EVEN]));
        }
        cam.style.transformOrigin = `${sx}px ${sy}px`; stage.style.transformOrigin = `${tx}px ${ty - (high - hero.offsetHeight)}px`;
        act.move(cam, "translate", ...stops.translate); act.move(cam, "scale", ...stops.scale); act.move(cam, "rotate", ...stops.rotate);
        act.move(scene, "clipPath", ...stops.scene); act.move(bezel, "clipPath", ...stops.bezel);
        act.move(stage, "translate", ...stops.pushMove); act.move(stage, "scale", ...stops.pushScale); act.move(nine, "translate", ...stops.ride);
        act.each.push((t) => {
            cam.style.visibility = t > .004 ? "visible" : "hidden"; hero.style.opacity = t < .97 ? "" : "0"; hero.style.pointerEvents = t < .3 ? "" : "none";
            wall.style.visibility = t > SHOT[0] ? "visible" : "hidden"; bezel.style.visibility = t > SHOT[0] ? "visible" : "hidden";
            set.classList.toggle("is-out", t > SHOT[0]); body.classList.toggle("is-under", t > .3);
        });

        // Creators stand up behind their price, and the ones the budget buys light up.
        act.say(one(".lp-say", scene), .62, GONE);
        const lift = high - bar;
        act.move(star, "translate", [.86, "0 0"], [1.16, `0 ${-lift}px`, LAND], [GONE + .08, `0 ${-lift}px`], [GONE + .3, "0 0", TURN]);
        all(".lp-one", scene).forEach((who, i) => {
            const late = Math.abs(i - 2) * .09, price = one(".lp-price", who), face = one(":scope > img", who);
            act.move(price, "translate", [.84 + late, `0 ${lift * 1.3}px`], [1.1 + late, "0 0", GO], [GONE + .1, "0 0"], [GONE + .3, `0 ${lift * 1.3}px`, FALL]);
            if (!who.classList.contains("is-priya")) { act.move(face, "translate", [.96 + late, "0 130%"], [1.36 + late, "0 0", LAND], [GONE, "0 0"], [GONE + .24, "0 130%", FALL]); }
        });
        act.each.push((t) => {
            const bought = offer ? offer.lit : ["priya", "aisyah", "mei", "hafiz"];
            Object.keys(people).forEach((name) => { const turn = bought.indexOf(name); one(`.is-${name}`, scene).classList.toggle("is-in", turn >= 0 && t > 1.5 + turn * .16 && t < GONE + .1); });
        });

        // The wall of posts it hangs in, hearts, and the days that were chosen.
        act.move(wall, "rotate", [SHOT[0], "4deg"], [SHOT[1], "-7deg", TURN]); act.move(wall, "scale", [SHOT[0], 2], [SHOT[1], 1, TURN]);
        all(":scope > div", wall).forEach((column, i) => act.move(column, "translate", [SHOT[0], `0 ${i % 2 ? -72 : -34}%`], [act.to, `0 ${i % 2 ? -30 : -66}%`, EVEN]));
        const post = one(".is-post", set), likes = one("[data-lp=likes]", scene);
        act.move(one(".lp-band", post), "translate", [SHOT[0] + .35, "0 -101%"], [SHOT[1] - .05, "0 0", TURN]);
        act.say(one(".lp-say", post), SHOT[1] - .4);
        act.while(body, "is-night", SHOT[0] + .22, act.to - .06);
        act.move(one(".lp-like", scene), "scale", [SHOT[1] - .15, 0], [SHOT[1] + .1, 1, LAND]);
        act.each.push((t) => { const n = 12400 * held((t - SHOT[1]) / .9) ** .7; likes.textContent = n < 1000 ? Math.round(n) : `${(n / 1000).toFixed(1)}K`; });
        all(".lp-days i", post).forEach((day, i) => {
            act.move(day, "scale", [SHOT[1] - .3 + i * .012, 0], [SHOT[1] - .06 + i * .012, 1, GO]);
            const shown = one("img", day);
            if (shown) { act.move(shown, "scale", [SHOT[1] + .04 + i * .034, 0], [SHOT[1] + .2 + i * .034, 1, LAND]); }
        });
        all(".lp-loved img", post).forEach((heart, i) => {
            const start = SHOT[1] - .02 + i * .085, sway = [1, -1, .4, -.6][i % 4] * phone.w * (.1 + (i * 7 % 5) * .05), size = .6 + (i * 5 % 7) * .13;
            act.move(heart, "translate", [start, "0 0"], [start + .3, `${(sway * .4).toFixed(1)}px ${(-high * .26).toFixed(1)}px`, EVEN], [start + .85, `${sway.toFixed(1)}px ${(-high * .86).toFixed(1)}px`, EVEN]);
            act.move(heart, "scale", [start, 0], [start + .12, size, LAND], [start + .62, size], [start + .85, 0, EVEN]);
            act.move(heart, "rotate", [start, "0deg"], [start + .85, `${sway > 0 ? 24 : -24}deg`, EVEN]);
        });
    });

    // ------------------------------------------------------------ 2. what it did

    const [count, launch] = all(".lp-act.is-over");
    new Act(count, -1, (act, set) => {
        const total = one("[data-lp=total]", set);
        act.move(set, "borderRadius", [-.22, "28px 28px 0 0"], [0, "0px 0px 0 0", EVEN]);
        act.say(one(".lp-say", set), -.62);
        act.move(one(".lp-total", set), "scale", [-.1, 0], [.3, 1, LAND]);
        all(".lp-bars i", set).forEach((bar, i) => {
            const post = one("img, .lp-card", bar), start = -.66 + (i * 3 % 7) * .09, tall = parseFloat(bar.style.getPropertyValue("--h")) / 100 * high * (wide > high ? .31 : .3);
            act.move(post, "translate", [start, `0 ${-high * 1.15}px`], [start + .5, "0 0", FALL], [start + .57, "0 -5%", GO], [start + .64, "0 0", FALL]);
            act.move(post, "rotate", [start, `${i % 2 ? 14 : -11}deg`], [start + .5, "0deg", EVEN]);
            act.move(bar, "translate", [.36 + i * .05, "0 0"], [.92 + i * .05, `0 ${-tall}px`, LAND]);
        });
        act.while(one(".lp-bars i:last-child", set), "is-top", 1.08);
        act.each.push((t) => { total.textContent = Math.round((offer ? offer.views : 0) * (1 - (1 - held((t - .34) / .85)) ** 3)).toLocaleString("en-MY"); });
    });

    // ------------------------------------------------------------ 3. a launch, dragged

    new Act(launch, -1, (act, set) => {
        const flat = wide > high, gantt = one(".lp-gantt", set), unit = (flat ? 1 : 2.5) * wide / 100, line = one(".lp-now", set), now = line.offsetLeft, held = one(".is-held", gantt), last = one(".is-last", gantt);
        const drag = (flat ? 11 : 5) * unit, HOLD = [.12, .92];
        // Time runs past the line of today, stands still while a paw moves a stage, and runs on until the last stage is over.
        const clock = [[-1, wide * .62], [HOLD[0], (flat ? .46 : .3) * wide - held.offsetLeft], [HOLD[1], (flat ? .46 : .3) * wide - held.offsetLeft], [act.to - .12, now - last.offsetLeft - last.offsetWidth]];
        const passes = (x) => {  // when the line of today reaches a place on the calendar
            const i = clock.findIndex(([, pan], k) => k && pan + x <= now), [a, b] = [clock[Math.max(1, i) - 1], clock[Math.max(1, i)]];
            return mix(a[0], b[0], (a[1] + x - now) / (a[1] - b[1]));
        };
        act.move(set, "borderRadius", [-.22, "28px 28px 0 0"], [0, "0px 0px 0 0", EVEN]);
        act.say(one(".lp-say", set), -.62);
        act.move(gantt, "translate", ...clock.map(([when, pan]) => [when, `${pan.toFixed(1)}px 0`, EVEN]));
        act.move(line, "scale", [-.5, "1 0"], [-.1, "1 1", GO]);
        all("i", gantt).forEach((bar) => {
            const left = bar.offsetLeft + (bar === held ? drag : 0);
            act.move(one(".lp-done", bar), "clipPath", [passes(left), "inset(0 100% 0 0 round 6px)"], [passes(left + bar.offsetWidth), "inset(0 0% 0 0 round 6px)", EVEN]);
            all(".lp-folk img", bar).forEach((who, i, crew) => { const when = passes(left + bar.offsetWidth * (i + .4) / crew.length); act.move(who, "translate", [when, "0 104%"], [when + .22, "0 0", LAND]); });
        });
        const paw = one(".lp-paw", held), reach = wide - (flat ? .46 : .3) * wide - held.offsetWidth + high * .16;
        act.move(paw, "translate", [HOLD[0] - .06, `${reach}px 0`], [HOLD[0] + .2, "0 0", GO], [HOLD[1] - .16, "0 0"], [HOLD[1] + .06, `${reach}px 0`, FALL]);
        act.move(held, "translate", [HOLD[0] + .24, "0 0"], [HOLD[1] - .2, `${drag}px 0`, TURN]);
        act.each.push((t) => { paw.style.visibility = t > HOLD[0] - .06 && t < HOLD[1] + .06 ? "visible" : "hidden"; });
    });

    // ------------------------------------------------------------ 4. your own list, questions, and Nine

    new Act(one(".lp-own"), -1, (act, own) => {
        act.say(one(".lp-say", own), -.86);
        act.move(one(".lp-list", own), "rotate", [-1, "5deg"], [-.45, "0deg", GO]); act.move(one(".lp-list", own), "scale", [-1, .86], [-.45, 1, GO]);
        all(".l-cell", own).forEach((cell, i) => {  // cells from everywhere fall into their rows
            const toss = (n) => ((i * n * 37 + 11) % 100) / 50 - 1, start = -.9 + (i * 7 % 16) * .016;
            act.move(cell, "transform", [start, `translate(${(toss(3) * 190).toFixed(0)}px, ${(toss(5) * 230 - 60).toFixed(0)}px) rotate(${(toss(7) * 70).toFixed(0)}deg)`], [start + .42, "translate(0px, 0px) rotate(0deg)", GO]);
        });
        all(".l-trend", own).forEach((line, i) => act.move(line, "strokeDashoffset", [-.4 + i * .06, 1], [-.12 + i * .06, 0, TURN]));
    });
    new Act(one(".lp-faq"), -1, (act, faq) => all("details", faq).forEach((ask, i) => act.move(ask, "translate", [-1 + i * .05, "0 90px"], [-.6 + i * .05, "0 0", GO])));

    new Act(one(".lp-end"), -1, (act, set) => {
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
        // He comes from the left in one leap and sits down on the top step.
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
    new Act(one(".lp-sign"), -1, (act, sign) => act.move(one("img", sign), "translate", [-1, "0 62%"], [-1 + sign.offsetHeight / high, "0 0", EVEN]));

    // ------------------------------------------------------------ the clock

    let seen = 0, last = 0, awake = false;
    function tick(now) {
        const target = scrollY, step = Math.min(64, now - last || 16);
        last = now;
        seen = Math.abs(target - seen) > high * 1.5 ? target : target + (seen - target) * Math.exp(-step / 85);  // a mouse wheel moves in steps, the film doesn't
        awake = Math.abs(target - seen) > .25;
        if (!awake) { seen = target; }
        acts.forEach((act) => act.seek(seen));
        head(target);
        if (awake) { requestAnimationFrame(tick); }
    }

    /** The header stays while a screen holds still. Over parts that scroll by it leaves, and comes back on its own ground as soon as somebody scrolls up. */
    const theme = one("meta[name=theme-color]");
    let was = 0, down = true;
    function head(y) {
        if (Math.abs(y - was) > 2) { down = y > was; was = y; }
        const ends = (act) => act.top + act.to * high, take = acts[0], stage = acts[2], close = acts[acts.length - 2], t = (y - take.top) / high;
        const flow = y > ends(stage) + 2 && y < close.top - 2, tail = ends(stage) + high - y > 40, last = close.top - y < 40;
        body.classList.toggle("is-away", (t > .03 && t < .86) || (t > SHOT[0] - .05 && t < SHOT[1] - .2) || (flow && down) || y > ends(close) + 8);
        body.classList.toggle("is-solid", flow); body.classList.toggle("is-lime", tail || last);
        const ground = t < .5 ? "#C8F250" : body.classList.contains("is-night") ? "#1A1918" : y < acts[1].top ? "#FF6A4D" : y < stage.top ? "#F3F2EE" : tail || last ? "#C8F250" : "#FFFFFF";
        if (theme.content !== ground) { theme.content = ground; }
    }
    const wake = () => { if (!awake) { awake = true; last = performance.now(); requestAnimationFrame(tick); } };

    const probe = document.createElement("i");
    probe.style.cssText = "position:absolute;top:0;width:0;height:100svh;visibility:hidden";
    function lay() {
        body.append(probe); high = probe.offsetHeight; probe.remove();
        wide = document.documentElement.clientWidth;
        film.style.setProperty("--hold", `${high - hero.offsetHeight}px`);
        acts.forEach((act) => act.lay());
        seen = scrollY;
        acts.forEach((act) => act.seek(seen));
        head(seen);
    }

    /** The budget typed on top decides who lights up and what is counted. */
    const pile = one("[data-lp=pile]");
    function bought() {
        const { budget, creators, views } = pile.offer, lit = [];
        let left = budget;
        Object.entries(people).forEach(([name, price]) => { if (price <= left && lit.length < creators) { lit.push(name); left -= price; } });
        if (!lit.includes("priya")) { lit.unshift("priya"); }  // she holds the product
        offer = { lit, views };
        one(".lp-total").hidden = !views;  // XiaoHongShu tells nobody how often a note was seen
        acts.forEach((act) => { act.was = null; });
    }
    pile.addEventListener("offer", bought);
    if (pile.offer) { bought(); }

    one(".lp-gantt").insertAdjacentHTML("beforebegin", '<div class="lp-now" aria-hidden="true"></div>');
    all(".lp-gantt i").forEach((bar) => { const done = document.createElement("span"); done.className = "lp-done"; done.dataset.name = one(":scope > span:not([class])", bar).textContent; bar.append(done); });
    // On paper, and for whoever turns motion off meanwhile, everything stands still again.
    const still = () => { body.classList.remove("is-film", "is-away", "is-solid", "is-under", "is-night", "is-end"); acts.forEach((act) => { act.runs.forEach((run) => run.cancel()); act.runs = []; act.each = []; }); all(".lp-film [style*=visibility], .lp-end [style*=visibility]").forEach((el) => { el.style.visibility = ""; }); all(".lp-say").forEach((el) => { el.style.opacity = ""; }); hero.style.opacity = hero.style.pointerEvents = ""; };
    const start = () => { if (innerHeight < 480) { still(); } else { body.classList.add("is-film"); lay(); } };  // a phone on its side is too low for a stage
    start();
    addEventListener("beforeprint", still); addEventListener("afterprint", start);
    matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", (ev) => { if (ev.matches) { location.reload(); } });
    addEventListener("scroll", () => { if (body.classList.contains("is-film")) { wake(); } }, { passive: true });
    let size = `${wide}`, wait = 0;
    addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { const now = `${document.documentElement.clientWidth}`; if (now !== size || Math.abs(innerHeight - high) > 160) { size = now; start(); } }, 120); });  // a phone's address bar coming and going isn't a new window
    document.fonts.ready.then(start);
    new ResizeObserver(() => { if (!body.classList.contains("is-film")) { return; } const top = acts[acts.length - 1].track.getBoundingClientRect().top + scrollY; if (Math.abs(top - acts[acts.length - 1].top) > 2) { lay(); } }).observe(one(".kb-main"));  // a question was opened

    // ------------------------------------------------------------ small things

    document.addEventListener("click", (ev) => {
        const again = ev.target.closest('a[href="#ask-product"]');
        if (!again) { return; }
        ev.preventDefault(); scrollTo({ top: 0, behavior: "instant" });
        if (body.classList.contains("is-film")) { seen = 0; acts.forEach((act) => act.seek(0)); head(0); }
        one("#ask-product").focus({ preventScroll: true });
    });
    hero.addEventListener("focusin", () => { if (scrollY > high * .05) { scrollTo({ top: 0, behavior: "instant" }); } });  // the first screen lies under the film: go back to it before typing
    // Hearts come off the pile when the budget brings another creator.
    let had = pile.offer ? pile.offer.creators : 0;
    pile.addEventListener("offer", () => {
        const more = pile.offer.creators - had, home = one("[data-lp=small]"), art = pile.dataset.art;
        had = pile.offer.creators;
        for (let i = 0; i < Math.min(5, more); i++) {
            const puff = new Image(26, 24), x = home.offsetWidth * (.1 + Math.random() * .6), turn = Math.random() * 60 - 30;
            puff.alt = ""; puff.className = "lp-puff"; puff.src = `${art}heart-${["coral", "white"][i % 2]}.svg?v=${pile.dataset.v}`; puff.style.left = `${home.offsetLeft + x}px`; puff.style.top = `${home.offsetTop - 10}px`;
            pile.append(puff);
            puff.animate([{ translate: "0 40px", scale: 0, rotate: "0deg" }, { translate: "0 -20px", scale: 1.1, offset: .3 }, { translate: `${turn}px ${-120 - Math.random() * 70}px`, scale: 0, rotate: `${turn}deg` }], { duration: 900 + i * 90, delay: i * 60, easing: GO, fill: "both" }).onfinish = () => puff.remove();
        }
    });
    if (matchMedia("(hover: hover)").matches) {
        document.addEventListener("pointermove", (ev) => { film.style.setProperty("--look-x", (ev.clientX / wide * 2 - 1).toFixed(2)); film.style.setProperty("--look-y", (ev.clientY / high * 2 - 1).toFixed(2)); }, { passive: true });
        all(".lp-go .kp-btn, .lp-end .kp-btn, .lp-own .kp-btn").forEach((button) => {  // the main buttons lean towards the pointer
            button.addEventListener("pointermove", (ev) => { const box = button.getBoundingClientRect(); button.style.transform = `translate(${((ev.clientX - box.left - box.width / 2) * .14).toFixed(1)}px, ${((ev.clientY - box.top - box.height / 2) * .22).toFixed(1)}px)`; });
            button.addEventListener("pointerleave", () => { button.style.transform = ""; });
        });
    }
})();
