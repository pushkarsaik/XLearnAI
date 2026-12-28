"""Describe model regions without inferring anatomy or radiographic signs."""
import cv2
import io
import numpy as np

GUIDANCE_SOURCE = (
    "https://www.radiologymasterclass.co.uk/tutorials/"
    "musculoskeletal/principles/bones_joints_x-ray_page3"
)
VISUAL_CHECKS = (
    ("Bone edge", "Trace the bright outer border. Look for a gap or a step in its continuity."),
    ("Fracture line", "Look for an unexpected line crossing the bone. Compare it with normal overlapping structures."),
    ("Alignment", "Check whether the bone fragments and nearby joint surfaces remain aligned."),
)


def lossless_png(image):
    """Full-resolution download; no resampling or lossy re-encoding."""
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def classifier_evidence(low, high):
    """Explain the six-view decision without claiming to detect a named sign."""
    if low >= .5:
        return "All six image views reached the classifier's fracture threshold."
    if high < .5:
        return "All six image views stayed below the classifier's fracture threshold."
    return "The image views crossed both sides of the fracture threshold, so the classifier is inconclusive."


def candidate_regions(mask):
    """Connected regions, ordered by area, using display coordinates only.

    bbox/crop are exclusive-end pixel boxes suitable for PIL.Image.crop.
    Annotation count and mask size are not fracture count or injury severity.
    """
    binary = np.asarray(mask, dtype="uint8")
    height, width = binary.shape
    count, _, stats, centroids = cv2.connectedComponentsWithStats(binary)
    regions = []
    for i in range(1, count):
        x, y, w, h, area = map(int, stats[i])
        cx, cy = centroids[i]
        horizontal = "left" if cx < width / 3 else "right" if cx >= 2 * width / 3 else "center"
        vertical = "upper" if cy < height / 3 else "lower" if cy >= 2 * height / 3 else "middle"
        pad = max(8, round(max(w, h) * .45))
        regions.append({
            "position": f"{vertical} {horizontal}",
            "bbox": (x, y, x + w, y + h),
            "crop": (max(0, x-pad), max(0, y-pad), min(width, x+w+pad), min(height, y+h+pad)),
            "area": area,
        })
    return sorted(regions, key=lambda item: (-item["area"], item["bbox"]))


def primary_region(mask, scores):
    """Choose one area by mean model response, then area and scan order.

    Ranking describes the model output; it does not confirm a visible fracture.
    """
    binary = np.asarray(mask, dtype="uint8")
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    if count == 1:
        return binary.astype(bool), []
    best = max(range(1, count), key=lambda i: (
        float(np.asarray(scores)[labels == i].mean()),
        int(stats[i, cv2.CC_STAT_AREA]), -i,
    ))
    selected = labels == best
    return selected, candidate_regions(selected)
