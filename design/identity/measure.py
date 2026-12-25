"""How good the face matching is, and what its score means. Run it again when a model changes, and put the numbers it prints into identity/face.py.

    python3.12 measure.py <folder> [<folder> ...]

Each folder has one folder per person, with pictures of them. One picture is made to look like the small portrait printed on a card; three others stand for the
live check. Used in December 2026: "Indonesia Labelled Face in the Wild" (wwidjaya/ilfw), whose pictures are often decades apart, and Labeled Faces in the Wild.
Neither is in this repository, and nothing was trained on them.
"""
import os
import random
import sys

sys.path[:0] = [os.environ.get("IDENTITY_LIB", "/opt/identity"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../addons/ittify_kol/identity")]

import cv2  # noqa: E402
import engine  # noqa: E402
import face  # noqa: E402
import numpy as np  # noqa: E402

YY, XX = np.mgrid[0:200, 0:160]


def printed(image, five, rng):
    """The face as it stands on a card: small, pale, with fine lines over it, photographed again."""
    turn, _ = cv2.estimateAffinePartial2D(np.float32(five), (face.SPOTS - 56) * 0.86 + [80, 100], method=cv2.LMEDS)
    part = cv2.warpAffine(image, turn, (160, 200), borderMode=cv2.BORDER_REPLICATE)
    size = rng.uniform(0.5, 0.8)
    part = cv2.resize(cv2.resize(part, None, fx=size, fy=size, interpolation=cv2.INTER_AREA), (160, 200), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    if rng.random() < 0.4:  # the new card is engraved in grey
        part = np.repeat(part.mean(2, keepdims=True), 3, 2)
    part = part * rng.uniform(0.65, 0.85) + rng.uniform(25, 55)
    part += (8 * np.sin(0.62 * XX + 0.17 * YY + 4 * np.sin(YY / 27)) + 6 * np.sin(0.23 * XX - 0.77 * YY))[..., None] * np.float32([1.1, 0.9, 0.6]) + np.random.default_rng(rng.randrange(10 ** 9)).normal(0, 5, part.shape)
    part = cv2.GaussianBlur(np.clip(part, 0, 255).astype(np.uint8), (0, 0), rng.uniform(0.5, 1.1))
    part = cv2.resize(part, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
    return cv2.imdecode(cv2.imencode(".jpg", part, [1, rng.randint(60, 85)])[1], 1)


def masked(crop):
    """The Indonesian set has pictures with a medical mask drawn on: they aren't used."""
    part = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)[72:104, 24:88]
    return ((part[..., 0] > 90) & (part[..., 0] < 118) & (part[..., 1] > 12) & (part[..., 1] < 110) & (part[..., 2] > 175)).mean() > 0.42


def look(faces, path):
    image = cv2.imread(path)
    if image is None:
        return None
    if min(image.shape[:2]) < 224:
        image = cv2.resize(image, None, fx=224 / min(image.shape[:2]), fy=224 / min(image.shape[:2]), interpolation=cv2.INTER_CUBIC)
    edge = image.shape[0] // 5
    image = cv2.copyMakeBorder(image, edge, edge, edge, edge, cv2.BORDER_CONSTANT, value=(90, 90, 90))
    h, w = image.shape[:2]
    found = faces.find(image, 0.5)
    if not found:
        return None
    box, five, _ = min(found, key=lambda f: abs(f[0][0] + f[0][2] / 2 - w / 2) + abs(f[0][1] + f[0][3] / 2 - h / 2))
    return None if masked(faces.cut(image, five)) else (image, five)


def main(folders):
    faces, cards, lives = engine.Engine().faces, [], []
    for folder in folders:
        rng, before = random.Random(7), len(cards)
        people = [p for p in sorted(os.listdir(folder)) if os.path.isdir(os.path.join(folder, p)) and not p.startswith(".")]
        rng.shuffle(people)
        for person in people:
            names = sorted(f for f in os.listdir(os.path.join(folder, person)) if f.lower().endswith((".jpg", ".jpeg", ".png")))
            rng.shuffle(names)
            good = []
            for name in names[:12]:
                seen = look(faces, os.path.join(folder, person, name)) if len(good) < 4 else None
                good += [seen] if seen else []
            if len(good) < 4:
                continue
            card = printed(*good[0], rng)
            found = faces.find(card, 0.4)
            if not found:
                continue
            a, b = faces.mark(card, found[0][1], printed=True), [faces.mark(*g) for g in good[1:]]
            cards.append(a)
            lives.append(face.together(b))
            if len(cards) - before >= 700:
                break
        report(os.path.basename(os.path.normpath(folder)), cards[before:], lives[before:])
    report("all", cards, lives)


def report(name, cards, lives):
    away = ~np.eye(len(cards), dtype=bool)
    parts = [np.array([c[i] for c in cards]) @ np.array([v[i] for v in lives]).T for i in (0, 1)]
    print(f"\n{name}: {len(cards)} people, {away.sum()} pairs of strangers")
    norm = []
    for i, what in enumerate(("sface", "intel")):
        mean, spread = parts[i][away].mean(), parts[i][away].std()
        norm.append((parts[i] - mean) / spread)
        print(f"  {what}: strangers {mean:.4f} +- {spread:.4f}")
        table(what, parts[i], away)
    both = face.SHARE * norm[0] + (1 - face.SHARE) * norm[1]
    table("both", both, away)
    shown = np.vectorize(face.score)(face.SHARE * (parts[0] - face.STRANGERS["sface"][0]) / face.STRANGERS["sface"][1] + (1 - face.SHARE) * (parts[1] - face.STRANGERS["intel"][0]) / face.STRANGERS["intel"][1])
    for mark in (65, 70, 75, 80, 85, 90):
        print(f"    score {mark}: {100 * (np.diag(shown) >= mark).mean():.1f}% of people pass, {(shown[away] >= mark).mean():.6f} of strangers")


def table(what, values, away):
    others, same = np.sort(values[away]), np.diag(values)
    said = []
    for rate in (1e-2, 1e-3, 1e-4, 1e-5):
        at = others[min(len(others) - 1, int(np.ceil((1 - rate) * len(others))) - 1)]
        said.append(f"1 in {round(1 / rate):,}: {100 * (same > at).mean():.1f}% at {at:.3f}")
    print(f"    {what:6s}", " | ".join(said))


if __name__ == "__main__":
    main(sys.argv[1:])
