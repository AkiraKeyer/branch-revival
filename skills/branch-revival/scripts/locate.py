"""Suggest A4 corners for an agent to inspect. Never silently replace a calibration."""

import cv2
import numpy as np
from prepare import solve, dump


def quad_candidate(frame):
    """Find plausible horizontal, near-neutral rectangular supports in a 960 x 540 proxy."""
    if frame.shape != (540, 960, 3):
        raise ValueError("Measure on a 960 x 540 proxy")
    smooth = cv2.GaussianBlur(frame, (5, 5), 1.2)
    lab = cv2.cvtColor(smooth, cv2.COLOR_BGR2LAB)
    lum = lab[:, :, 0]
    # Include chroma edges. A white sheet on a warm white desk can have almost no luminance contrast.
    edge = cv2.Canny(lum, 14, 44)
    for chan in (1, 2):
        c = np.clip((lab[:, :, chan].astype("i") - 128) * 5 + 128, 0, 255).astype("uint8")
        edge |= cv2.Canny(cv2.GaussianBlur(c, (5, 5), 1.4), 17, 48)
    planes = [cv2.morphologyEx(edge, cv2.MORPH_CLOSE, np.ones((s, s), np.uint8)) for s in (3, 9)]
    chroma = np.linalg.norm(lab[:, :, 1:].astype("f") - 128, axis=2)
    for bright, tint in ((129, 7.5), (155, 13), (194, 22), (220, 30)):
        lowchroma = ((lum >= bright) & (chroma <= tint)).astype("uint8") * 255
        planes.append(cv2.morphologyEx(lowchroma, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8)))
    pool = []
    for picture in planes:
        contours, _ = cv2.findContours(picture, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            area = cv2.contourArea(contour)
            if not 0.095 * 960 * 540 < area < 0.925 * 960 * 540:
                continue
            hull = cv2.convexHull(contour)
            if area < 0.87 * cv2.contourArea(hull):
                continue
            for tol in (0.012, 0.024, 0.034):
                p = cv2.approxPolyDP(hull, tol * cv2.arcLength(hull, True), True)
                if len(p) != 4:
                    continue
                p = p[:, 0].astype(float)
                # Sort the two top points from left to right, then the bottom pair in reverse.
                t, b = np.split(p[np.argsort(p[:, 1])], 2)
                q = np.vstack((t[np.argsort(t[:, 0])], b[np.argsort(-b[:, 0])]))
                if np.any(q.min(0) < 3) or np.any(q.max(0) > [956, 536]):
                    continue
                if not cv2.isContourConvex(q.astype("f")):
                    continue
                widths = np.linalg.norm(q[[1, 2]] - q[[0, 3]], axis=1)
                sides = np.linalg.norm(q[[0, 1]] - q[[3, 2]], axis=1)
                if min(widths) < 162 or min(sides) < 73 or widths[0] > 1.14 * widths[1]:
                    continue
                if not 0.98 < np.mean(widths) / np.mean(sides) < 3.55:
                    continue
                if np.min(q[[2, 3], 1]) - np.max(q[:2, 1]) < 36:
                    continue
                try:
                    errors = solve(q, 878.0)[2]
                    # Approximation may cut corners, especially after morphological closing.
                    # Use only local edges when they also improve the geometric fit.
                    for radius in (17, 8):
                        refined = cv2.cornerSubPix(
                            lum,
                            q.astype("f"),
                            (radius, radius),
                            (-1, -1),
                            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.025),
                        ).astype(float)
                        if np.linalg.norm(refined - q, axis=1).max() > radius:
                            continue
                        err = solve(refined, 878.0)[2]
                        if err.max() < errors.max() and err.mean() <= errors.mean():
                            q, errors = refined, err
                except (ValueError, RuntimeError, cv2.error):
                    continue
                if errors.max() > 15.0:
                    continue
                m = np.zeros_like(lum)
                cv2.fillConvexPoly(m, q.astype("i"), 255)
                if np.mean(lum[m > 0] > 126) < 0.68:
                    continue
                value = (
                    area / (960 * 540)
                    - 0.024 * errors.mean()
                    - 0.00045 * np.linalg.norm(q.mean(0) - [480, 310])
                )
                pool.append((value, q, errors.max()))
                break
    if not pool:
        return None
    score, q, err = max(pool, key=lambda x: x[0])
    if score < 0.032:
        return None
    return q, round(float(err), 2)


def suggest(work, ids, img, store_image):
    paper = {}
    skipped = []
    for n in ids:
        v = img(work, n)
        candidate = quad_candidate(v)
        if candidate is None:
            skipped.append(n)
            continue
        q, err = candidate
        paper[str(n)] = q.tolist()
        pts = q.astype("i")
        cv2.polylines(v, [pts], True, (60, 167, 39), 2, cv2.LINE_AA)
        for j, pt in enumerate(pts):
            cv2.circle(v, pt, 6, (72, 81, 203), -1, cv2.LINE_AA)
            cv2.putText(
                v,
                chr(65 + j),
                pt + [8, -7],
                cv2.FONT_HERSHEY_SIMPLEX,
                0.59,
                (53, 89, 24),
                2,
                cv2.LINE_AA,
            )
        cv2.putText(
            v,
            f"CHECK   {n:03d}      A4 residual: {err}px",
            (12, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (50, 109, 24),
            2,
            cv2.LINE_AA,
        )
        store_image(work / "boards" / f"{n:03d}-candidate.jpg", v)
    dest = work / "boards" / "paper-candidates.json"
    dest.parent.mkdir(exist_ok=True, parents=True)
    dump(dest, {"paper": paper, "unresolved": skipped})
    print("A4 suggestions:", len(paper), "/", len(ids), "inspect the overlays before using", dest)
    if skipped:
        print("Measure manually on the frame grids:", *skipped)
