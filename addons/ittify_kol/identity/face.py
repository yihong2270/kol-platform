"""Faces: where they are, whose they are, which way they look, and whether they're really there.

Two matchers, both free for a company to use, give a better answer together than either: SFace (OpenCV Zoo, Apache-2.0) and Intel's
face-reidentification-retail-0095 (Apache-2.0). `match()` turns what they say into a score that means something: 80 is what one stranger in 10,000 gets.

A photo held in front of a camera can be tilted, but all its points stay on one plane. A head that looks up doesn't. `flat()` measures that.
"""
import math

import cv2
import numpy as np

SPOTS = np.float32([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])  # eyes, nose, mouth on 112 by 112
INTEL = np.float32([[0.31556875, 0.46157411], [0.68262292, 0.46157411], [0.5002625, 0.64050536], [0.34947188, 0.82469196], [0.65343646, 0.82469196]]) * 128
POINTS = "../../static/lib/vision/face_landmarker.task"  # the page uses the same one
MESH = ((33, 133), (263, 362), (1,), (61,), (291,))  # the same five among the 478 points
# What strangers get: the mean and spread of each matcher, and how often how much (design/identity/measure.py). From 489,300 pairs of a printed portrait and a live
# check of 700 Indonesians: strangers from one part of the world look more alike to a computer than strangers from everywhere, so this is the stricter one.
STRANGERS = {"sface": (0.0914, 0.0962), "intel": (0.0731, 0.1107)}
SHARE = 0.68
SCALE = ((0.0, 0), (1.3, 20), (2.20, 45), (2.94, 65), (3.51, 80), (4.19, 90), (5.3, 96), (6.8, 99), (12.0, 100))


def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)


class Faces:
    def __init__(self, session, folder):
        self.finder = cv2.FaceDetectorYN.create(folder + "face_find.onnx", "", (320, 320), 0.6, 0.3, 20)
        self.sface, self.intel = session("face_sface.onnx"), session("face_intel.onnx")
        self.tricks = [(2.7, session("trick_near.onnx")), (4.0, session("trick_wide.onnx"))]
        self.folder, self._points = folder, None

    # ------------------------------------------------------------ where

    def find(self, image, least=0.6):
        """[(box, five points, how sure)], the biggest first."""
        h, w = image.shape[:2]
        scale = min(1.0, 960 / max(h, w))
        small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image
        self.finder.setInputSize((small.shape[1], small.shape[0]))
        self.finder.setScoreThreshold(least)
        rows = self.finder.detect(small)[1]
        found = [(r[:4] / scale, r[4:14].reshape(5, 2) / scale, float(r[14])) for r in (rows if rows is not None else [])]
        return sorted(found, key=lambda f: -f[0][2] * f[0][3])

    # ------------------------------------------------------------ whose

    @staticmethod
    def cut(image, five, spots=SPOTS, size=112):
        turn, _ = cv2.estimateAffinePartial2D(np.float32(five), spots, method=cv2.LMEDS)
        return cv2.warpAffine(image, turn, (size, size), borderMode=cv2.BORDER_REPLICATE) if turn is not None else None

    def mark(self, image, five, printed=False):
        """(SFace, Intel): what this face is like, in numbers. A printed portrait is softened first, so its fine lines don't count as skin."""
        near, wide = self.cut(image, five), self.cut(image, five, INTEL, 128)
        if near is None or wide is None:
            return None
        out = []
        for crop, net, name in ((near, self.sface, "data"), (wide, self.intel, "face")):
            looks = [crop] if not printed else [cv2.GaussianBlur(crop, (0, 0), 0.8), cv2.GaussianBlur(crop, (0, 0), 1.3)]
            total = 0
            for one in looks:
                for side in (one, one[:, ::-1]):  # and its mirror image: both together are steadier
                    x = side if net is self.intel else cv2.cvtColor(np.ascontiguousarray(side), cv2.COLOR_BGR2RGB)
                    total = total + unit(net.run(None, {name: np.ascontiguousarray(x).transpose(2, 0, 1)[None].astype(np.float32)})[0].flatten())
            out.append(unit(total))
        return tuple(out)

    # ------------------------------------------------------------ which way

    def points(self, image):
        """[{points, up, left, roll, shut}] for the faces in a picture, the biggest first. Degrees: up and to their own left are more than 0."""
        import mediapipe as mp
        if self._points is None:
            from mediapipe.tasks.python import BaseOptions, vision
            self._points = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=self.folder + POINTS), num_faces=2, min_face_detection_confidence=0.4, min_face_presence_confidence=0.4,
                output_face_blendshapes=True, output_facial_transformation_matrixes=True))
        seen = self._points.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))))
        h, w = image.shape[:2]
        out = []
        for marks, turn, shapes in zip(seen.face_landmarks, seen.facial_transformation_matrixes, seen.face_blendshapes):
            place = np.array([[p.x * w, p.y * h] for p in marks], np.float32)
            r = np.array(turn)[:3, :3]
            r = r / np.cbrt(np.linalg.det(r))
            said = {s.category_name: s.score for s in shapes}
            out.append({"points": place, "up": -math.degrees(math.atan2(r[2, 1], r[2, 2])), "left": math.degrees(math.atan2(-r[2, 0], math.hypot(r[0, 0], r[1, 0]))),
                        "roll": math.degrees(math.atan2(r[1, 0], r[0, 0])), "shut": min(said.get("eyeBlinkLeft", 0), said.get("eyeBlinkRight", 0)), "wide": float(np.ptp(place[:468, 0]))})
        return sorted(out, key=lambda f: -f["wide"])

    # ------------------------------------------------------------ really there

    def real(self, image, box):
        """How much this looks like a person and not like a print or a screen, 0 to 1. Silent-Face (Apache-2.0)."""
        total = 0.0
        h, w = image.shape[:2]
        for wanted, net in self.tricks:
            x, y, bw, bh = (float(v) for v in box)
            k = min((h - 1) / bh, (w - 1) / bw, wanted)
            nw, nh = bw * k, bh * k
            left = min(max(x + bw / 2 - nw / 2, 0), w - 1 - nw)
            top = min(max(y + bh / 2 - nh / 2, 0), h - 1 - nh)
            part = cv2.resize(image[int(top):int(top + nh) + 1, int(left):int(left + nw) + 1], (80, 80))
            said = net.run(None, {"input": part.astype(np.float32).transpose(2, 0, 1)[None]})[0][0]
            said = np.exp(said - said.max())
            total += float(said[1] / said.sum()) / 2
        return total


