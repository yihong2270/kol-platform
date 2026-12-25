"""Reads ICs and faces in a process of its own. InstaKOL starts it, sends one line of JSON for each question and gets one line back.

    python3 engine.py --lib /opt/identity

Why apart: the models need 700 MB while they work, and none of it a few minutes later. A broken picture can only break this process, not the site. It knows no
key and no password, and it has no network: what people show us can't go anywhere from here.
"""
import base64
import ctypes
import json
import os
import resource
import select
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "models") + os.sep
MOST, BIGGEST, IDLE = 2000, 120_000_000, 300  # longest side we keep, most points a picture may have, seconds without a question
NEED = {"up": 9, "down": 9, "left": 12, "right": 12}  # degrees

if __name__ == "__main__":
    lib = sys.argv[sys.argv.index("--lib") + 1] if "--lib" in sys.argv else ""
    sys.path[:0] = [HERE] + ([lib] if lib else [])
    for name in ("matplotlib", "matplotlib.pyplot"):  # mediapipe only wants it to draw
        sys.modules.setdefault(name, types.ModuleType(name))
os.environ.update({"GLOG_minloglevel": "3", "TF_CPP_MIN_LOG_LEVEL": "3", "OPENCV_LOG_LEVEL": "SILENT", "OPENCV_IO_MAX_IMAGE_PIXELS": str(BIGGEST)})

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import card  # noqa: E402
import face  # noqa: E402
import read  # noqa: E402
import score  # noqa: E402


class Bad(Exception):
    """Something about the picture, not about us."""


def picture(text):
    raw = np.frombuffer(base64.b64decode(text), np.uint8)
    how = cv2.IMREAD_COLOR
    if raw[:2].tobytes() == b"\xff\xd8":  # a phone's biggest pictures are read at a half or a quarter of their size: faster, and a quarter of the memory
        small = cv2.imdecode(raw, cv2.IMREAD_REDUCED_GRAYSCALE_8)
        longest = max(small.shape[:2]) * 8 if small is not None else 0
        how = cv2.IMREAD_REDUCED_COLOR_4 if longest >= 4 * MOST else cv2.IMREAD_REDUCED_COLOR_2 if longest >= 2 * MOST else how
    image = cv2.imdecode(raw, how)  # turned the way the phone was held
    if image is None or min(image.shape[:2]) < 80:
        raise Bad("picture")
    longest = max(image.shape[:2])
    return cv2.resize(image, None, fx=MOST / longest, fy=MOST / longest, interpolation=cv2.INTER_AREA) if longest > MOST else image


def jpeg(image, quality=86):
    return base64.b64encode(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()).decode()


