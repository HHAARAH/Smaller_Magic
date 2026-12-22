"""Rune templates and stroke recognition for runes drawn in the air with the index finger.

Supported runes: triangle, circle, zigzag.
Recognition flow: smooth the stroke -> resample by arc length -> normalise each axis ->
compare against templates over all cyclic shifts and both drawing directions, using a trimmed
mean distance (ignores the worst ~12% of points so shaky drawings still match).
"""
import math

import numpy as np

N_POINTS = 40
TRIM_KEEP = 0.88
ROTATION_RANGE_DEG = 36  # hand slant tolerance
ROTATION_STEP_DEG = 9
RUNES = ("triangle", "circle", "zigzag")
RUNE_LABEL = {"triangle": "Triangle", "circle": "Circle", "zigzag": "Zigzag"}

MIN_BBOX = 0.05       # minimum stroke bounding-box diagonal (normalised camera coordinates)
MIN_LENGTH = 0.16     # minimum stroke path length (normalised camera coordinates)
ACCEPT_SCORE = 0.20   # maximum trimmed mean point distance for a match
ACCEPT_MARGIN = 0.030  # best template must beat the runner-up by at least this much


def _smooth(points, passes=2):
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) < 5:
        return pts
    for _ in range(passes):
        out = pts.copy()
        out[1:-1] = (pts[:-2] + 2.0 * pts[1:-1] + pts[2:]) / 4.0
        pts = out
    return pts


def _resample(points, n=N_POINTS):
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) < 2:
        return None
    keep = [0]
    for i in range(1, len(pts)):
        if np.linalg.norm(pts[i] - pts[keep[-1]]) > 1e-9:
            keep.append(i)
    pts = pts[keep]
    if len(pts) < 2:
        return None
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = cum[-1]
    if total <= 1e-9:
        return None
    targets = np.linspace(0.0, total, n)
    idx = np.searchsorted(cum, targets, side="right") - 1
    idx = np.clip(idx, 0, len(seg) - 1)
    denom = np.where(seg[idx] > 1e-12, seg[idx], 1.0)
    t = (targets - cum[idx]) / denom
    return pts[idx] + (pts[idx + 1] - pts[idx]) * t[:, None]


def _normalize(points):
    pts = _resample(points)
    if pts is None:
        return None
    pts = pts - pts.mean(axis=0)
    mx = float(np.max(np.abs(pts[:, 0])))
    my = float(np.max(np.abs(pts[:, 1])))
    if mx < 1e-9 or my < 1e-9:
        return None
    pts[:, 0] /= mx
    pts[:, 1] /= my
    return pts


def _rescale(pts):
    pts = np.asarray(pts, dtype=np.float64)
    pts = pts - pts.mean(axis=0)
    mx = float(np.max(np.abs(pts[:, 0])))
    my = float(np.max(np.abs(pts[:, 1])))
    if mx < 1e-9 or my < 1e-9:
        return None
    return pts / np.array([mx, my])


def _build_templates():
    a = np.linspace(0.0, 2.0 * np.pi, 72, endpoint=False)
    circle = np.stack([np.cos(a), np.sin(a)], axis=1)
    triangle = np.array([[0.0, -1.0], [0.866, 0.5], [-0.866, 0.5], [0.0, -1.0]])
    zigzag = np.array([[-1.0, -1.0], [1.0, -1.0], [-1.0, 1.0], [1.0, 1.0]])
    return {
        "triangle": _normalize(triangle),
        "circle": _normalize(circle),
        "zigzag": _normalize(zigzag),
    }


_TEMPLATES = _build_templates()


def _path_length(points):
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) < 2:
        return 0.0
    return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))


def _close_if_sloppy(points):
    """Append the starting point when the stroke is already almost closed."""
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) < 3:
        return pts
    gap = float(np.linalg.norm(pts[-1] - pts[0]))
    diag = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
    if diag > 1e-9 and 1e-9 < gap < 0.5 * diag:
        pts = np.vstack([pts, pts[0]])
    return pts


def _cyclic_distance(a, b):
    n = len(a)
    k = max(1, int(round(n * TRIM_KEEP)))
    best = 1e9
    for variant in (b, b[::-1]):
        for shift in range(n):
            d = np.sqrt(((a - np.roll(variant, shift, axis=0)) ** 2).sum(axis=1))
            score = float(np.partition(d, k - 1)[:k].mean())
            if score < best:
                best = score
    return best


def recognize(points):
    """Classify a drawn stroke.

    Returns (rune_name_or_None, best_score, margin, attempted).
    attempted is False when the stroke is too small to be treated as a rune drawing.
    """
    if points is None or len(points) < 4:
        return None, 1.0, 0.0, False
    raw = _smooth(points, 2)
    bbox_diag = float(np.linalg.norm(raw.max(axis=0) - raw.min(axis=0)))
    length = _path_length(raw)
    if bbox_diag < MIN_BBOX or length < MIN_LENGTH:
        return None, 1.0, 0.0, False
    closed = _close_if_sloppy(raw)
    norm = _normalize(closed)
    if norm is None:
        return None, 1.0, 0.0, False
    scores = {"triangle": 1e9, "circle": 1e9, "zigzag": 1e9}
    half = ROTATION_RANGE_DEG
    step = ROTATION_STEP_DEG
    for deg in range(-half, half + 1, step):
        ang = math.radians(deg)
        c, s = math.cos(ang), math.sin(ang)
        rotated = np.column_stack((norm[:, 0] * c - norm[:, 1] * s, norm[:, 0] * s + norm[:, 1] * c))
        rn = _rescale(rotated)
        if rn is None:
            continue
        for name, tpl in _TEMPLATES.items():
            d = _cyclic_distance(rn, tpl)
            if d < scores[name]:
                scores[name] = d
    ranked = sorted(scores.items(), key=lambda kv: kv[1])
    best_name, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 1.0
    margin = second - best
    if best <= ACCEPT_SCORE and margin >= ACCEPT_MARGIN:
        return best_name, best, margin, True
    return None, best, margin, True
