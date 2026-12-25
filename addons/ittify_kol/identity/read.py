"""Reads the text on a picture: where lines are, then what they say. PP-OCRv6 (Apache-2.0) as ONNX, the way RapidOCR runs it, with less around it.

It only answers with characters that stand on Malaysian ICs and passports, so a smudge is never read as a Chinese one.
"""
import math

import cv2
import numpy as np

LETTERS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-/.,'’`@()<&: ")
SIDE, LONGEST = 736, 1280  # what the finder looks at: no smaller, no bigger. The lines themselves are cut from the whole picture


class Line:
    __slots__ = ("text", "sure", "box")

    def __init__(self, text, sure, box):
        self.text, self.sure, self.box = text, sure, box

    left = property(lambda s: float(s.box[:, 0].min()))
    top = property(lambda s: float(s.box[:, 1].min()))
    right = property(lambda s: float(s.box[:, 0].max()))
    bottom = property(lambda s: float(s.box[:, 1].max()))
    high = property(lambda s: float((np.linalg.norm(s.box[0] - s.box[3]) + np.linalg.norm(s.box[1] - s.box[2])) / 2))
    slope = property(lambda s: math.degrees(math.atan2(s.box[1][1] - s.box[0][1], s.box[1][0] - s.box[0][0])))


class Reader:
    def __init__(self, session):
        self.find, self.read = session("text_find.onnx"), session("text_read.onnx")
        known = self.read.get_modelmeta().custom_metadata_map["character"].splitlines()
        self.known = ["", *known, " "]
        self.allowed = np.array([i == 0 or c in LETTERS for i, c in enumerate(self.known)])

    def _boxes(self, image):
        h, w = image.shape[:2]
        scale = max(SIDE / min(h, w), min(1.0, LONGEST / max(h, w)))
        size = max(32, round(w * scale / 32) * 32), max(32, round(h * scale / 32) * 32)
        x = (cv2.resize(image, size).astype(np.float32) / 255 - 0.5) / 0.5
        heat = self.find.run(None, {"x": x.transpose(2, 0, 1)[None]})[0][0, 0]
        mask = cv2.dilate((heat > 0.3).astype(np.uint8), np.ones((2, 2), np.uint8))
        found = []
        for shape in cv2.findContours(mask * 255, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0][:400]:
            (cx, cy), (rw, rh), angle = cv2.minAreaRect(shape)
            if min(rw, rh) < 3:
                continue
            points = cv2.boxPoints(((cx, cy), (rw, rh), angle))
            low, high = np.clip(np.floor(points.min(0)), 0, None).astype(int), np.ceil(points.max(0)).astype(int) + 1
            inside = np.zeros((high[1] - low[1], high[0] - low[0]), np.uint8)
            cv2.fillPoly(inside, [(points - low).astype(np.int32)], 1)
            part = heat[low[1]:high[1], low[0]:high[0]]
            if cv2.mean(part, inside[:part.shape[0], :part.shape[1]])[0] < 0.5:
                continue
            grow = 2 * rw * rh * 1.6 / (2 * (rw + rh))  # the model marks the middle of a line: this gives it its edges back
            points = cv2.boxPoints(((cx, cy), (rw + grow, rh + grow), angle)) * [w / size[0], h / size[1]]
            order = points[np.argsort(points[:, 0])]
            (a, d), (b, c) = sorted(order[:2], key=lambda p: p[1]), sorted(order[2:], key=lambda p: p[1])
            box = np.float32([a, b, c, d])
            box[:, 0], box[:, 1] = box[:, 0].clip(0, w - 1), box[:, 1].clip(0, h - 1)
            found.append(box)
        return found

    def __call__(self, image):
        """[Line], from top to bottom."""
        boxes, crops = self._boxes(image), []
        for box in boxes:
            wide = int(max(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[2] - box[3])))
            high = int(max(np.linalg.norm(box[0] - box[3]), np.linalg.norm(box[1] - box[2])))
            if wide < 4 or high < 4:
                crops.append(None)
                continue
            turn = cv2.getPerspectiveTransform(box, np.float32([[0, 0], [wide, 0], [wide, high], [0, high]]))
            crop = cv2.warpPerspective(image, turn, (wide, high), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
            crops.append(np.rot90(crop) if high >= 1.5 * wide else crop)
        out, order = [None] * len(boxes), sorted((i for i, c in enumerate(crops) if c is not None), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
        for start in range(0, len(order), 6):
            some = order[start:start + 6]
            most = max(320, *(math.ceil(48 * crops[i].shape[1] / crops[i].shape[0]) for i in some))
            batch = np.zeros((len(some), 3, 48, min(most, 2400)), np.float32)
            for row, i in enumerate(some):
                wide = min(batch.shape[3], math.ceil(48 * crops[i].shape[1] / crops[i].shape[0]))
                batch[row, :, :, :wide] = (cv2.resize(crops[i], (wide, 48)).astype(np.float32).transpose(2, 0, 1) / 255 - 0.5) / 0.5
            for i, steps in zip(some, self.read.run(None, {"x": batch})[0]):
                steps = np.where(self.allowed, steps, 0)
                best, sure = steps.argmax(1), steps.max(1)
                keep = (best != 0) & (best != np.concatenate([[0], best[:-1]]))
                text = "".join(self.known[k] for k in best[keep]).strip()
                if text and sure[keep].mean() > 0.5:
                    out[i] = Line(text, float(sure[keep].mean()), boxes[i])
        return sorted((line for line in out if line), key=lambda line: (line.top, line.left))
