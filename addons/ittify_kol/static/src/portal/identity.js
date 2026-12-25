// Showing who you are. It finds the card in the picture by itself, then asks for a look up, down and to a side.
// Nothing this script believes counts: it only picks good moments. The server looks at every picture again (identity/engine.py) and says where to look next.
(function () {
    "use strict";
    const base = "/my/kol/identity";

    // While the pictures are compared: go on as soon as there's an answer.
    const wait = document.querySelector("[data-ki-wait]");
    if (wait) {
        let left = 90;
        const look = async () => {
            if (!left--) { return; }
            try { if ((await (await fetch(`${base}/state`, { credentials: "same-origin" })).json()).state !== wait.dataset.kiWait) { location.reload(); return; } } catch (_gone) { /* the next look may do better */ }
            setTimeout(look, left > 70 ? 700 : 2000);
        };
        setTimeout(look, 700);
    }

    // Photos instead: the name of a chosen photo stands where it said "choose".
    const files = document.querySelector("[data-ki-files]");
    if (files) {
        files.querySelectorAll("input[type=file]").forEach((input) => input.addEventListener("change", () => {
            const said = input.closest("label").querySelector("[data-ki-name]");
            said.dataset.was = said.dataset.was || said.textContent;
            said.textContent = input.files[0] ? input.files[0].name : said.dataset.was;
            input.closest("label").classList.toggle("is-in", Boolean(input.files[0]));
        }));
        files.addEventListener("submit", () => { files.querySelector("button[type=submit]").disabled = true; });
    }

    // Links in Instagram, TikTok and the like open inside the app, and many of those don't give a page the camera.
    const inside = /Instagram|FBA[NV]|FB_IAB|TikTok|musical_ly|Bytedance|MicroMessenger|xhsdiscover|Line\/|; wv\)/i.test(navigator.userAgent), able = Boolean(window.fetch && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    if (files && inside && !able) { files.querySelector("[data-ki-app]").hidden = false; }

    const root = document.querySelector("[data-ki]");
    if (!root || !files || !able) { return; }

    const $ = (what) => root.querySelector(what), stage = $("[data-ki-stage]"), video = $("video"), still = $(".ki-still"), frame = $(".ki-frame"), circle = $(".ki-face"), ring = $(".ki-face svg");
    const say = $(".ki-say"), tip = $(".ki-tip"), take = $("[data-ki-take]"), lamp = $("[data-ki-lamp]"), bars = $(".ki-bars"), check = $("[data-ki-check]"), opener = $("[data-ki-open]"), title = document.querySelector(".ki-title");
    const words = {};
    root.querySelectorAll("[data-w]").forEach((p) => { words[p.dataset.w] = p.textContent.trim(); });
    const passport = root.dataset.kind === "passport", calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
    let todo = root.dataset.wants.split(" ").filter(Boolean), stream = null, facing = "", round = 0, points = null;

    files.hidden = true;
    root.hidden = false;
    $("[data-ki-plain]").addEventListener("click", () => { round += 1; stop(); root.hidden = true; files.hidden = false; files.scrollIntoView({ block: "center" }); });

    // Whoever looks up or down hardly sees the page: a buzz and a quiet note say that it's done. An iPhone never buzzes.
    let sound = null;
    function done(...tones) {
        if (navigator.vibrate) { try { navigator.vibrate(30 * tones.length); } catch (_no) { /* not allowed */ } }
        if (!sound || sound.state !== "running") { return; }
        tones.forEach((tone, i) => {
            const at = sound.currentTime + i * 0.12, note = sound.createOscillator(), loud = sound.createGain();
            note.frequency.value = tone;
            loud.gain.setValueAtTime(0.0001, at);
            loud.gain.exponentialRampToValueAtTime(0.08, at + 0.015);
            loud.gain.exponentialRampToValueAtTime(0.0001, at + 0.24);
            note.connect(loud).connect(sound.destination);
            note.start(at);
            note.stop(at + 0.26);
        });
    }

    // ------------------------------------------------------------ what everybody reads

    function tell(word, more) {
        const text = words[word] || word || "";
        if (say.textContent !== text) { say.textContent = text; }
        const small = more ? words[more] || more : "";
        if (tip.textContent !== small) { tip.textContent = small; }
    }

    const parts = root.dataset.wants.split(" ").filter(Boolean);
    function progress(now) {
        bars.replaceChildren(...parts.map((part) => { const bar = document.createElement("i"); bar.className = !todo.includes(part) ? "is-done" : part === now ? "is-now" : ""; return bar; }));
    }

    function show(what) {
        stage.classList.remove("is-ready", "is-card", "is-page", "is-face", "is-still");
        stage.classList.add(what);
        if (what === "is-card" && passport) { stage.classList.add("is-page"); }
        take.hidden = what !== "is-card";
    }

    function trouble(error) {
        stop();
        show("is-ready");
        const name = error && error.name, lost = Boolean(error && error.lost);
        tell("", "");
        const box = $(".ki-open p");
        box.textContent = words[lost ? "lost" : inside ? "inside" : name === "NotAllowedError" || name === "SecurityError" ? "refused" : "nocamera"];
        box.setAttribute("role", "alert");
        $(".ki-open small").hidden = true;
        if (lost) { return; }  // the button goes on where they were
        files.hidden = false;
        $(".ki-else").hidden = true;
    }

    // ------------------------------------------------------------ the camera

    function stop() {
        if (stream) { stream.getTracks().forEach((track) => track.stop()); }
        stream = null;
        facing = "";
    }

    async function camera(which) {
        if (stream && facing === which && stream.getVideoTracks()[0].readyState === "live") { return; }
        stop();
        const size = which === "user" ? { width: { ideal: 1280 }, height: { ideal: 960 } } : { width: { ideal: 1920 }, height: { ideal: 1080 } };
        stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: which }, ...size } });
        facing = which;
        video.srcObject = stream;
        await video.play().catch(() => {});
        for (let i = 0; i < 60 && !video.videoWidth; i++) { await sleep(50); }
        const track = stream.getVideoTracks()[0], can = track.getCapabilities ? track.getCapabilities() : {}, has = track.getSettings ? track.getSettings() : {};
        lamp.hidden = !(which === "environment" && can.torch);
        if (which === "environment") {  // many phones can't focus on a card that fills the picture: from a little further away, with the lens drawn closer, they can
            const wanted = {};
            if (can.zoom && can.zoom.max) { wanted.zoom = Math.min(can.zoom.max, (has.zoom || can.zoom.min || 1) * 1.5); }
            if (can.focusMode && can.focusMode.includes("continuous")) { wanted.focusMode = "continuous"; }
            if (Object.keys(wanted).length) { await track.applyConstraints({ advanced: [wanted] }).catch(() => {}); }
        }
    }

    lamp.addEventListener("click", () => {
        const on = lamp.getAttribute("aria-pressed") !== "true";
        lamp.setAttribute("aria-pressed", on);
        if (stream) { stream.getVideoTracks()[0].applyConstraints({ advanced: [{ torch: on }] }).catch(() => {}); }
    });
    window.addEventListener("pagehide", stop);

    // Where something on the page is in the camera's picture: the video fills the stage and is cut off at two sides. A face is shown larger than it's sent: what
    // is around it, a hand or the edge of a phone, says as much as the face.
    const LARGER = 1.45;
    function spot(element, grow) {
        const s = stage.getBoundingClientRect(), r = element.getBoundingClientRect(), vw = video.videoWidth, vh = video.videoHeight, k = Math.max(s.width / vw, s.height / vh) * (stage.classList.contains("is-face") ? LARGER : 1);
        const w = r.width / k, h = r.height / k, x = (r.left - s.left - (s.width - vw * k) / 2) / k, y = (r.top - s.top - (s.height - vh * k) / 2) / k;
        const left = Math.max(0, x - w * grow), top = Math.max(0, y - h * grow);
        return { x: left, y: top, w: Math.min(vw, x + w * (1 + grow)) - left, h: Math.min(vh, y + h * (1 + grow)) - top };
    }

    function picture(place, longest, quality) {
        const k = Math.min(1, longest / Math.max(place.w, place.h)), paper = document.createElement("canvas");
        paper.width = Math.round(place.w * k);
        paper.height = Math.round(place.h * k);
        paper.getContext("2d").drawImage(video, place.x, place.y, place.w, place.h, 0, 0, paper.width, paper.height);
        return { paper, file: new Promise((done) => paper.toBlob(done, "image/jpeg", quality)) };
    }

    async function send(to, fields) {
        for (let turn = 0; ; turn++) {
            const form = new FormData();
            form.append("csrf_token", root.dataset.csrf);
            Object.entries(fields).forEach(([name, value]) => [].concat(value).forEach((one) => (one instanceof Blob ? form.append(name, one, `${name}.jpg`) : form.append(name, one))));
            try {
                const answer = await fetch(base + to, { method: "POST", body: form, credentials: "same-origin" });
                if (answer.redirected) { location.reload(); return new Promise(() => {}); }  // signed out meanwhile
                if (!answer.ok && answer.status !== 413) { throw new Error(String(answer.status)); }
                const said = await answer.json();
                if (said.error) { throw Object.assign(new Error(said.error), { said: true }); }
                return said;
            } catch (error) {
                if (error.said) { throw error; }
                if (turn > 3) { throw Object.assign(new Error("offline"), { lost: true }); }
                tell("sending", "offline");
                await sleep(1200 * (turn + 1));
            }
        }
    }

    // ------------------------------------------------------------ the card

    const SW = 448, SH = 288, small = document.createElement("canvas"), pen = small.getContext("2d", { willReadFrequently: true });
    small.width = SW;
    small.height = SH;
    const GROW = 0.08, EDGE = GROW / (1 + 2 * GROW);  // where the frame's edge lies in the small picture

    // How the card lies in the frame: which sides are there, how sharp and how still it is, light and shine.
    function reading(before) {
        const place = spot(frame, GROW);
        pen.drawImage(video, place.x, place.y, place.w, place.h, 0, 0, SW, SH);
        const raw = pen.getImageData(0, 0, SW, SH).data, grey = new Uint8Array(SW * SH);
        let sum = 0, shine = 0;
        for (let i = 0, j = 0; i < raw.length; i += 4, j++) { const g = (raw[i] * 77 + raw[i + 1] * 150 + raw[i + 2] * 29) >> 8; grey[j] = g; sum += g; if (g > 250) { shine++; } }
        const side = (upright, near) => {  // a side counts when a line runs along most of it, close to where the frame is
            const long = upright ? SH : SW, across = upright ? SW : SH, middle = Math.round(near * across), reach = Math.round(0.065 * across), at = (a, l) => grey[upright ? l * SW + a : a * SW + l];
            let good = 0;
            for (let part = 0; part < 4; part++) {
                const from = Math.round(long * (0.16 + part * 0.17)), to = Math.round(long * (0.16 + (part + 1) * 0.17));
                let best = 0, all = 0, count = 0;
                for (let a = Math.max(2, middle - reach); a <= Math.min(across - 3, middle + reach); a++) {
                    let line = 0;
                    for (let l = from; l < to; l += 2) { line += at(a + 2, l) - at(a - 2, l); }
                    line = Math.abs(line) / ((to - from) / 2);
                    all += line;
                    count++;
                    if (line > best) { best = line; }
                }
                if (best > 9 && best > 2 * (all / count)) { good++; }
            }
            return good >= 3;
        };
        let sharp = 0, moved = 0, n = 0;
        for (let y = 40; y < SH - 40; y += 2) {
            for (let x = 40; x < SW - 40; x += 2) {
                const i = y * SW + x, l = 4 * grey[i] - grey[i - 1] - grey[i + 1] - grey[i - SW] - grey[i + SW];
                sharp += l * l;
                if (before) { moved += Math.abs(grey[i] - before[i]); }
                n++;
            }
        }
        return { grey, sides: [side(false, EDGE), side(true, 1 - EDGE), side(false, 1 - EDGE), side(true, EDGE)], light: sum / grey.length, shine: shine / grey.length, sharp: sharp / n, moved: before ? moved / n : 99 };
    }

    // Whether two small pictures show the same side of a card.
    function alike(a, b) {
        const thumb = (grey) => { const out = []; for (let y = 24; y < SH - 24; y += 24) { for (let x = 24; x < SW - 24; x += 24) { let s = 0; for (let v = 0; v < 24; v += 6) { for (let u = 0; u < 24; u += 6) { s += grey[(y + v) * SW + x + u]; } } out.push(s / 16); } } return out; };
        const p = thumb(a), q = thumb(b), mean = (v) => v.reduce((s, x) => s + x, 0) / v.length, mp = mean(p), mq = mean(q);
        let pq = 0, pp = 0, qq = 0;
        p.forEach((x, i) => { pq += (x - mp) * (q[i] - mq); pp += (x - mp) ** 2; qq += (q[i] - mq) ** 2; });
        return pq / Math.sqrt(pp * qq + 1e-6) > 0.8;
    }

    let last = null;  // the front, so that it isn't taken for the back
    async function card(which, mine) {
        await camera("environment");
        show("is-card");
        still.hidden = true;
        const ask = passport ? "passport" : which, sides = frame.querySelectorAll("i"), began = performance.now();
        tell(ask);
        let before = null, steady = 0, best = 0, pressed = false, seen;
        const press = () => { pressed = true; };
        take.addEventListener("click", press);
        for (;;) {
            await sleep(70);
            if (mine !== round) { take.removeEventListener("click", press); return false; }
            if (!video.videoWidth || document.hidden) { continue; }
            seen = reading(before);
            before = seen.grey;
            const time = performance.now() - began, there = seen.sides.filter(Boolean).length, same = which === "back" && last && alike(last, seen.grey);
            sides.forEach((side, i) => side.classList.toggle("is-on", seen.sides[i] && !same));
            best = Math.max(best * 0.985, seen.sharp);
            const enough = there === 4 || (there === 3 && time > 4000) || (there >= 2 && time > 9000), clear = seen.sharp > 45 && seen.sharp > 0.72 * best, quiet = seen.moved < 7;
            steady = enough && clear && quiet && !same && seen.light > 45 && seen.shine < 0.1 ? steady + 1 : 0;
            if (pressed || steady >= 5) { break; }
            if (steady) { tell("still"); } else if (same) { tell("turn"); } else if (seen.light < 45) { tell(ask, "dark"); } else if (there >= 2 && seen.shine > 0.1) { tell(ask, "shine"); } else if (enough && !clear && time > 2500) { tell(ask, "blur"); } else if (time > 7000) { tell(ask, there < 2 ? "nearer" : "tap"); } else { tell(ask); }
        }
        take.removeEventListener("click", press);
        const shot = picture(spot(frame, 0.13), 2000, 0.92), whole = spot(stage, 0);
        const view = picture(whole, 1200, 0.8).paper;
        still.width = view.width;
        still.height = view.height;
        still.getContext("2d").drawImage(view, 0, 0);
        still.hidden = false;
        stage.classList.add("is-still");
        sides.forEach((side) => side.classList.add("is-on"));
        done(660);
        tell("got");
        last = seen.grey;
        const file = await shot.file;
        await send("/picture", { what: which, how: "camera", picture: file });
        await sleep(450);
        todo = todo.filter((one) => one !== which);
        return true;
    }

    async function turn() {
        const box = $(".ki-turn");
        box.hidden = false;
        tell("turn");
        await sleep(calm ? 1100 : 1500);
        box.hidden = true;
        sides_off();
    }
    function sides_off() { frame.querySelectorAll("i").forEach((side) => side.classList.remove("is-on")); }

    // ------------------------------------------------------------ the face

    const TICKS = 72, lines = [];
    for (let i = 0; i < TICKS; i++) {
        const line = document.createElementNS("http://www.w3.org/2000/svg", "path"), a = (i / TICKS) * 2 * Math.PI, x = Math.sin(a), y = -Math.cos(a);
        line.setAttribute("d", `M${(200 + 178 * x).toFixed(1)} ${(200 + 178 * y).toFixed(1)}L${(200 + 196 * x).toFixed(1)} ${(200 + 196 * y).toFixed(1)}`);
        ring.append(line);
        lines.push(line);
    }
    const WAY = { up: 0, right: 90, down: 180, left: 270 }, filled = new Set();  // the picture is a mirror: their left is on the left

    function draw(step, share) {
        lines.forEach((line, i) => {
            const at = (i / TICKS) * 360, off = step in WAY ? Math.abs(((at - WAY[step] + 540) % 360) - 180) : 999;
            line.classList.toggle("is-on", filled.has(i));
            line.classList.toggle("is-now", !filled.has(i) && off <= 48 * share);
            line.classList.toggle("is-way", !filled.has(i) && off <= 48);
        });
    }
    function fill(step) {
        lines.forEach((_line, i) => { const at = (i / TICKS) * 360; if (!(step in WAY) || Math.abs(((at - WAY[step] + 540) % 360) - 180) <= 48) { if (step in WAY || step === "again") { filled.add(i); } } });
        draw("", 0);
    }

    // The model that finds the points of a face, in the browser. It never sends anything anywhere: its files come from us.
    async function load() {
        if (!window.WebAssembly) { return null; }
        const from = `${location.origin}${root.dataset.lib}`, v = `?v=${root.dataset.v}`;
        const { FaceLandmarker } = await import(`${from}/vision_bundle.mjs${v}`);
        return FaceLandmarker.createFromOptions({ wasmLoaderPath: `${from}/vision_wasm_internal.js${v}`, wasmBinaryPath: `${from}/vision_wasm_internal.wasm${v}` },
            { baseOptions: { modelAssetPath: `${from}/face_landmarker.task${v}` }, runningMode: "VIDEO", numFaces: 2, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true });
    }

    let clock = 0;
    function face(from) {
        clock = Math.max(clock + 1, performance.now());  // the model stops for good when two pictures have the same time
        const said = points.detectForVideo(from || video, clock);
        if (!said.faceLandmarks.length) { return null; }
        const deg = 180 / Math.PI, wide = (marks) => Math.abs(marks[454].x - marks[234].x), order = said.faceLandmarks.map((_m, i) => i).sort((a, b) => wide(said.faceLandmarks[b]) - wide(said.faceLandmarks[a]));
        const marks = said.faceLandmarks[order[0]], m = said.facialTransformationMatrixes[order[0]].data, shapes = said.faceBlendshapes[order[0]].categories, shut = (name) => (shapes.find((s) => s.categoryName === name) || { score: 0 }).score;
        return {
            x: ((marks[234].x + marks[454].x) / 2) * video.videoWidth, y: ((marks[10].y + marks[152].y) / 2) * video.videoHeight, wide: Math.hypot(marks[454].x - marks[234].x, (marks[454].y - marks[234].y) * (video.videoHeight / video.videoWidth)) * video.videoWidth,
            tall: Math.abs(marks[152].y - marks[10].y) * video.videoHeight, up: -Math.atan2(m[6], m[10]) * deg, left: Math.atan2(-m[2], Math.hypot(m[0], m[1])) * deg, roll: Math.atan2(m[1], m[0]) * deg,
            shut: Math.min(shut("eyeBlinkLeft"), shut("eyeBlinkRight")), others: order.length > 1 && wide(said.faceLandmarks[order[1]]) > 0.5 * wide(marks),
        };
    }

    const dot = document.createElement("canvas"), brush = dot.getContext("2d", { willReadFrequently: true });
    dot.width = dot.height = 16;
    function light(f) {
        const s = f.wide * 0.6;
        brush.drawImage(video, Math.max(0, f.x - s / 2), Math.max(0, f.y - s / 2), s, s, 0, 0, 16, 16);
        const raw = brush.getImageData(0, 0, 16, 16).data;
        let sum = 0;
        for (let i = 0; i < raw.length; i += 4) { sum += (raw[i] * 77 + raw[i + 1] * 150 + raw[i + 2] * 29) >> 8; }
        return sum / 256;
    }

    async function frames(count, gap) {
        const whole = { x: 0, y: 0, w: video.videoWidth, h: video.videoHeight }, out = [];
        for (let i = 0; i < count; i++) { if (i) { await sleep(gap); } out.push(picture(whole, 1280, 0.88).file); }
        return Promise.all(out);
    }

    const FAR = { up: 11.5, down: 11.5, left: 16, right: 16 };  // degrees. The server wants 9 and 12 (NEED in engine.py)
    async function live(mine) {
        await camera("user");
        show("is-face");
        still.hidden = true;
        filled.clear();
        draw("", 0);
        tell("loading");
        const label = stream.getVideoTracks()[0].label || "";
        try { points = await ready; } catch (_no) { points = null; }
        if (mine !== round) { return false; }
        let step = (await send("/look", { camera: label })).next, rest = null;
        while (step) {
            let pictures;
            try { pictures = points ? await follow(step, rest, mine) : await count(step, mine); } catch (_tired) { points = null; pictures = await count(step, mine); }  // the model gave up on this phone: by the clock then
            if (!pictures) { return false; }
            if (step === "straight" && pictures.rest) { rest = pictures.rest; }
            fill(step);
            done(784);
            tell("got");
            step = (await send("/look", { step, frame: pictures.files })).next;
        }
        tell("seen");
        done(784, 1047);
        stage.classList.add("is-full");
        await sleep(calm ? 500 : 900);
        todo = todo.filter((one) => one !== "live");
        return true;
    }

    // Until they look where they were asked, and for as long as it takes.
    async function follow(step, rest, mine) {
        const began = performance.now(), past = [], held = [], turned = (f) => ({ up: f.up - rest.up, down: rest.up - f.up, left: f.left - rest.left, right: rest.left - f.left })[step] / FAR[step];
        let bright = 128, turnNo = 0, seen = false, gone = 0, first = 0;
        for (;;) {
            await new Promise((next) => requestAnimationFrame(next));
            if (mine !== round) { return null; }
            if (document.hidden || !video.videoWidth) { await sleep(120); continue; }
            const f = face(), now = performance.now(), time = now - began, place = spot(circle, 0);
            if (!f) {
                if (held.length) { return { files: await Promise.all(held) }; }
                past.length = 0;
                gone = gone || now;
                if (now - gone > 350) { draw(step, 0); tell(step, step in WAY && seen ? "toofar" : "circle"); }  // hair or an ear is all that's left of somebody who turned too far
                continue;
            }
            gone = 0;
            seen = true;
            if (turnNo++ % 8 === 0) { bright = light(f); }
            const off = Math.hypot(f.x - place.x - place.w / 2, f.y - place.y - place.h / 2) / place.w, size = Math.max(f.wide, f.tall * 0.8) / place.w;
            const wrong = f.others ? "alone" : bright < 50 ? "light" : size < 0.4 ? "close" : size > 0.92 ? "far" : off > (step in WAY ? 0.36 : 0.24) ? "circle" : "";
            if (wrong && !(step in WAY && ["circle", "close"].includes(wrong) && time < 3000)) {
                if (held.length) { return { files: await Promise.all(held) }; }
                past.length = 0;
                draw(step, 0);
                tell(step, wrong);
                continue;
            }
            if (!(step in WAY)) {
                const straight = rest ? Math.abs(f.up - rest.up) < 8 && Math.abs(f.left - rest.left) < 9 : Math.abs(f.left) < 11 && Math.abs(f.up) < 20 && Math.abs(f.roll) < 16;
                past.push(f);
                if (past.length > 9) { past.shift(); }
                const spread = (key) => Math.max(...past.map((p) => p[key])) - Math.min(...past.map((p) => p[key]));
                if (straight && f.shut > 0.5) { tell(step, "eyes"); past.length = 0; continue; }
                tell(step, straight ? "still" : "");
                if (straight && past.length > 8 && spread("up") < 5 && spread("left") < 5) {
                    const mean = (key) => past.reduce((sum, p) => sum + p[key], 0) / past.length;
                    return { files: await frames(3, 90), rest: { up: mean("up"), left: mean("left") } };
                }
                continue;
            }
            // They look somewhere. The picture is taken on the way and measured itself: a quick head is somewhere else by the time a phone has counted.
            const far = turned(f), share = Math.max(0, Math.min(1, far));
            draw(step, share);
            tell(step, far < -0.6 && time > 700 ? "other" : share > 0.55 && time > 1200 ? "more" : time > 3500 ? "head" : "");
            if (share >= (time > 9000 ? 0.86 : 1) && now - first > 110) {
                const taken = picture({ x: 0, y: 0, w: video.videoWidth, h: video.videoHeight }, 1280, 0.88), again = face(taken.paper);
                if (again && turned(again) >= 0.86) { held.push(taken.file); first = now; }
            } else if (held.length && share < 0.86) { return { files: await Promise.all(held) }; }
            if (held.length > 1) { return { files: await Promise.all(held) }; }
        }
    }

    // Where the model can't run (old phones): a moment for each look, drawn around the circle.
    async function count(step, mine) {
        tell(step, step in WAY ? "head" : "circle");
        for (let i = 1; i <= 24; i++) { await sleep(110); if (mine !== round) { return null; } draw(step in WAY ? step : "", i / 24); }
        return { files: await frames(3, 200) };
    }

    // ------------------------------------------------------------ from the first picture to the last

    // What stands on the card is read while they go on. This waits for it, and says which side has to be taken again.
    async function answer(mine) {
        for (let i = 0, away = 0; i < 60; i++) {
            let said = {};
            try { said = await (await fetch(`${base}/state`, { credentials: "same-origin" })).json(); away = 0; } catch (_gone) { away += 1; }
            if (mine !== round) { return null; }
            if (away > 12) { throw Object.assign(new Error("offline"), { lost: true }); }
            if (away > 1) { tell("reading", "offline"); await sleep(1000); continue; }
            const steps = said.steps || {}, busy = Object.values(steps).some((s) => s.state === "reading");
            if (said.state && !busy) { return said; }
            if (!said.state || i === 2) { tell("reading"); }
            await sleep(i < 20 ? 400 : 1500);
        }
        return { wants: [], steps: {} };
    }

    let ready = null;
    async function go() {
        const mine = ++round;
        try {
            if (title) { title.hidden = true; }
            const again = document.querySelector(".ki-again");
            if (again) { again.hidden = true; }
            ready = ready || load();
            ready.catch(() => {});
            for (;;) {
                while (todo.length) {
                    const now = todo[0];
                    progress(now);
                    if (now === "live") { if (!(await live(mine))) { return; } continue; }
                    if (!(await card(now, mine))) { return; }
                    if (todo[0] === "back") { await turn(); }
                }
                progress("");
                show("is-still");
                tell("reading");
                const said = await answer(mine);
                if (!said) { return; }
                if (said.wants && said.wants.length) {  // one side couldn't be read: that one again
                    todo = said.wants;
                    last = null;
                    sides_off();
                    await camera(todo[0] === "live" ? "user" : "environment");
                    show(todo[0] === "live" ? "is-face" : "is-card");
                    still.hidden = true;
                    const why = (said.steps[todo[0]] || {}).words;
                    if (why) { tell(why); await sleep(2600); }
                    continue;
                }
                stop();
                stage.hidden = true;
                $(".ki-else").hidden = true;
                const phone = $(".ki-phone");
                if (phone) { phone.hidden = true; }
                check.elements.name.value = said.name || "";
                check.elements.number.value = said.number || "";
                check.hidden = false;
                if (said.name && said.number) { check.querySelector("button").focus({ preventScroll: true }); } else { (said.name ? check.elements.number : check.elements.name).focus(); }
                check.addEventListener("submit", () => { check.querySelector("button").disabled = true; });
                return;
            }
        } catch (error) {
            if (mine !== round) { return; }
            if (error.said) { stop(); show("is-ready"); $(".ki-open p").textContent = error.message; $(".ki-open p").setAttribute("role", "alert"); todo = root.dataset.wants.split(" ").filter(Boolean); return; }
            trouble(error);
        }
    }

    progress(todo[0]);
    opener.addEventListener("click", () => {
        try { sound = sound || new (window.AudioContext || window.webkitAudioContext)(); sound.resume().catch(() => {}); } catch (_none) { /* it works without */ }
        go();
    });
    document.addEventListener("visibilitychange", () => {  // a phone takes the camera away from a page nobody looks at
        const track = stream && stream.getVideoTracks()[0];
        if (!document.hidden && stream && track.readyState !== "live") { stream = null; go(); }
    });

    // On a computer: somebody who scans the code goes on with the phone, and this page follows.
    if (window.matchMedia("(hover: hover) and (min-width: 900px)").matches) {
        const follows = async () => {
            if (!stream) { try { const said = await (await fetch(`${base}/state`, { credentials: "same-origin" })).json(); if (said.state && !["open", "again"].includes(said.state)) { location.reload(); return; } } catch (_gone) { /* later */ } }
            setTimeout(follows, 5000);
        };
        setTimeout(follows, 8000);
    }
})();
