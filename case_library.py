"""Quiz cases, graded by how hard the X-ray itself is to read (see cases/SOURCES.md)."""
import csv
import json
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

FOLDER = Path(__file__).with_name("cases")
LEVELS = ["easy", "medium", "hard"]
LEVEL_NOTES = {
    "bones": {
        "easy": "Usually large or multiple breaks with a clear fracture line.",
        "medium": "Smaller breaks, or a line that is only moderately clear.",
        "hard": "Tiny breaks, faint lines, softer images, and normal X-rays that look suspicious.",
    },
    "dental": {
        "easy": "Usually sharp images where the tooth stands out clearly.",
        "medium": "Average contrast and sharpness.",
        "hard": "Usually softer, low-contrast images or smaller teeth.",
    },
}
# What the student practises. regions=None means one mixed set.
SPECIALTIES = {
    "General medicine / intern": {"track": "bones", "regions": None,
                                  "note": "Mixed bone X-rays from the whole body."},
    "Orthopaedics": {"track": "bones",
                     "regions": ["Hand, wrist and arm", "Leg, knee and foot", "Shoulder and hip"],
                     "note": "Bone X-rays from the body part you choose."},
    "Dentistry": {"track": "dental", "regions": None,
                  "note": "Teeth and jaw X-rays. Name the problem in the marked tooth."},
}
ANSWERS = {
    "bones": ["Fractured", "Normal"],
    "dental": ["Impacted tooth", "Caries", "Deep caries", "Periapical lesion"],
}
QUESTIONS = {
    "bones": "Is there a fracture in this X-ray?",
    "dental": "What is the problem with the marked tooth?",
}


def load_cases():
    with open(FOLDER / "cases.csv", newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    for case in cases:
        case["marks"] = json.loads(case["marks"])
        case["path"] = str(FOLDER / case["file"])
    return cases


def pick_round(cases, track, region, level, count, seen=(), rng=random):
    """`count` different cases at one level with a balanced mix of answers.

    Cases in `seen` are used only when there are not enough new ones."""
    pool = [c for c in cases if c["track"] == track and c["level"] == level
            and (region is None or c["region"] == region)]
    by_answer = {}
    for case in rng.sample(pool, len(pool)):
        by_answer.setdefault(case["answer"], []).append(case)
    for group in by_answer.values():
        group.sort(key=lambda c: c["file"] in seen)          # stable: new cases first
    order = rng.sample(list(by_answer), len(by_answer))
    chosen = []
    while len(chosen) < count and any(by_answer.values()):
        for answer in order:
            if by_answer[answer] and len(chosen) < count:
                chosen.append(by_answer[answer].pop(0))
    rng.shuffle(chosen)
    return chosen


def draw_marks(image, marks, fill=True):
    """Outline drawn by the dataset's doctors. marks are polygons in 0-1 coordinates."""
    base = np.asarray(image.convert("RGB")).copy()
    h, w = base.shape[:2]
    shapes = [(np.array(m) * [w, h]).round().astype("int32") for m in marks]
    if fill:
        tint = base.copy()
        cv2.fillPoly(tint, shapes, (64, 200, 140))
        base = cv2.addWeighted(tint, 0.22, base, 0.78, 0)
    cv2.polylines(base, shapes, True, (90, 230, 165), max(2, round(max(w, h) / 400)), cv2.LINE_AA)
    return Image.fromarray(base)


def point_out(image, marks):
    """Box around the tooth being asked about, without giving the answer away."""
    base = np.asarray(image.convert("RGB")).copy()
    h, w = base.shape[:2]
    pts = np.array(marks[0]) * [w, h]
    pad = max(w, h) * 0.012
    x0, y0 = np.maximum(pts.min(0) - pad, 0).astype(int)
    x1, y1 = np.minimum(pts.max(0) + pad, [w - 1, h - 1]).astype(int)
    cv2.rectangle(base, (int(x0), int(y0)), (int(x1), int(y1)), (255, 196, 70), max(2, round(w / 300)))
    return Image.fromarray(base)