def five(points):
    """Eyes, nose and mouth out of the 478."""
    return np.float32([points[list(i)].mean(0) for i in MESH])


def flat(a, b):
    """How far the points of one picture are from any flat picture of the other, in eye distances. A photo stays under 0.02, a head that turned is over 0.035."""
    p, q = np.float32(a[:468, :2]), np.float32(b[:468, :2])
    turn, _ = cv2.findHomography(p, q, 0)
    if turn is None:
        return 0.0
    off = np.linalg.norm(cv2.perspectiveTransform(p[None], turn)[0] - q, axis=1)
    return float(np.sqrt((off ** 2).mean()) / max(np.linalg.norm(q[33] - q[263]), np.linalg.norm(p[33] - p[263]), 1e-6))


def tipped(a, b):
    """Whether b is a flat picture of a, held at an angle."""
    shape = lambda p: np.linalg.norm(p[[33, 263]].mean(0) - p[[61, 291]].mean(0)) / max(np.linalg.norm(p[33] - p[263]), 1e-6)  # noqa: E731 - eyes to mouth, in eye distances
    return abs(shape(b) / max(shape(a), 1e-6) - 1) > 0.08 and flat(a, b) < 0.02


def together(marks):
    """One mark out of several pictures of one person."""
    return tuple(unit(sum(m[i] for m in marks)) for i in (0, 1))


def alike(a, b):
    """How many spreads above strangers two marks are."""
    s = (float(a[0] @ b[0]) - STRANGERS["sface"][0]) / STRANGERS["sface"][1]
    t = (float(a[1] @ b[1]) - STRANGERS["intel"][0]) / STRANGERS["intel"][1]
    return SHARE * s + (1 - SHARE) * t


def score(value):
    """0 to 100. 45: one stranger in 100 gets it, 65: one in 1,000, 80: one in 10,000, 90: one in 100,000."""
    for (x0, y0), (x1, y1) in zip(SCALE, SCALE[1:]):
        if value < x1:
            return max(0, round(y0 + (y1 - y0) * (value - x0) / (x1 - x0)))
    return 100


def match(a, b):
    return score(alike(a, b))


def pack(mark):
    """A mark as bytes: 384 half-size numbers."""
    return np.concatenate(mark).astype(np.float16).tobytes()


def unpack(raw):
    v = np.frombuffer(raw, np.float16).astype(np.float32)
    return unit(v[:128]), unit(v[128:])


def light(image, box):
    """(how bright, how sharp) a face is."""
    x, y, w, h = (int(max(v, 0)) for v in box)
    part = cv2.cvtColor(image[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    if part.size == 0:
        return 0.0, 0.0
    even = cv2.resize(part, (128, 128), interpolation=cv2.INTER_AREA)
    return float(even.mean()), float(cv2.Laplacian(even, cv2.CV_32F).var())
