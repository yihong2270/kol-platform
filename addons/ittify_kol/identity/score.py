"""From measurements to an answer. Three parts, each from 0 to 100: the card, the person, and whether they match. The lowest counts.

Nothing in here refuses anybody. What isn't clear goes to a person, or is asked for again while the creator is still there.
"""
PASS = 80

# What can be put right on the spot, in the order it is asked for. Everything else is for the team.
AGAIN = ("front_none", "front_blur", "front_small", "front_shine", "front_dark", "front_face", "back_none", "face_none", "face_dark", "face_blur", "face_far", "face_two", "eyes", "steps")


def card_part(front, back, typed_name="", typed_number="", today=None):
    """(score, [what to look at]) for an IC or a passport. `front` is what card.front() or card.passport() found, with `look` from card.looks()."""
    worst, said, look = 100, [], front.get("look") or {}

    def take(points, word):
        nonlocal worst
        worst = min(worst, 100 - points)
        said.append(word)
    if not front.get("number"):
        take(100, "front_none")
    if front["kind"] == "passport":
        if not front.get("good"):
            take(60, "mrz")
        if front.get("until") and today and front["until"] < today:
            take(100, "expired")
    else:
        for word in front.get("odd", []):
            take({"day": 100, "place": 60, "sex": 50}[word], f"odd_{word}")
        if front.get("number") and front.get("sure", 0) < 0.85:
            take(30, "front_blur")
        if front.get("heads", 0) == 0:
            take(45, "layout")
        if back is not None:
            if not back.get("number"):
                take(25, "back_none")
            elif front.get("number") and back["number"] != front["number"]:
                take(80, "back_other")
    if not front.get("name"):
        take(30, "no_name")
    if front.get("face", 0) < 60:
        take(40, "front_face")
    if look.get("dots", 0) >= 20:
        take(45, "screen")
    if look.get("colour", 99) < 14:
        take(40, "copy")
    if look.get("shine", 0) > 0.12:
        take(15, "front_shine")
    if look.get("light", 128) < 45:
        take(15, "front_dark")
    if typed_number and front.get("number") and typed_number != front["number"] and typed_number != front.get("ic"):
        take(70, "typed_number")
    if typed_name and front.get("name") and front.get("same_name", 1) < 0.75:
        take(50, "typed_name")
    if front.get("age") is not None and front["age"] < 18:
        take(60, "young")
    return max(0, worst), said


def live_part(live):
    """(score, [what to look at]) for the pictures of the face. `live` is what engine.live() measured."""
    worst, said = 100, []

    def take(points, word):
        nonlocal worst
        worst = min(worst, 100 - points)
        said.append(word)
    if not live.get("faces"):
        return 0, ["face_none"]
    if live.get("two"):
        take(40, "face_two")
    if live.get("missed"):
        take(70, "steps")
    if live.get("flat") is not None and live["flat"] < 0.026:
        take(100, "photo")
    if live.get("one", 1) < 45:
        take(100, "changed")
    if live.get("real", 1) < 0.5:
        take(60, "trick")
    elif live.get("real", 1) < 0.8:
        take(30, "trick")
    if live.get("shut", 0) > 0.55:
        take(25, "eyes")
    if live.get("light", 128) < 42:
        take(25, "face_dark")
    if live.get("sharp", 999) < 5:
        take(25, "face_blur")
    if live.get("wide", 999) < 110:
        take(25, "face_far")
    if live.get("slow"):
        take(40, "slow")
    if live.get("camera"):
        take(50, "camera")
    if live.get("still"):
        take(60, "still")
    return max(0, worst), said


def answer(card, person, match, twin=None):
    """{score, parts, look, pass}: the lowest of the three counts, and somebody who looks like another creator is always looked at."""
    parts = {"card": card[0], "person": person[0], "match": match}
    look = list(card[1]) + list(person[1])
    if match < PASS:
        look.append("match")
    if twin:
        look.append("twin")
    lowest = min(parts.values())
    return {"score": lowest, "parts": parts, "look": look, "twin": twin}
