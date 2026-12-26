// The campaign calendar: drag a stage, pull its edge, drop it on another row, or type. The whole drawing goes back as one field and the server checks it
// again (models/layout.py). Without this script the page is a form with the same fields.
(function () {
    "use strict";
    const form = document.getElementById("kc"), source = document.getElementById("kc-data");
    if (!form || !source) { return; }
    const D = JSON.parse(source.textContent), $ = (id) => document.getElementById(id), all = (s, from = form) => Array.from(from.querySelectorAll(s));

    // ------------------------------------------------------------ days are whole numbers from today, so no clock or time zone gets in the way

    const DAY = 864e5, stamp = (iso) => { const [y, m, d] = iso.split("-").map(Number); return Date.UTC(y, m - 1, d); }, ZERO = stamp(D.today);
    const toDay = (iso) => Math.round((stamp(iso) - ZERO) / DAY), toIso = (i) => new Date(ZERO + i * DAY).toISOString().slice(0, 10);
    const say = (i, more) => new Date(ZERO + i * DAY).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC", ...more });
    const span = (a, b) => a === b ? say(a) : `${say(a).split(" ")[1] === say(b).split(" ")[1] && b - a < 31 ? say(a).split(" ")[0] : say(a)} to ${say(b)}`;
    const clamp = (v, low, high) => Math.max(low, Math.min(high, v)), money = (v) => `${D.symbol} ${Math.round(v).toLocaleString("en-MY")}`;
    const short = (v) => v >= 1e6 ? `${(v / 1e6).toFixed(1).replace(/\.0$/, "")}M` : v >= 1e3 ? `${Math.round(v / 1e3)}K` : `${Math.round(v)}`;
    const list = (names) => names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] || "";
    const many = (n, one, several) => `${n} ${n === 1 ? one : several || `${one}s`}`;
    const [MADE, LOOK, FIX] = D.steps, SHORT = { any: "", small: "small", mid: "mid size", big: "big" }, PARTS = D.parts;  // [name, what, how many, days]

    // ------------------------------------------------------------ the drawing

    let last = 0;
    const fresh = () => `n${++last}`;
    const read = (c) => ({
        rows: c.rows.map((r) => ({ ...r, n: Number(r.n) || 0, who: (r.who || []).map(Number) })),
        stages: c.stages.filter((s) => s.from && s.to).map((s) => ({ ...s, qty: Number(s.qty) || 1, after: Number(s.after) || 7, send: Number(s.send) || 3, from: toDay(s.from), to: toDay(s.to), words: s.words || "", long: s.long || "" })),
    });
    const outline = (c) => c.stages.map((s) => [c.rows.findIndex((r) => r.id === s.row), s.name, s.make, s.qty, s.from, s.to, s.after].join("|")).sort(), SHAPED = Object.fromEntries(Object.entries(D.shapes).map(([key, c]) => [key, JSON.stringify(outline(read(c)))]));
    let S = { ...read(D.state), budget: Number(String(D.state.budget || 0).replace(/[^\d.]/g, "")) || 0 }, pick = "", past = [], dirty = Boolean(D.dirty), W = 14, N = 70;
    if (!S.rows.length) { S.rows.push({ id: fresh(), name: "Main creators", n: 3, size: "any", own: D.own, who: [] }); }
    pick = S.stages.length ? S.stages[0].id : S.rows[0].id;

    const row = (id) => S.rows.find((r) => r.id === id), stage = (id) => S.stages.find((s) => s.id === id);
    const of = (r) => S.stages.filter((s) => s.row === r.id).sort((a, b) => a.from - b.from || a.to - b.to);
    const limit = (s) => D.makes[s.make].most, draftBy = (s) => s.from - LOOK - FIX, ready = (s) => D.lead + (s.make === "clip" ? MADE : s.draft ? MADE + LOOK + FIX : 0);
    const hours = (s) => s.make === "live" ? Number((s.long || "h1").slice(1)) || 1 : 1, clip = (s) => s.make === "clip";  // a LIVE costs by the hour; a clip is a video the brand posts itself
    const people = (r) => r.own ? r.who.length : r.n, one = (r, i) => (D.typical[i] || D.typical.any)[r.size] || [0, 0];
    const each = (r) => r.own ? 0 : of(r).reduce((t, s) => t + one(r, s.make)[0] * s.qty * hours(s), 0), cost = (r) => each(r) * r.n;
    const made = (s, n = s.qty) => `${n} ${D.makes[s.make][n === 1 ? "one" : "many"]}`, finish = (s) => s.to + s.after + s.send;
    const keep = () => { past.push(JSON.stringify(S)); if (past.length > 80) { past.shift(); } dirty = true; };

    // ------------------------------------------------------------ small pieces of page

    function el(tag, attributes, ...inside) {
        const node = document.createElement(tag);
        Object.entries(attributes || {}).forEach(([key, value]) => {
            if (value === false || value === null || value === undefined) { return; }
            if (key === "text") { node.textContent = value; } else if (key in node && typeof value === "boolean") { node[key] = value; } else { node.setAttribute(key, value === true ? "" : value); }
        });
        node.append(...inside.flat().filter((x) => x !== null && x !== undefined && x !== false));
        return node;
    }
    const at = (i) => `${(100 * i / N).toFixed(3)}%`;
    const fits = (s) => (s.to - s.from + 1) * W > 26 + s.name.length * 7.7;

    /** Stages of one group go on separate lines when their dates, or a name written beside them, would touch. */
    function lines(list) {
        const ends = [];
        return list.map((s) => {
            let k = ends.findIndex((end) => end < s.from);
            if (k < 0) { k = ends.length; }
            ends[k] = finish(s) + (fits(s) ? 0 : Math.ceil((s.name.length * 8 + 14) / W));
            return k;
        });
    }

    function board() {
        const box = $("kc-scroll"), grid = $("kc-grid"), narrow = box.clientWidth < 700, side = narrow ? 118 : 190;
        N = clamp(Math.max(70, ...S.stages.map((s) => finish(s) + 21)), 70, 400);
        W = Math.max(narrow ? 13 : 12, (box.clientWidth - side) / N);  // on a laptop a launch of two months fits without scrolling
        const top = el("div", { class: "kc-lane" }), marks = el("div", { class: "kc-under", "aria-hidden": "true" });
        for (let i = 0; i < N; i += 7) { top.append(el("span", { class: "kc-week", style: `left:${at(i)}`, text: !i ? "Today" : (N - i) * W < 46 ? "" : say(i) })); marks.append(el("i", { class: "kc-line", style: `left:${at(i)}` })); }
        let free = -99;
        D.named.forEach(([iso, days, name]) => {
            const i = toDay(iso);
            if (i < 0 || i >= N) { return; }
            marks.prepend(el("i", { class: "kc-day", style: `left:${at(i)};width:${at(days)}` }));
            const long = (name.length * 7.6 + 14) / W, over = i + long > N;  // at the far end the name stands before its last day
            if ((over ? i + days - long : i) >= free) { top.append(el("span", { class: "kc-named", style: over ? `right:${at(N - i - days)}` : `left:${at(i)}`, text: name })); free = i + long; }
        });
        const rows = [el("div", { class: "kc-row kc-top" }, el("div", { class: "kc-who" }), top)];
        if (D.lead) {
            const first = `First post from ${say(D.lead)}`, wait = narrow ? "" : `${first}${D.ship ? ", once they have the parcel" : ""}`;
            rows.push(el("div", { class: "kc-row" }, el("div", { class: "kc-who" }, el("strong", { text: "Getting ready" }), el("small", { text: narrow ? first : many(D.lead, "day") })),
                el("div", { class: "kc-lane", style: "height:62px" }, el("i", { class: "kc-pre", style: `left:0;width:${at(D.lead)}` }), el("span", { class: "kc-out is-quiet", style: `left:calc(${at(D.lead)} + 9px);top:10px`, text: wait }))));
        }
        S.rows.forEach((r) => {
            const list = of(r), line = lines(list), tall = Math.max(1, ...line.map((k) => k + 1)), lane = el("div", { class: "kc-lane", style: `height:${tall * 50 + 12}px` });
            list.forEach((s, i) => {
                const y = line[i] * 50 + 10, wide = (s.to - s.from + 1) * W, inside = fits(s), sub = made(s), both = wide > 40 + (s.name.length + sub.length) * 7.5, tail = (s.after + s.send) * W;
                lane.append(
                    el("button", { type: "button", class: `kc-bar${pick === s.id ? " is-on" : ""}${wide < 44 ? " is-thin" : ""}`, "data-s": s.id, style: `left:${at(s.from)};width:${at(s.to - s.from + 1)};top:${y}px`,
                        "aria-label": `${s.name}, ${sub}, ${span(s.from, s.to)}. Arrow keys move it, Shift and an arrow key stretches it, ${D.only ? "" : "up and down change who does it, "}Delete takes it out`, "aria-pressed": String(pick === s.id) },
                    el("i", { class: "kc-grip is-a", "data-h": "a" }), inside ? el("b", { text: s.name }) : null, both ? el("span", { text: sub }) : null, el("i", { class: "kc-grip is-b", "data-h": "b" })),
                    el("div", { class: "kc-tail", "data-s": s.id, style: `left:${at(s.to + 1)};width:${at(s.after + s.send)};top:${y}px`, title: clip(s) ? "You look at the videos, and can ask for one change" : `Results asked ${many(s.after, "day")} after each post, ${many(s.send, "day")} to send them` },
                        clip(s) ? tail > 90 ? "Your answer" : "" : tail > 158 ? `Results after ${many(s.after, "day")}` : tail > 76 ? "Results" : "", clip(s) ? null : el("i", { class: "kc-grip is-b", "data-h": "t" })));
                if (!inside) { lane.append(el("span", { class: "kc-out", style: `left:calc(${at(finish(s) + 1)} + 7px);top:${y}px`, text: s.name })); }
            });
            const note = r.own ? `${D.own ? "" : "Your own, "}${many(r.who.length, "creator")}` : r.n ? (SHORT[r.size] ? `${r.n} ${SHORT[r.size]}` : many(r.n, "creator")) : "As many as fit";
            rows.push(el("div", { class: "kc-row", "data-r": r.id }, D.only ? el("div", { class: "kc-who" }, el("strong", { text: D.only })) :
                el("button", { type: "button", class: "kc-who", "data-pick": r.id, "aria-pressed": String(pick === r.id) }, el("strong", { text: r.name }), el("small", { text: note }), r.own || !r.n ? null : el("small", { text: `about ${money(cost(r))}` })), lane));
        });
        if (!D.only) { rows.push(el("div", { class: "kc-new", id: "kc-new" }, el("button", { type: "button", "data-new": "1", text: "Add a group" }))); }
        grid.style.cssText = `--n:${N};--w:${W < 14 ? 13 : 14}px`;
        grid.replaceChildren(marks, ...rows);
    }

    // ------------------------------------------------------------ what can be typed

    const field = (id, label, control, hint) => el("div", { class: "kp-field" }, el("label", { for: id, text: label }), control, hint ? el("small", { text: hint }) : null);
    const group = (label, control, hint) => el("fieldset", {}, el("legend", { text: label }), control, hint ? el("small", { class: "kc-hint", text: hint }) : null);
    const chips = (list, on, key) => el("div", { class: "kc-pick" }, list.map(([value, text]) => el("button", { type: "button", [`data-${key}`]: value, "aria-pressed": String(value === on), text })));
    const step = (key, value, what) => el("span", { class: "kc-step" }, el("button", { type: "button", "data-step": `${key}:-1`, "aria-label": `Fewer ${what}`, text: "-" }), el("input", { type: "text", inputmode: "numeric", autocomplete: "off", "data-num": key, "aria-label": `How many ${what}`, value: String(value) }), el("button", { type: "button", "data-step": `${key}:1`, "aria-label": `More ${what}`, text: "+" }));
    const typed = (id, f, value, more) => el("input", { id, type: "text", "data-f": f, value, autocomplete: "off", ...more });

    // What few stages need sits in a fold, which stays the way it was left while the panel is drawn again.
    let opened = false;
    const more = (text, now, ...inside) => el("details", { class: "kb-fold", id: "kc-more", open: opened }, el("summary", { text }, el("small", { text: now })), ...inside);

    function edit() {
        const s = stage(pick), r = row(pick), box = $("kc-edit"), parts = [];
        if (s) {
            const mine = row(s.row), rest = of(mine).filter((x) => x !== s).map((x) => x.name), usual = D.makes[s.make].after;
            const what = el("select", { id: "kc-make", "data-f": "make" }, Object.entries(D.makes).map(([key, m]) => el("option", { value: key, selected: key === s.make, text: key === "any" ? "Whatever they do best" : key === "clip" ? "Video for you to post" : m.one })));
            const lengths = D.makes[s.make].long, long = lengths.length ? el("select", { id: "kc-long", "data-f": "long" }, s.make === "live" ? null : el("option", { value: "", text: `${D.only || "The creator"} decides` }), lengths.map(([key, text]) => el("option", { value: key, selected: key === s.long, text }))) : null;
            parts.push(el("h2", { class: "kb-h", text: s.name || "Stage" }),
                el("div", { class: "kp-pair" }, el("div", { class: "kp-field" }, el("label", { for: "kc-make", text: D.only ? `${D.only} makes` : "Each creator makes" }), el("div", { class: "kc-makes" }, step("qty", s.qty, "posts"), what)),
                    long ? field("kc-long", s.make === "photo" ? "How many photos" : s.make === "note" || s.make === "facebook" ? "Photos or a video" : "How long", long) : null),
                el("div", { class: "kp-pair" }, field("kc-from", clip(s) ? "Film from" : s.make === "live" ? "Live from" : "Post from", el("input", { id: "kc-from", type: "date", "data-f": "from", min: D.own ? null : toIso(ready(s)), value: toIso(s.from) })),
                    field("kc-to", clip(s) ? "You have it by" : s.make === "live" ? "Live by" : "Post by", el("input", { id: "kc-to", type: "date", "data-f": "to", min: toIso(s.from), value: toIso(s.to) }))),
                clip(s) ? el("p", { class: "kc-hint", text: `They film it and you post it. You get ${LOOK} days to say yes or ask for one change.` }) : group("Ask for their results", el("div", { class: "kc-line-up" }, step("after", s.after, "days"), el("span", { text: `${s.after === 1 ? "day" : "days"} after each post` })),
                    s.after === usual ? null : `We suggest ${many(usual, "day")} for ${s.make === "any" ? "most posts" : `${/^[AEIOU]/.test(D.makes[s.make].one) ? "an" : "a"} ${D.makes[s.make].one}`}.`),
                clip(s) ? null : el("label", { class: "kp-check" }, el("input", { type: "checkbox", "data-f": "draft", checked: Boolean(s.draft) }), el("span", {}, el("b", { text: "Show me a draft before it goes up" }), s.draft ? el("small", { text: `You get ${LOOK} days to answer. No answer means yes.` }) : null)),
                more(D.only ? "Name and words" : "Name, people and words", D.only ? s.words ? "With words of its own" : s.name : `${mine.name}${s.words ? ", with words of its own" : ""}`,
                    field("kc-name", "Name of this stage", typed("kc-name", "name", s.name, { maxlength: "40" })),
                    D.only ? null : group("Who does it", chips(S.rows.map((x) => [x.id, x.name]).concat(S.rows.length < 8 ? [["new", "Different creators"]] : []), s.row, "row"), rest.length ? `The same people also do ${list(rest)}. One offer covers all of it.` : "They only do this stage."),
                    field("kc-words", "What to say in this stage", el("textarea", { id: "kc-words", rows: "2", maxlength: "600", "data-f": "words", placeholder: "Leave empty to use the brief", text: s.words })),
                    clip(s) ? null : group("Time to send their results", el("div", { class: "kc-line-up" }, step("send", s.send, "days to send them"), el("span", { text: s.send === 1 ? "day" : "days" })))),
                el("p", { class: "kc-acts" }, el("button", { type: "button", class: "ia-text", "data-do": "copy", text: D.only ? "Copy this post" : "Copy this stage" }), el("button", { type: "button", class: "ia-text is-quiet", "data-do": "cut", text: "Take it out" })));
        } else if (r && !D.only) {
            const jobs = of(r), found = S.rows.filter((x) => !x.own).length, from = !D.own && D.people.length ? group("Where they come from", chips([["0", "InstaKOL finds them"], ["1", "My own creators"]], r.own ? "1" : "0", "own"), r.own ? "You agree the fee with them and pay them yourself. It isn't part of this budget." : null) : null;
            parts.push(el("h2", { class: "kb-h", text: r.name || "Group" }), el("p", { class: "kc-hint", text: jobs.length ? `${list(jobs.map((x) => x.name))}${r.own ? "" : `, about ${money(each(r))} each`}` : "Nothing to do yet. Drag a stage onto their row." }));
            if (r.own) {
                const taken = new Set(S.rows.filter((x) => x !== r).flatMap((x) => x.who));
                parts.push(group("Who is in it", el("div", { class: "kc-people" }, D.people.map((p) => el("label", {}, el("input", { type: "checkbox", "data-who": String(p.id), checked: r.who.includes(p.id), disabled: taken.has(p.id) }), el("span", {}, el("strong", { text: p.name }), el("small", { text: taken.has(p.id) ? "In another group" : p.on })))))));
            } else {
                parts.push(el("div", { class: "kp-field" }, el("span", { class: "kc-label", text: "How many creators" }), r.n ? el("div", { class: "kc-line-up" }, step("n", r.n, "creators")) : null,
                    found === 1 ? el("label", { class: "kp-check" }, el("input", { type: "checkbox", "data-f": "auto", checked: !r.n }), el("span", { text: "As many as my budget buys" })) : null), group("Size", chips(D.sizes, r.size, "size")));
            }
            parts.push(more(from ? "Name, and where they come from" : "Name", r.own ? "Your own creators" : from ? "InstaKOL finds them" : r.name, field("kc-name", "Name of this group", typed("kc-name", "name", r.name, { maxlength: "40" })), from),
                el("p", { class: "kc-acts" }, el("button", { type: "button", class: "ia-text is-quiet", "data-do": "cut", text: "Take out this group" })));
        } else { parts.push(el("h2", { class: "kb-h", text: "Nothing picked" }), el("p", { class: "kc-hint", text: `Tap a ${D.only ? "post" : "stage or a group"} on the calendar to change it.` })); }
        box.replaceChildren(...parts.filter(Boolean));
    }

    // ------------------------------------------------------------ what it costs, and what to mind

    function tips() {
        const out = [];
        S.stages.forEach((s) => {
            if (!D.own && s.from < ready(s)) {
                const why = s.from >= D.lead && clip(s) ? "the video can be made" : s.from >= D.lead ? `a draft can be made and answered: ${MADE} days for creators, ${LOOK} for you, ${FIX} for a change` : D.ship ? "the product can arrive" : "there's time to answer";
                out.push([`${s.name} starts before ${why}.`, s.id, `Move it to ${say(ready(s))}`]);
            }
            if (!["story", "live", "clip"].includes(s.make) && s.after < 3) { out.push([`${s.name} is measured after ${many(s.after, "day")}. A post keeps collecting views for longer, so its results will look low.`]); }
        });
        S.rows.forEach((r) => {
            const list = of(r);
            if (D.only) { return; }
            if (!list.length) { out.push([`${r.name} have nothing to do yet.`]); }
            if (r.own && !r.who.length && list.length) { out.push([`Tick who is in ${r.name}.`]); }
            list.forEach((s, i) => {
                const next = list[i + 1];
                if (next && next.from <= s.to) { out.push([`${r.name}: ${s.name} and ${next.name} overlap on ${span(next.from, Math.min(s.to, next.to))}, and the same people do both. That's allowed.`]); }
            });
        });
        return out;
    }
    function sum() {
        const total = S.rows.reduce((t, r) => t + cost(r), 0), left = S.budget - total, bought = S.rows.filter((r) => !r.own && of(r).length), auto = bought.some((r) => !r.n), notes = tips();
        const heads = bought.reduce((t, r) => t + r.n, 0), views = S.stages.reduce((t, s) => { const r = row(s.row); return t + (r.own ? 0 : one(r, s.make)[1] * s.qty * r.n); }, 0), posts = S.stages.reduce((t, s) => t + (row(s.row).own ? 0 : s.qty * row(s.row).n), 0);
        if (D.only) {  // what one creator costs is a price, not a budget
            const price = S.stages.reduce((t, s) => t + D.costs[s.make] * s.qty * hours(s), 0), all = many(S.stages.reduce((t, s) => t + s.qty, 0), S.stages.every(clip) ? "video" : "post");
            $("kc-money").replaceChildren(...(price ? [el("p", { text: `${all} by ${D.only}` }), el("h2", { text: money(price) })] : []));
            const foot = $("kc-foot"); if (foot) { foot.replaceChildren(...(price ? [el("b", { text: money(price) }), el("small", { text: all })] : [el("b", { text: "Your calendar" })])); }
        } else if (D.own) { $("kc-money").replaceChildren(el("p", { text: "Your own creators: you agree the fee with each of them." })); } else {
            const bar = el("div", { class: "kc-split", "aria-hidden": "true" }, bought.filter(cost).map((r) => el("i", { style: `flex-grow:${cost(r)}`, text: r.name })), left > 0 && total && !auto ? el("i", { class: "is-left", style: `flex-grow:${left}`, text: "Left" }) : null, left < 0 ? el("i", { class: "is-over", style: `flex-grow:${-left}`, text: "Over" }) : null);
            const line = auto ? `As many creators as ${money(S.budget)} buys, at about ${money(bought.reduce((t, r) => t + each(r), 0))} each.`
                : left < 0 ? `${money(-left)} over. Use fewer or smaller creators, or raise the budget.` : left > total * 0.08 ? "What is left goes to stronger creators." : "";
            const facts = auto ? null : el("dl", {}, [["Creators", heads], ["Posts", posts], ["Views, about", views && short(views)]].filter(([, n]) => n).map(([what, n]) => el("div", {}, el("dt", { text: what }), el("dd", { text: String(n) }))));
            $("kc-money").replaceChildren(...[auto ? null : bar, facts, line ? el("p", { text: line }) : null].filter(Boolean));
            const foot = $("kc-foot"); if (foot) { foot.replaceChildren(el("b", { text: money(auto ? S.budget : total) }), el("small", { text: auto ? "As many as fit" : many(heads, "creator") })); }
        }
        const shape = JSON.stringify(outline(S)); all("[data-shape]").forEach((b) => b.setAttribute("aria-pressed", String(shape === SHAPED[b.dataset.shape])));
        $("kc-tips").replaceChildren(...(notes.length ? notes.slice(0, 5).map(([text, id, fix]) => el("li", {}, text, id ? " " : null, id ? el("button", { type: "button", "data-fix": id, text: fix }) : null)) : [el("li", { class: "is-ok", text: !S.stages.length ? `Add a ${D.only ? "post" : "stage"} to begin.` : D.only || left < 0 && !auto && !D.own ? "The dates are fine." : "Everything fits." })]));
        $("kc-undo").disabled = !past.length;
    }

    /** The whole plan as a list of who does what when. */
    function flow() {
        const rows = [], asks = (s) => s.from + s.after, them = D.only || "Creators";
        if (!D.own) { rows.push([0, 0, `You see the ${D.only ? "" : "creators and the "}price, and pay once for everything.`, "You"], [0, 2, D.only ? `${D.only} gets one offer for all of it. A no means your money comes back.` : "Each creator gets one offer with all their stages. A no goes to the next best fit, or that money comes back.", them]); }
        if (D.ship) { rows.push([2, 7, `You send the product to the ${D.only ? "address they give" : "addresses creators give"}.`, "You"]); }
        S.stages.forEach((s) => {
            const r = row(s.row), n = D.only ? 1 : people(r), who = D.only || (n ? many(n, "creator") : "Everyone");
            if (clip(s)) {
                rows.push([s.from, s.to, `${s.name}: ${who} ${n === 1 ? "sends" : "send"} you ${many(s.qty, "video")}${n === 1 ? "" : " each"}.`, them], [s.to, finish(s), `${s.name}: you say yes, or ask for one change. Then the videos are yours to post.`, "You"]);
                return;
            }
            if (s.draft) { rows.push([draftBy(s) - MADE, draftBy(s), `${s.name}: ${D.only ? `${D.only} sends a draft` : "creators send their drafts"}.`, them], [draftBy(s), s.from - 1, `${s.name}: you say yes, or ask for one change.`, "You"]); }
            rows.push([s.from, s.to, `${s.name}: ${who} ${n === 1 ? "posts" : "post"} ${made(s)}${n === 1 ? "" : " each"} and ${n === 1 ? "pastes" : "paste"} the link.`, them],
                [asks(s), finish(s), `${s.name}: results, asked ${many(s.after, "day")} after each post${s.make === "story" || s.make === "live" ? "" : " and checked against the public numbers"}.`, them]);
        });
        if (S.stages.length) { const end = Math.max(...S.stages.map(finish)); rows.push([end + 1, end + 1, S.stages.every(clip) ? "Every video is yours." : "The report is complete, with every stage side by side.", "InstaKOL"]); }
        $("kc-flow").replaceChildren(...rows.sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([a, b, text, who]) => el("tr", {}, el("td", { text: span(a, b) }), el("td", { text }), el("td", { text: who }))));
    }
    const below = () => { sum(); flow(); };
    const paint = () => { board(); edit(); below(); };

    // ------------------------------------------------------------ changing it

    function addRow(name = "New group") { const r = { id: fresh(), name, n: 3, size: "any", own: D.own, who: [] }; S.rows.forEach((x) => { if (!x.own && !x.n) { x.n = 3; } }); S.rows.push(r); return r; }
    function addStage(k, r, from) {
        const [name, kind, qty, len] = PARTS[k], list = of(r), start = clamp(from ?? (list.length ? Math.max(...list.map((s) => s.to)) + 3 : D.lead + 2), D.lead, 380);
        const s = { id: fresh(), row: r.id, name, make: kind, qty, from: start, to: start + len - 1, after: D.makes[kind].after, send: 3, draft: false, words: "", long: "" };
        S.stages.push(s); pick = s.id;
    }
    const near = () => { $("kc-scroll").scrollLeft = (stage(pick).from - 2) * W; };  // a new one can lie outside the picture
    const slide = (s, from) => { const len = s.to - s.from; s.from = clamp(from, D.lead, 390 - len); s.to = s.from + len; };

    const top = (key, s) => ({ qty: D.posts, after: s ? limit(s) : 0, send: 7, n: D.most }[key]);
    $("kc-edit").addEventListener("toggle", (ev) => { if (ev.target.id === "kc-more") { opened = ev.target.open; } }, true);

    form.addEventListener("click", (ev) => {
        const b = ev.target.closest("button");
        if (!b || !form.contains(b)) { return; }
        const d = b.dataset, s = stage(pick), r = row(pick), t = s || r;
        if (d.shape) { keep(); const c = read(D.shapes[d.shape]), was = fresh(); c.rows.forEach((x) => { x.id = `${was}${x.id}`; }); c.stages.forEach((x) => { x.id = `${was}${x.id}`; x.row = `${was}${x.row}`; }); S.rows = c.rows; S.stages = c.stages; pick = (S.stages[0] || S.rows[0]).id; paint(); } else if (d.do === "undo") {
            const was = past.pop();
            if (was) { S = JSON.parse(was); if (!stage(pick) && !row(pick)) { pick = (S.stages[0] || S.rows[0]).id; } paint(); }
        } else if (d.pick) { pick = d.pick; board(); edit(); } else if (d.new) { keep(); pick = addRow().id; paint(); } else if (d.fix) { keep(); slide(stage(d.fix), ready(stage(d.fix))); paint(); } else if (d.step && t) {
            keep();
            const [key, by] = d.step.split(":");
            t[key] = clamp(t[key] + Number(by), 1, top(key, s)); paint();
            const again = form.querySelector(`[data-step="${d.step}"]`); if (again) { again.focus(); }
        } else if (d.row && s) { keep(); s.row = d.row === "new" ? addRow().id : d.row; paint(); } else if (d.own && r) { keep(); r.own = d.own === "1"; if (!r.own) { r.who = []; r.n = r.n || 3; } paint(); } else if (d.size && r) { keep(); r.size = d.size; paint(); } else if (d.do === "copy" && s) {
            keep(); const len = s.to - s.from, copy = { ...s, id: fresh(), from: s.to + 3, to: s.to + 3 + len }; S.stages.push(copy); pick = copy.id; paint(); near();
        } else if (d.do === "cut" && t) {
            keep(); S.stages = S.stages.filter((x) => x !== t && x.row !== t.id); S.rows = S.rows.filter((x) => x !== t);
            if (!S.rows.length) { addRow("Main creators"); }
            pick = (S.stages[0] || S.rows[0]).id; paint();
        }
    });
    form.addEventListener("input", (ev) => {
        const x = ev.target, f = x.dataset.f, s = stage(pick), t = s || row(pick);
        if (!f || !t || f === "from" || f === "to") { return; }
        if (x.dataset.held !== pick + f) { keep(); x.dataset.held = pick + f; }  // one step back undoes a whole word, not a letter
        if (f === "make") { const film = clip(s); if (D.only && s.name === D.called[s.make]) { s.name = D.called[x.value]; } s.make = x.value; s.after = Math.min(D.makes[s.make].after, limit(s)); s.draft = clip(s) ? true : film ? false : s.draft; if (clip(s)) { s.send = 3; } if (!D.makes[s.make].long.some(([key]) => key === s.long)) { s.long = s.make === "live" ? "h1" : ""; } edit(); $("kc-make").focus(); } else if (f === "auto") { t.n = x.checked ? 0 : 3; edit(); } else { t[f] = f === "draft" ? x.checked : x.value; }
        board(); below();
        if (f === "name") { form.querySelector("#kc-edit h2").textContent = x.value || (s ? "Stage" : "Group"); }
    });
    form.addEventListener("change", (ev) => {
        const x = ev.target, s = stage(pick), r = row(pick), f = x.dataset.f;
        if (x.dataset.num && (s || r)) { const t = s || r, key = x.dataset.num; keep(); t[key] = clamp(parseInt(x.value, 10) || t[key], 1, top(key, s)); paint(); } else if (x.id === "kc-budget") { keep(); S.budget = clamp(Number(x.value.replace(/[^\d.]/g, "")) || 0, 0, 1e6); x.value = S.budget.toLocaleString("en-MY", { maximumFractionDigits: 0 }); sum(); } else if (x.dataset.who && r) {
            keep(); const id = Number(x.dataset.who); r.who = x.checked ? r.who.concat(id) : r.who.filter((w) => w !== id); board(); below();
        } else if (s && (f === "from" || f === "to") && x.value) {
            keep(); const v = clamp(toDay(x.value), 0, 395);
            if (f === "from") { s.from = v; s.to = Math.max(s.to, v); } else { s.to = Math.max(v, s.from); }
            paint();
        }
    });

    // ------------------------------------------------------------ dragging: a block, its edges, the wait behind it, or a new stage from the list

    const over = (selector, y) => all(selector).find((q) => { const b = q.getBoundingClientRect(); return y >= b.top && y < b.bottom; });
    function drag(move, done) {
        const go = (ev) => { move(ev); ev.preventDefault(); };
        const end = (ev) => { removeEventListener("pointermove", go); removeEventListener("pointerup", end); removeEventListener("pointercancel", end); all(".is-to").forEach((x) => x.classList.remove("is-to")); done(ev); };
        addEventListener("pointermove", go, { passive: false }); addEventListener("pointerup", end); addEventListener("pointercancel", end);
    }
    $("kc-grid").addEventListener("pointerdown", (e) => {
        const b = e.target.closest("[data-s]");
        if (e.button || !b) { return; }
        const box = $("kc-scroll"), x0 = e.clientX, scrolled = box.scrollLeft, s = stage(b.dataset.s), how = e.target.dataset.h || (b.classList.contains("kc-tail") ? "none" : "move"), was = { ...s };
        let moved = false;
        keep(); pick = s.id;
        drag((ev) => {
            const dx = Math.round((ev.clientX - x0 + box.scrollLeft - scrolled) / W);
            if (!moved && !dx && Math.abs(ev.clientY - e.clientY) < 8) { return; }
            moved = true;
            if (how === "move") {
                Object.assign(s, { from: was.from, to: was.to }); slide(s, was.from + dx);
                const r = over(".kc-row[data-r]", ev.clientY); if (r) { s.row = r.dataset.r; }
                board();
                const extra = over("#kc-new", ev.clientY); if (extra) { extra.classList.add("is-to"); } else if (s.row !== was.row) { form.querySelector(`.kc-row[data-r="${s.row}"]`).classList.add("is-to"); }
            } else {
                if (how === "a") { s.from = clamp(was.from + dx, Math.min(D.lead, was.from), s.to); } else if (how === "b") { s.to = clamp(was.to + dx, s.from, 395); } else if (how === "t") { s.after = clamp(was.after + dx, 1, limit(s)); }
                board();
            }
            sum();
        }, (ev) => {
            if (moved && how === "move" && over("#kc-new", ev.clientY)) { s.row = addRow().id; }
            if (!moved) { past.pop(); }
            paint();
            const again = form.querySelector(`.kc-bar[data-s="${s.id}"]`); if (again) { again.focus({ preventScroll: true }); }
        });
    });
    const kinds = (show) => { $("kc-kinds").hidden = !show; $("kc-add").setAttribute("aria-expanded", String(show)); };
    $("kc-kinds").addEventListener("pointerdown", (e) => {
        const b = e.target.closest("[data-part]");
        if (!b || e.button) { return; }
        let ghost = null;
        const k = Number(b.dataset.part);
        drag((ev) => {
            if (!ghost && Math.hypot(ev.clientX - e.clientX, ev.clientY - e.clientY) < 7) { return; }
            if (!ghost) { ghost = el("div", { class: "kc-ghost", text: PARTS[k][0] }); document.body.append(ghost); }
            ghost.style.left = `${ev.clientX}px`; ghost.style.top = `${ev.clientY}px`;
            all(".is-to").forEach((x) => x.classList.remove("is-to"));
            const target = over(".kc-row[data-r]", ev.clientY) || over("#kc-new", ev.clientY); if (target) { target.classList.add("is-to"); }
        }, (ev) => {
            if (!ghost) { return; }  // a tap: the click below adds it
            ghost.remove(); b.dataset.dragged = "1"; setTimeout(() => { delete b.dataset.dragged; }, 60);
            const r = over(".kc-row[data-r]", ev.clientY), extra = over("#kc-new", ev.clientY);
            if (ev.type === "pointercancel" || (!r && !extra)) { return; }
            const lane = form.querySelector(".kc-top .kc-lane").getBoundingClientRect(); keep(); addStage(k, r ? row(r.dataset.r) : addRow(), Math.floor((ev.clientX - lane.left) / W) - 1); kinds(false); paint();
        });
    });
    $("kc-kinds").addEventListener("click", (e) => {  // tapped, or pressed with the keyboard
        const b = e.target.closest("[data-part]");
        if (!b || b.dataset.dragged) { return; }
        const s = stage(pick); keep(); addStage(Number(b.dataset.part), s ? row(s.row) : row(pick) || S.rows[0]); kinds(false); paint(); near();
        $("kc-add").focus();
    });
    $("kc-add").addEventListener("click", () => kinds($("kc-kinds").hidden));
    $("kc-grid").addEventListener("keydown", (e) => {
        const dx = { ArrowLeft: -1, ArrowRight: 1 }[e.key] || 0, dy = { ArrowUp: -1, ArrowDown: 1 }[e.key] || 0, s = stage(e.target.dataset.s);
        if (!s || !(dx || dy || e.key === "Delete")) { return; }
        e.preventDefault(); keep(); pick = s.id;
        if (e.key === "Delete") { S.stages = S.stages.filter((x) => x !== s); pick = (S.stages[0] || S.rows[0]).id; paint(); return; }
        if (dx && e.shiftKey) { s.to = clamp(s.to + dx, s.from, 395); } else if (dx) { slide(s, s.from + dx); }
        if (dy) { s.row = S.rows[clamp(S.rows.findIndex((r) => r.id === s.row) + dy, 0, S.rows.length - 1)].id; }
        paint(); form.querySelector(`.kc-bar[data-s="${s.id}"]`).focus();
    });

    form.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && ev.target.matches("input")) { ev.preventDefault(); ev.target.blur(); } });  // Enter finishes a field, it doesn't send the page

    // ------------------------------------------------------------ sending it

    form.addEventListener("submit", () => {
        form.elements.calendar.value = JSON.stringify({ budget: S.budget, rows: S.rows, stages: S.stages.map((s) => ({ ...s, from: toIso(s.from), to: toIso(s.to) })) });
        dirty = false;
    });
    addEventListener("beforeunload", (ev) => { if (dirty) { ev.preventDefault(); } });

    $("kc-kinds").append(...PARTS.map(([name, kind], k) => el("button", { type: "button", "data-part": String(k), text: D.only ? `${name}, ${money(D.costs[kind])}${kind === "live" ? " an hour" : ""}` : name })));
    form.classList.add("is-live");
    $("kc-how").hidden = false;
    if (!S.stages.length || D.only && S.stages.length === 1) { kinds(true); }  // from one post of one creator the way here is "Add another post"
    let wide = 0;
    new ResizeObserver(() => { const now = $("kc-scroll").clientWidth; if (now !== wide) { wide = now; board(); } }).observe($("kc-scroll"));
    paint();
    const start = Math.min(...S.stages.map((s) => s.from), 400) * W, seen = $("kc-scroll").clientWidth - 190;
    if (S.stages.length && start > seen * 0.6) { $("kc-scroll").scrollLeft = start - 2 * W; }  // on a phone the first stage can be off to the right
})();