def around(image, box, wide=360, high=450):
    """The face with some room, upright, always the same size."""
    x, y, w, h = (float(v) for v in box)
    tall = h * 1.75
    size = tall * wide / high
    left, top = x + w / 2 - size / 2, y + h / 2 - tall * 0.53
    turn = np.float32([[wide / size, 0, -left * wide / size], [0, high / tall, -top * high / tall]])
    return cv2.warpAffine(image, turn, (wide, high), flags=cv2.INTER_AREA if size > wide else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


class Engine:
    def __init__(self):
        self.reader = read.Reader(self.session)
        self.faces = face.Faces(self.session, MODELS)

    @staticmethod
    def session(name):
        import onnxruntime
        how = onnxruntime.SessionOptions()
        how.log_severity_level, how.enable_cpu_mem_arena = 3, False
        how.intra_op_num_threads = min(4, os.cpu_count() or 1)
        return onnxruntime.InferenceSession(MODELS + name, how, providers=["CPUExecutionProvider"])

    # ------------------------------------------------------------ the card

    def upright(self, image):
        """The picture the right way up, and the portrait on it: people hold cards and phones in every direction."""
        best = (None, None, 0.0)
        for turn in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_180):
            seen = image if turn is None else cv2.rotate(image, turn)
            found = [f for f in self.faces.find(seen, 0.5) if abs(f[1][1][1] - f[1][0][1]) < 0.45 * abs(f[1][1][0] - f[1][0][0]) and f[1][1][0] > f[1][0][0] and f[1][3][1] > f[1][0][1]]
            if found and found[0][2] > best[2] + (0.12 if best[0] is not None else 0):
                best = (seen, found, found[0][2])
            if best[2] > 0.8:
                break
        return (best[0], best[1]) if best[0] is not None else (image, [])

    def front(self, images, kind="ic", name="", number="", today=""):
        image, found = self.upright(picture(images[0]))
        lines = self.reader(image)
        said = card.passport(lines) if kind == "passport" else None
        if said is None:
            said = {"kind": "passport", "number": "", "name": "", "born": None, "sex": "", "good": False} if kind == "passport" else card.front(lines)
        corners = card.outline(image)
        said["look"] = card.looks(image, corners)
        out = {"kept": jpeg(card.cover(image, lines) if kind != "passport" else image)}
        if found:
            box, five, _sure = found[0]
            said["face"] = round(float(box[2]))
            mark = self.faces.mark(image, five, printed=True)
            out.update({"portrait": jpeg(around(image, box)), "mark": base64.b64encode(face.pack(mark)).decode() if mark else ""})
        day = _day(today)
        if said.get("born"):
            said["age"] = day.year - said["born"].year - ((day.month, day.day) < (said["born"].month, said["born"].day))
        if name:
            said["same_name"] = round(card.same_name(name, said.get("name") or ""), 2)
        said["score"], said["say"] = score.card_part({**said}, None, name, number, day)
        return {**out, "found": _plain(said)}

    def back(self, images, number=""):
        image = picture(images[0])
        best = {"number": "", "lines": 0}
        for turn in (None, cv2.ROTATE_180, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
            seen = image if turn is None else cv2.rotate(image, turn)
            lines = self.reader(seen)
            said = {"number": card.back(lines), "lines": len(lines), "sure": round(float(np.mean([x.sure for x in lines])), 2) if lines else 0}
            if said["number"] or best["lines"] == 0:
                best, image = said, seen if said["number"] else image
            if said["number"]:
                break
        best["look"] = card.looks(image, card.outline(image))
        return {"kept": jpeg(image), "found": _plain(best)}

    # ------------------------------------------------------------ the person

    def live(self, images, steps):
        """The pictures of a face that was asked to look this way and that. `steps` says what each one was for."""
        seen = []
        for step, text in zip(steps, images):
            image = picture(text)
            points, boxes = self.faces.points(image), self.faces.find(image, 0.45)
            if not points:
                seen.append({"step": step, "image": image, "points": None})
                continue
            me = points[0]
            middle = me["points"].mean(0)
            box = next((b for b in boxes if b[0][0] < middle[0] < b[0][0] + b[0][2] and b[0][1] < middle[1] < b[0][1] + b[0][3]), None)
            spots = box[1] if box else face.five(me["points"])
            low, high = me["points"][:468].min(0), me["points"][:468].max(0)
            place = box[0] if box else np.float32([low[0], low[1], high[0] - low[0], high[1] - low[1]])
            bright, sharp = face.light(image, place)
            seen.append({"step": step, "image": image, **me, "box": place, "five": spots, "two": len(points) > 1 and points[1]["wide"] > 0.5 * me["wide"],
                         "light": bright, "sharp": sharp, "real": self.faces.real(image, place)})
        there = [s for s in seen if s["points"] is not None]
        still = [s for s in there if s["step"] in ("straight", "again")]
        if not still:
            return {"found": {"faces": len(there), "asked": list(dict.fromkeys(steps)), "score": 0, "say": ["face_none"]}}
        best = max(still, key=lambda s: (s["shut"] < 0.55, s["sharp"]))
        up, left = float(np.median([s["up"] for s in still])), float(np.median([s["left"] for s in still]))
        moved, flats, bent = {}, [], False
        for step in dict.fromkeys(s for s in steps if s in NEED):
            way = {"up": lambda s: s["up"] - up, "down": lambda s: up - s["up"], "left": lambda s: s["left"] - left, "right": lambda s: left - s["left"]}[step]
            mine = [s for s in there if s["step"] == step]
            far = max(mine, key=way, default=None)
            moved[step] = round(way(far)) if far else 0
            if far and way(far) >= NEED[step]:
                flats.append(face.flat(best["points"], far["points"]))
            elif any(face.tipped(best["points"], s["points"]) for s in mine):
                bent = True  # it got shorter or narrower without looking anywhere: that's paper
        base = self.faces.mark(best["image"], best["five"])
        marks, one = [base], 100
        for s in there:
            if s is best or abs(s["left"] - left) > 32:
                continue
            mark = self.faces.mark(s["image"], s["five"])
            one = min(one, face.match(base, mark))
            if abs(s["up"] - up) < 16 and abs(s["left"] - left) < 20:
                marks.append(mark)
        said = {"faces": len(there), "asked": list(dict.fromkeys(steps)), "moved": moved, "missed": [s for s, d in moved.items() if d < NEED[s]], "flat": round(float(np.median(flats)), 3) if flats else 0.0 if bent else None,
                "one": one, "real": round(float(np.mean([s["real"] for s in there])), 2), "two": sum(s["two"] for s in there) > 1, "shut": round(min(s["shut"] for s in still), 2),
                "light": round(best["light"]), "sharp": round(best["sharp"]), "wide": round(best["wide"])}
        said["score"], said["say"] = score.live_part(said)
        return {"found": _plain(said), "mark": base64.b64encode(face.pack(face.together(marks))).decode(), "best": jpeg(around(best["image"], best["box"]))}

    # ------------------------------------------------------------ all together

    def judge(self, front, back, person, card_mark="", live_mark="", others=(), name="", number="", today="", passing=score.PASS):
        """The answer. `others` are the marks of creators who were checked before: [[who, mark]]."""
        front = dict(front)
        for key in ("born", "until"):
            front[key] = _day(front[key]) if front.get(key) else None
        if name:
            front["same_name"] = card.same_name(name, front.get("name") or "")
        me = face.unpack(base64.b64decode(live_mark)) if live_mark else None
        same = face.match(face.unpack(base64.b64decode(card_mark)), me) if card_mark and me else 0
        twin, near = None, 96  # what one stranger in ten million gets
        for who, mark in others:
            if me is None:
                break
            now = face.match(face.unpack(base64.b64decode(mark)), me)
            if now >= near:
                twin, near = who, now
        score.PASS = passing
        return {"found": score.answer(score.card_part(front, back, name, number, _day(today)), score.live_part(person), same, twin)}


def _day(text):
    from datetime import date
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return date.today()


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    return value.isoformat() if hasattr(value, "isoformat") else value


def shut_in():
    """Less than an ordinary process may do: no network where the host allows it, no files written, no endless memory."""
    try:
        ctypes.CDLL(None, use_errno=True).unshare(0x10000000 | 0x40000000)  # a network of its own, with nothing in it
    except (OSError, AttributeError):
        pass
    for what, most in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_AS, 6 * 1024 ** 3)):
        try:
            resource.setrlimit(what, (most, resource.getrlimit(what)[1] if most else 0))
        except (OSError, ValueError):
            pass


def main():
    out, sys.stdout = os.fdopen(os.dup(1), "w", buffering=1), sys.stderr  # nothing a library prints gets between the answers
    shut_in()
    engine, began = None, time.time()
    while select.select([sys.stdin], [], [], IDLE)[0]:
        line = sys.stdin.readline()
        if not line:
            break
        try:
            asked = json.loads(line)
            engine = engine or Engine()
            what = asked.pop("do")
            if what == "hello":
                engine.faces.points(np.zeros((240, 240, 3), np.uint8))  # its library only shows up here when it's missing
                answer = {"ok": True, "ready": round(time.time() - began, 1), "cv2": cv2.__version__, "passing": score.PASS}
            elif what in ("front", "back", "live", "judge"):
                answer = {"ok": True, **getattr(engine, what)(**asked)}
            else:
                answer = {"ok": False, "why": "question"}
        except Bad as exc:
            answer = {"ok": False, "why": str(exc)}
        except Exception as exc:  # noqa: BLE001 - said without anything that stood in the picture
            answer = {"ok": False, "why": "error", "what": f"{type(exc).__name__} at line {exc.__traceback__.tb_next.tb_lineno if exc.__traceback__.tb_next else 0}"}
        out.write(json.dumps(answer) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
