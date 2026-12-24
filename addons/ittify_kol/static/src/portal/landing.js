// The front page for brands: what happens in its film. The engine is film.js, what stands where is in landing.scss, and the pile next to the form is in brand.js.
(function () {
    "use strict";
    const film = window.kolFilm, { one, all, mix, held, soft, spot, between, GO, LAND, FALL, TURN, EVEN, Act, acts } = film, body = document.body;
    if (!film.plays) { return; }
    let offer = null;

    // ------------------------------------------------------------ 1. a post, a line-up, a phone

    const GONE = 2.3, SHOT = [2.45, 3.35];
    const people = { priya: 2210, aisyah: 1170, mei: 910, hafiz: 650, jason: 2340 };  // the prices on the page, in the order a budget takes them

    new Act(one(".lp-take"), 0, (act, set, { high }) => {
        const wall = one(".lp-wall", set), phone = spot(wall, set), { scene, star, bezel, whole, seat, shot, stops, steps, play } = film.open(act, set, phone.w * .032), bar = one(".lp-price", scene).offsetTop, corner = phone.w * .11;
        for (let i = 0; i <= steps; i++) {  // and out again: the whole screen turns out to be a phone
            const t = soft(i / steps), when = mix(SHOT[0], SHOT[1], i / steps), view = shot(between(seat, phone, t), between(whole, phone, t), mix(0, corner, Math.min(1, t * 1.6)), -7 * t);
            Object.keys(view).forEach((key) => stops[key].push([when, view[key], EVEN]));
        }
        play();
        act.show(wall, SHOT[0]); act.show(bezel, SHOT[0]);
        act.each.push((t) => set.classList.toggle("is-out", t > SHOT[0]));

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
    new Act(count, -1, (act, set, { wide, high }) => {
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

    new Act(launch, -1, (act, set, { wide, high }) => {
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

    // ------------------------------------------------------------ 4. your own list, then the questions and Nine

    new Act(one(".lp-own"), -1, (act, own) => {
        act.say(one(".lp-say", own), -.86);
        act.move(one(".lp-list", own), "rotate", [-1, "5deg"], [-.45, "0deg", GO]); act.move(one(".lp-list", own), "scale", [-1, .86], [-.45, 1, GO]);
        all(".l-cell", own).forEach((cell, i) => {  // cells from everywhere fall into their rows
            const toss = (n) => ((i * n * 37 + 11) % 100) / 50 - 1, start = -.9 + (i * 7 % 16) * .016;
            act.move(cell, "transform", [start, `translate(${(toss(3) * 190).toFixed(0)}px, ${(toss(5) * 230 - 60).toFixed(0)}px) rotate(${(toss(7) * 70).toFixed(0)}deg)`], [start + .42, "translate(0px, 0px) rotate(0deg)", GO]);
        });
        all(".l-trend", own).forEach((line, i) => act.move(line, "strokeDashoffset", [-.4 + i * .06, 1], [-.12 + i * .06, 0, TURN]));
    });
    film.close();

    /** The budget typed on top decides who lights up and what is counted. */
    const pile = one("[data-lp=pile]");
    function bought() {
        const { budget, creators, views } = pile.offer, lit = [];
        let left = budget;
        Object.entries(people).forEach(([name, price]) => { if (price <= left && lit.length < creators) { lit.push(name); left -= price; } });
        if (!lit.includes("priya")) { lit.unshift("priya"); }  // she holds the product
        offer = { lit, views };
        one(".lp-total").hidden = !views;  // XiaoHongShu tells nobody how often a note was seen
        film.again();
    }
    pile.addEventListener("offer", bought);
    if (pile.offer) { bought(); }

    one(".lp-gantt").insertAdjacentHTML("beforebegin", '<div class="lp-now" aria-hidden="true"></div>');
    all(".lp-gantt i").forEach((bar) => { const done = document.createElement("span"); done.className = "lp-done"; done.dataset.name = one(":scope > span:not([class])", bar).textContent; bar.append(done); });
    film.roll({
        away: (t) => (t > .03 && t < .86) || (t > SHOT[0] - .05 && t < SHOT[1] - .2),
        ground: (t, y, tail, final) => (t < .5 ? "#C8F250" : body.classList.contains("is-night") ? "#1A1918" : y < acts[1].top ? "#FF6A4D" : y < acts[2].top ? "#F3F2EE" : tail || final ? "#C8F250" : "#FFFFFF"),
    });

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
})();
