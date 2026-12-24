// The front page for creators. First the sentence at the top: what they type is on her clapperboard, on every offer and in every sum. Then what happens in the film: the engine is film.js,
// what stands where is in creators.scss.
(function () {
    "use strict";
    const film = window.kolFilm, { one, all, mix, held, soft, spot, GO, LAND, FALL, TURN, EVEN, Act, acts } = film, body = document.body;

    // ------------------------------------------------------------ a name and a price

    const form = one("[data-lp-price]"), pile = one("[data-lp=pile]"), range = one("input[type=range]", form), field = one("[name=price]", form), handle = one("[name=handle]", form);
    const { low, high, symbol } = { low: +form.dataset.low, high: +form.dataset.high, symbol: form.dataset.symbol }, text = (n) => Math.round(n).toLocaleString("en-MY");
    let price = 800;
    const toPrice = (t) => { const raw = low * Math.pow(high / low, t / 1000), step = raw < 1000 ? 50 : raw < 5000 ? 100 : 500; return held(Math.round(raw / step) * step, low, high); };
    const toStep = (p) => Math.round(1000 * Math.log(held(p, low, high) / low) / Math.log(high / low));
    const typed = () => Number(field.value.replace(/[^\d.]/g, "")) || 0;

    function paint(now) {
        price = now;
        field.style.setProperty("--n", Math.max(2, field.value.length - (field.value.includes(",") ? .54 : 0)));  // a comma is half as wide as a digit
        one(".lp-slide", form).style.setProperty("--p", toStep(price) / 1000);
        range.setAttribute("aria-valuetext", `${symbol} ${text(price)}`);
        all("[data-lp=price]").forEach((el) => { el.textContent = text(price); });
        all("[data-lp=sum]").forEach((el) => { el.textContent = text(price * 3); });
        film.again();
        if (film.plays && body.classList.contains("is-film")) { acts.forEach((act) => act.seek(scrollY)); }
    }
    function label() {  // a pasted link says who it is too
        const said = handle.value.trim(), who = (said.match(/(?:\.com|\.link)\/@?([\w.\-]+)/) || [])[1] || said, name = who ? `@${who.replace(/^@+/, "")}` : handle.placeholder;
        all("[data-lp=name]").forEach((el) => { el.textContent = name; el.parentElement.style.setProperty("--fit", held(9.4 / name.length, .5, 1).toFixed(2)); });
    }
    let shut = 0;
    const clap = () => { pile.classList.add("is-clap"); clearTimeout(shut); shut = setTimeout(() => pile.classList.remove("is-clap"), 190); };
    range.addEventListener("input", () => { const p = toPrice(+range.value); field.value = text(p); paint(p); });
    range.addEventListener("change", clap);
    field.addEventListener("input", () => { range.value = toStep(typed() || low); paint(typed()); });
    field.addEventListener("blur", () => { const p = typed() || 800; field.value = text(p); range.value = toStep(p); paint(p); clap(); });
    handle.addEventListener("input", label); handle.addEventListener("change", clap);
    range.value = toStep(typed() || 800); paint(typed() || 800); label();
    if (!film.plays) { return; }

    // ------------------------------------------------------------ 1. offers fly to her, the clapper shuts, and there they are to answer

    const GONE = 2.3, CUT = 2.72, SWIPES = [3.28, 3.66, 4.04, 4.42], tidy = (n) => n.toFixed(1), tidy2 = (n) => n.toFixed(3);

    new Act(one(".lp-take"), 0, (act, set, { wide, high: tall }) => {
        const upright = tall > wide, { cam, scene, star, play } = film.open(act, set), arm = one(".s-clap", star), choose = one(".is-choose", set), clapper = one(".lm-clap", set), [top, bottom] = all("i", clapper);
        play();
        act.each.push((t) => { cam.style.visibility = t > .004 && t < CUT ? "visible" : "hidden"; choose.style.visibility = t >= CUT ? "visible" : "hidden"; });

        // Action: her own clapper shuts, and she jumps a little for every offer.
        act.move(arm, "rotate", [.96, "-17deg"], [1.06, "-24deg", GO], [1.13, "0deg", FALL], [1.19, "-5deg", GO], [1.25, "0deg", FALL]);
        act.say(one(".lp-say", scene), .62, GONE);
        const bells = all(".lm-bell", scene).filter((bell) => bell.offsetParent), goal = film.middle(spot(star, set)), jump = -tall * .012, hops = [[1.13, "0 0"]];
        goal[1] += star.offsetHeight * .31;
        bells.forEach((bell, i) => {
            const box = spot(bell, set), [x, y] = film.middle(box), tilt = getComputedStyle(bell).getPropertyValue("--tilt").trim() || "0deg", start = 1.2 + i * .19, side = x < wide / 2 ? -1 : 1, away = side < 0 ? -(box.x + box.w * 1.2) : wide - box.x + box.w * .2, leave = GONE - .06 + i * .035;
            act.move(bell, "translate", [start, `${tidy(away)}px ${tidy(tall * .1)}px`], [start + .26, "0 0", LAND], [leave, "0 0"], [leave + .22, `${tidy(goal[0] - x)}px ${tidy(goal[1] - y)}px`, FALL]);
            act.move(bell, "rotate", [start, `${side * -22}deg`], [start + .3, tilt, LAND], [leave, tilt], [leave + .22, "0deg", EVEN]);
            act.move(bell, "scale", [leave, 1], [leave + .22, 0, FALL]);
            hops.push([start + .15, "0 0", EVEN], [start + .2, `0 ${tidy(jump)}px`, GO], [start + .3, "0 0", FALL]);
        });
        act.move(star, "translate", ...hops);

        // Cut: a clapper as big as the screen.
        act.show(clapper, CUT - .34, CUT + .5);
        act.move(top, "rotate", [CUT - .34, "-34deg"], [CUT - .03, "0deg", FALL], [CUT + .06, "0deg"], [CUT + .46, "-40deg", TURN]);
        act.move(top, "translate", [CUT - .34, `0 ${tidy(-tall * .32)}px`], [CUT - .03, "0 0", FALL], [CUT + .06, "0 0"], [CUT + .46, `0 ${tidy(-tall * .5)}px`, TURN]);
        act.move(bottom, "translate", [CUT - .34, `0 ${tidy(tall * .62)}px`], [CUT - .03, "0 0", FALL], [CUT + .06, "0 0"], [CUT + .4, `0 ${tidy(tall * .66)}px`, TURN]);
        act.move(clapper, "translate", [CUT - .03, "0 0"], [CUT - .01, "0 1.6%", GO], [CUT + .02, "0 -.7%", EVEN], [CUT + .05, "0 0", EVEN]);  // it lands

        // One after the other: yes goes to her days, no is batted away. The last one is still waiting.
        const picks = all(".lm-pick", choose), deck = spot(one(".lm-deck", choose), set), slots = all(".lm-tray i", choose).map((slot) => spot(slot, set)), paw = one(".lm-paw", choose), bats = [];
        let taken = 0;
        act.say(one(".lp-say", choose), CUT + .16);
        picks.forEach((pick, i) => {
            const at = SWIPES[i] || Infinity, yes = pick.classList.contains("is-yes"), w = pick.offsetWidth, h = pick.offsetHeight, x = deck.x, y = deck.y + pick.offsetTop + h / 2, back = (k) => [`0 ${tidy(-k * h * .052)}px`, tidy2(1 - k * .062)];
            const go = [[CUT + .1, `0 ${tidy(tall * .9)}px`], [CUT + .42 + i * .03, back(i)[0], GO]], size = [[CUT, back(i)[1]]], lean = [[CUT, "0deg"]];
            for (let k = 0; k < Math.min(i, SWIPES.length); k++) { go.push([SWIPES[k] + .05, back(i - k)[0]], [SWIPES[k] + .28, back(i - k - 1)[0], GO]); size.push([SWIPES[k] + .05, back(i - k)[1]], [SWIPES[k] + .28, back(i - k - 1)[1], GO]); }
            if (at < Infinity) { lean.push([at - .14, "0deg"]); act.move(one("i", pick), "scale", [at - .2, 0], [at - .06, 1, LAND]); }
            if (yes) {
                const slot = slots[taken++], [sx, sy] = film.middle(slot);
                go.push([at - .06, "0 0"], [at + .02, `${tidy(w * .1)}px 0`, GO], [at + .3, `${tidy(sx - x)}px ${tidy(sy - y)}px`, TURN]); size.push([at, 1], [at + .3, tidy2(slot.w / w), TURN]);
                lean.push([at + .02, "5deg", GO], [at + .3, "0deg", TURN]);
            } else if (at < Infinity) {
                go.push([at - .02, "0 0"], [at + .26, `${tidy(-wide * (upright ? 1.1 : .8))}px ${tidy(tall * .12)}px`, FALL]); lean.push([at - .02, "0deg"], [at + .26, "-34deg", FALL]);
                bats.push([at - .26, "110% 14%"], [at - .02, "0 0", FALL], [at + .07, "-16% -3%", GO], [at + .3, "112% 16%", TURN]);
            }
            act.move(pick, "translate", ...go); act.move(pick, "scale", ...size); act.move(pick, "rotate", ...lean);
        });
        act.each.push((t) => {  // the word that is being said
            const now = SWIPES.findIndex((at) => t > at - .22 && t < at + .16), yes = now >= 0 && picks[now].classList.contains("is-yes");
            choose.classList.toggle("is-yes", now >= 0 && yes); choose.classList.toggle("is-no", now >= 0 && !yes);
        });
        act.move(paw, "translate", [SWIPES[0], "110% 14%"], ...bats);
        act.show(paw, SWIPES[0], act.to);
        slots.forEach((_slot, i) => act.move(all(".lm-tray i", choose)[i], "scale", [CUT + .3 + i * .05, 0], [CUT + .5 + i * .05, 1, LAND]));
    });

    // ------------------------------------------------------------ 2. three feeds, and hers is the last one

    const [feeds, pay] = all(".lp-act.is-over");
    new Act(feeds, -1, (act, set, { high: tall }) => {
        const cells = all(".lm-cell", set), loved = all(".lp-loved img", set), wide = cells[1].offsetWidth;
        act.move(set, "borderRadius", [-.22, "28px 28px 0 0"], [0, "0px 0px 0 0", EVEN]);
        act.say(one(".lp-say", set), -.62);
        cells.forEach((cell, i) => {
            const roll = one(".lm-feed", cell), n = roll.children.length, turns = [[.12, .4], [.62, .9]], from = i === 1 ? 0 : 1 - n, step = i === 1 ? -1 : 1, late = [.05, 0, .1][i];
            act.move(cell, "translate", [-.72 + late * 2, `0 ${tidy(tall * (i === 1 ? .9 : .55))}px`], [-.05 + late, "0 0", GO]);
            act.move(roll, "translate", [-1, `0 ${tidy2(from / n * 100)}%`], ...turns.flatMap(([a, b], k) => [[a + late, `0 ${tidy2((from + step * k) / n * 100)}%`], [b + late, `0 ${tidy2((from + step * (k + 1)) / n * 100)}%`, TURN]]));
        });
        loved.forEach((heart, i) => {
            const start = .84 + i * .075, sway = [1, -1, .4, -.6][i % 4] * wide * (.1 + (i * 7 % 5) * .05), size = .6 + (i * 5 % 7) * .13;
            act.move(heart, "translate", [start, "0 0"], [start + .3, `${tidy(sway * .4)}px ${tidy(-tall * .24)}px`, EVEN], [start + .8, `${tidy(sway)}px ${tidy(-tall * .8)}px`, EVEN]);
            act.move(heart, "scale", [start, 0], [start + .12, size, LAND], [start + .58, size], [start + .8, 0, EVEN]);
            act.move(heart, "rotate", [start, "0deg"], [start + .8, `${sway > 0 ? 24 : -24}deg`, EVEN]);
        });
    });

    // ------------------------------------------------------------ 3. the days come off the block until it's pay day

    new Act(pay, -1, (act, set, { wide, high: tall }) => {
        const days = all(".lm-days i", set), block = one(".lm-days", set), bells = all(".lm-bell", set), count = one("[data-lp=count]", set), total = one(".lp-total", set), DAY = .62;
        act.move(set, "borderRadius", [-.22, "28px 28px 0 0"], [0, "0px 0px 0 0", EVEN]);
        act.say(one(".lp-say", set), -.62);
        act.move(block, "translate", [-.7, `0 ${tidy(tall * .8)}px`], [-.16, "0 0", GO]);
        act.move(block, "rotate", [-.7, "9deg"], [-.12, "-3deg", GO]);
        days.slice(0, -1).forEach((day, i) => {
            const start = mix(-.06, DAY - .2, soft(i / (days.length - 1)) * .4 + i / (days.length - 1) * .6);
            act.move(day, "translate", [start, "0 0"], [start + .05, "0 -4%", GO], [start + .3, `${tidy(wide * (.18 + i * .05))}px ${tidy(-tall * 1.15)}px`, FALL]);
            act.move(day, "rotate", [start, "0deg"], [start + .3, `${28 + i * 7}deg`, FALL]);
        });
        act.move(days[days.length - 1], "scale", [DAY - .02, 1], [DAY + .06, 1.07, GO], [DAY + .2, 1, TURN]);
        const PAID = bells.map((_bell, i) => DAY + .14 + i * .2);
        bells.forEach((bell, i) => {
            const tilt = getComputedStyle(bell).getPropertyValue("--tilt").trim() || "0deg";
            act.move(bell, "translate", [PAID[i] - .16, `0 ${tidy(-tall * 1.1)}px`], [PAID[i], "0 0", FALL], [PAID[i] + .05, `0 ${tidy(-tall * .022)}px`, GO], [PAID[i] + .12, "0 0", FALL]);
            act.move(bell, "rotate", [PAID[i] - .16, `${i % 2 ? 16 : -14}deg`], [PAID[i], tilt, EVEN]);
        });
        act.move(total, "translate", [DAY - .02, "0 160%"], [DAY + .2, "0 0", GO]);
        act.each.push((t) => {
            const sum = PAID.reduce((all_, at) => all_ + price * soft(held((t - at) / .16)), 0);
            count.textContent = text(sum); total.style.visibility = t > DAY ? "visible" : "hidden";
        });
    });

    // ------------------------------------------------------------ 4. an offer row by row, then the questions and Nine

    new Act(one(".lp-own"), -1, (act, own) => {
        act.say(one(".lp-say", own), -.86);
        act.move(one(".lm-paper", own), "translate", [-1, "0 60%"], [-.5, "0 0", GO]);
        all("dl > div, .lm-paper > span", own).forEach((row, i) => { act.move(row, "translate", [-.84 + i * .05, "112% 0"], [-.44 + i * .05, "0 0", GO]); act.show(row, -.84 + i * .05); });
    });
    film.close();
    film.roll({
        away: (t) => (t > .03 && t < .86) || (t > CUT - .36 && t < CUT + .4),
        night: (y, tail) => tail && y > acts[2].top - film.high * .07,
        ground: (t, y, tail, final) => (t < .5 ? "#FF6A4D" : t < CUT ? "#C8F250" : y < acts[1].top ? "#F3F2EE" : y < acts[2].top ? "#FF6A4D" : tail ? "#1A1918" : final ? "#FF6A4D" : "#FFFFFF"),
    });
})();
