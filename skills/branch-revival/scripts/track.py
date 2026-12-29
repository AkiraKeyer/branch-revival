"""Interpolate measurements with optical flow on the physical support, never on the hand."""

from pathlib import Path
import argparse, json
import numpy as np, cv2
from prepare import N, series, dump, observations

cv2.setNumThreads(3)


def features(path):
    src = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_REDUCED_COLOR_2)
    if src is None:
        raise OSError(path)
    img = cv2.resize(src, (1920, 1080), interpolation=cv2.INTER_AREA)
    b, g, r = [v.astype("i") for v in cv2.split(img)]
    skin = ((r - b > 30) & (r - g > 12) & (r > 64)).astype("uint8") * 255
    skin = cv2.dilate(skin, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (47, 47)))
    l = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    low = cv2.GaussianBlur(l, (0, 0), 4.25)
    # A modest boost to low contrast registration marks inside the paper.
    return cv2.addWeighted(l, 3.6, low, -2.6, 0), skin


def step(gray, skin, nxt, hand, q):
    q = q * 2.0
    mask = np.zeros_like(gray)
    cv2.fillConvexPoly(mask, q.astype("i"), 255)
    mask = cv2.dilate(mask, np.ones((11, 11), np.uint8))
    mask[skin > 0] = 0
    a = cv2.goodFeaturesToTrack(gray, 420, 0.00032, 18, mask=mask, blockSize=5)
    if a is None or len(a) < 6:
        return None, 0
    kw = dict(
        winSize=(33, 33),
        maxLevel=4,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 28, 0.023),
    )
    b, t, e = cv2.calcOpticalFlowPyrLK(gray, nxt, a, None, **kw)
    rev, u, _ = cv2.calcOpticalFlowPyrLK(nxt, gray, b, None, **kw)
    a = a[:, 0]
    b = b[:, 0]
    keep = (
        (t[:, 0] == 1)
        & (u[:, 0] == 1)
        & (np.linalg.norm(rev[:, 0] - a, axis=1) < 1.2)
        & (e[:, 0] < 23.0)
    )
    xx, yy = np.round(b).astype("i").T
    keep &= (
        (xx >= 0)
        & (xx < 1920)
        & (yy >= 0)
        & (yy < 1080)
        & (hand[yy.clip(0, 1079), xx.clip(0, 1919)] == 0)
    )
    a = a[keep]
    b = b[keep]
    if len(a) < 6:
        return None, len(a)
    # Similarity steps are more stable on a nearly blank page than an unconstrained homography.
    mat, inliers = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2.04)
    if mat is None:
        return None, 0
    count = int(inliers.sum())
    subset = a[inliers.ravel() > 0]
    if count < 6 or count < 0.42 * len(a) or np.ptp(subset, axis=0).max() < 188:
        return None, count
    v = q @ mat[:, :2].T + mat[:, 2]
    if np.max(np.linalg.norm(v - q, axis=1)) > 112:
        return None, count
    return (v - q) * 0.5, count


def follow(work, cfg):
    observations(cfg["paper"], (4, 2))
    keys = sorted(map(int, cfg["paper"]))
    if len(keys) < 2:
        raise ValueError(
            "For a moving shot provide at least two observed paper poses. A fixed camera needs no flow."
        )
    q = series(cfg["paper"]).reshape(N, 4, 2)
    raw = work / "raw"
    lo, hi = keys[0], keys[-1]
    g, skin = features(raw / ("%03d.png" % lo))
    delta = np.zeros_like(q)
    valid = np.zeros(N, bool)
    for n in range(lo + 1, hi + 1):
        nxt, hand = features(raw / ("%03d.png" % n))
        d, count = step(g, skin, nxt, hand, q[n - 1])
        if d is None:
            delta[n] = q[n] - q[n - 1]
        else:
            delta[n] = d
            valid[n] = True
        g, skin = nxt, hand
        if n % 60 == 0:
            print("tracked", n, flush=True)
    refined = q.copy()
    accepted = []
    for a, b in zip(keys, keys[1:]):
        if b <= a + 1:
            continue
        offset = np.cumsum(delta[a + 1 : b + 1], axis=0)
        t = np.linspace(0.0, 1.0, b - a + 1)[1:, None, None]
        fill = q[a] + offset + (q[b] - q[a] - offset[-1]) * t
        err = np.linalg.norm(fill - q[a + 1 : b + 1], axis=2)
        rate = valid[a + 1 : b + 1].mean()
        take = bool(rate > 0.52 and err.max() < 19.0)
        if take:
            refined[a + 1 : b] = fill[:-1]
        accepted.append((a, b, take))
    assert np.max(abs(refined[keys] - q[keys])) < 1.0e-8
    print(
        "accepted spans",
        sum(v for _, _, v in accepted),
        "of",
        len(accepted),
        "fallback spans",
        [(a, b) for a, b, v in accepted if not v],
    )
    return dict(cfg, paper={str(k): np.round(v, 5).tolist() for k, v in enumerate(refined)})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("marks", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    if a.output.resolve() == a.marks.resolve():
        raise ValueError("Use a new file to preserve hand observations")
    cfg = json.loads(a.marks.read_text(encoding="utf-8-sig"))
    dump(a.output, follow(a.work, cfg))
