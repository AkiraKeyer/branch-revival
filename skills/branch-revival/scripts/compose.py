"""Linear-light integration of transparent, scene-linear Cycles passes into the actual phone plate."""

import os, json

os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
import cv2, numpy as np
from pathlib import Path
import argparse, subprocess as sp
from revive import verify, parse_ids, safe_pass, PROFILE, workspace

C = None
CLEAN = None
cal = {}
cv2.setNumThreads(3)


def read(p, flags=1):
    p = Path(p)
    if p.suffix.lower() == ".exr":
        # imdecode may spill EXR to a path the Windows codec cannot open.
        # This CLI reads passes serially. Only the ASCII basename enters OpenCV.
        prior = Path.cwd()
        try:
            os.chdir(p.parent)
            a = cv2.imread(p.name, flags)
        finally:
            os.chdir(prior)
    else:
        a = cv2.imdecode(np.fromfile(str(p), np.uint8), flags)
    if a is None:
        raise ValueError(p)
    return a


def save(p, img):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(
        p.suffix,
        img,
        [cv2.IMWRITE_PNG_COMPRESSION, 2] if p.suffix == ".png" else [cv2.IMWRITE_JPEG_QUALITY, 98],
    )[1].tofile(p)


def env(key, d):
    return float(os.getenv("SC_" + key, str(d)))


def mix(a, b, t):
    return a + (b - a) * t


def linear(s):
    return np.where(s < 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def display(l):
    return np.where(l < 0.0031308, 12.92 * l, 1.055 * (np.maximum(l, 0) ** (1.0 / 2.4)) - 0.055)


def zoom(a, k):
    return (
        cv2.resize(a, (int(round(k * 960)), int(round(k * 540))), interpolation=cv2.INTER_AREA)
        if k != 4
        else a
    )


def plate(f, k=4):
    return zoom(read(CLEAN / ("%03d.png" % f)), k)


def sat(v):
    return np.clip(v, 0.0, 1.0)


def ss(a, b, v):
    t = sat((v - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def blur(a, s):
    if s < 0.21:
        return a
    if s > 10:
        fac = int(np.ceil(s / 9))
        return cv2.resize(
            cv2.GaussianBlur(
                cv2.resize(
                    a,
                    (max(1, a.shape[1] // fac), max(1, a.shape[0] // fac)),
                    interpolation=cv2.INTER_AREA,
                ),
                (0, 0),
                s / fac,
            ),
            (a.shape[1], a.shape[0]),
            interpolation=cv2.INTER_LINEAR,
        )
    return cv2.GaussianBlur(a, (0, 0), s)


def handmatte(p, f, k, x0=0, y0=0):
    mask = np.zeros(p.shape[:2], np.float32)
    mode = cal.get("occlusion", "none")
    if mode == "none":
        return mask
    maskfile = C / "mask" / ("%03d.png" % f)
    if maskfile.exists():
        mat = read(maskfile, cv2.IMREAD_GRAYSCALE)
        full = (
            cv2.resize(
                mat, (round(960 * k), round(540 * k)), interpolation=cv2.INTER_LINEAR
            ).astype("f")
            / 255.0
        )
        return full[
            round(y0 * k) : round(y0 * k) + p.shape[0], round(x0 * k) : round(x0 * k) + p.shape[1]
        ]
    if mode == "custom":
        return mask
    if mode not in ("left", "right"):
        raise ValueError("Check occlusion mode")
    f = cal.get("motion", range(283))[f]
    if not (0 <= f <= 63 or 76 <= f <= 125):
        return mask
    yy, xx = np.ogrid[: p.shape[0], : p.shape[1]]
    xx = xx.astype("f") / k + x0
    yy = yy.astype("f") / k + y0
    r, g, b = cv2.split(p.astype("f"))
    diff = r - b
    # Reject neutral whites and slightly ochre patches on the desk.
    coverage = ss(50.0, 116.0, r) * ss(5.0, 21.0, r - g)
    key = ss(17.5, 71.0, diff) * (0.23 + 0.77 * coverage)
    key = np.maximum(key, ss(17.0, 60.0, r - g) * ss(52.0, 119.0, r))
    # The exposed edge is still 40% paper when R-B reaches 60 code values.
    # Use a plateau sampled just inside the fingers, rather than a hard chroma key.
    d0 = max(1, int(round(8.5 * k)))
    peak = cv2.dilate(diff, np.ones((2 * d0 + 1, 2 * d0 + 1), np.uint8))
    peak = blur(peak, k * 1.6)
    near = ss(56.0, 95.0, peak)
    edge = sat((diff - 11.5) / np.clip(peak - 15.0, 66.0, 94.0))
    edge = mix(edge, ss(0.0, 1.0, edge), 0.30) * ss(9.0, 21.0, diff)
    edge = np.maximum(edge, 0.965 * ss(5.0, 85.0, r - g))
    physical = mix(key, edge, near * ss(49.0, 110.0, r))
    key = np.maximum(physical, ss(89.0, 99.0, diff))
    key *= ss(727.0, 650.0, xx if mode == "left" else 960.0 - xx) * ss(570.0, 531.0, yy)
    if f >= 80:
        key *= ss(133.0, 177.0, yy)
    if f < 40:
        key *= ss(46, 83, r)
    # Fingernail folds and creases surrounded by skin are opaque. They must not
    # leak a dark twig when a thumb quickly passes across the landing point.
    inside = cv2.distanceTransform(np.uint8(key > 0.43), cv2.DIST_L2, 5) / k
    inner = ss(1.95 if f <= 45 else 2.7, 5.15 if f <= 45 else 7.5, inside)
    key = mix(key, np.maximum(key, inner), 0.993)
    return sat(blur(key, 0.55 * k))


def layered(im, rgba0, info, options):
    f = info["frame"]
    k = im.shape[1] / 960.0
    x0, y0, x1, y1 = info["crop"]
    X, Y = int(round(x0 * k)), int(round(y0 * k))
    W, H = int(round(x1 * k)) - X, int(round(y1 * k)) - Y
    paper = read(Path(info["_paper_path"]), cv2.IMREAD_UNCHANGED)[:, :, ::-1].copy()
    if paper.shape != (*rgba0.shape[:2], 3) or not np.isfinite(paper).all():
        raise ValueError("Invalid paper pass")
    if rgba0.shape[:2] != (H, W):
        ik = 4.0 * info["pct"] / 100
        if max(abs(rgba0.shape[0] - (y1 - y0) * ik), abs(rgba0.shape[1] - (x1 - x0) * ik)) > 2.1:
            raise RuntimeError((rgba0.shape, info["crop"]))
        filt = cv2.INTER_AREA if k < ik else cv2.INTER_CUBIC
        paper = cv2.resize(paper, (W, H), interpolation=filt)
        rgba0 = cv2.resize(rgba0, (W, H), interpolation=filt)
    frame = im[Y : Y + H, X : X + W, ::-1].copy()
    raw = frame.astype("f") * (1.0 / 255)
    hand = handmatte(frame, f, k, x0, y0)
    source_frame = f
    f = cal.get("motion", range(283))[source_frame]
    if options.get("nohand"):
        hand.fill(0.0)
    alpha = sat(rgba0[:, :, 3])
    film = np.maximum(rgba0[:, :, :3], 0) / np.maximum(0.0002, alpha[:, :, None])
    del rgba0
    yy, xx = np.ogrid[:H, :W]
    xx = xx.astype("f") / k + x0
    yy = yy.astype("f") / k + y0
    edge = ss(0.0, 29.0, np.minimum(xx - x0, x1 - xx)) * ss(0.0, 29.0, np.minimum(yy - y0, y1 - yy))
    # A shadow catcher measures light transferred onto the paper. Estimate its
    # continuation a fraction of a photosite behind the real foreground edges.
    valid = 1.0 - ss(0.14, 0.94, alpha)
    sigma = 0.87 * k
    intr = blur(paper * valid[:, :, None], sigma)
    conf = blur(valid, sigma)
    mid = intr / np.maximum(0.001, conf[:, :, None])
    paper = mix(paper, mid, (ss(0.005, 0.12, conf) * ss(0.016, 0.61, alpha))[:, :, None])
    shade = 1.0 - np.clip(paper, 0.003, 1.13)
    del intr, mid, conf, valid
    weight = ss(0.0026, 0.047, np.abs(np.mean(shade, 2)))
    # Preserve green reflected light in the shadows and soft warm spill on white.
    shade = mix(shade, np.mean(shade, 2, keepdims=True), env("GRAYSHADOW", 0.30))
    shade *= (weight * edge)[:, :, None]
    if f < 42 and not cal.get("placed"):
        left, right = cal["support"][source_frame][:2]
        line = left[1] + (right[1] - left[1]) * (xx - left[0]) / max(1.0, right[0] - left[0])
        shade *= (
            ss(line - 9.0, line + 15.0, yy)
            * np.interp(f, [14, 17, 22, 28, 36, 41], [0.0, 0.03, 0.55, 0.84, 0.97, 1.0])
        )[:, :, None]
    if options.get("noshadow"):
        shade.fill(0)
    # Filmic response of the measured phone plate and the warm office white balance.
    ambient = np.float32(
        np.interp(f, [0, 60, 135, 198, 246, 282], [1.0, 1.0, 0.989, 0.967, 0.961, 0.96])
    )
    m = np.maximum(0.008, film.max(axis=2))
    veg = ss(-0.017, 0.095, (film[:, :, 1] - 0.997 * film[:, :, 0]) / m)
    tint = np.float32([env("RED", 1.018), env("GREEN", 1.006), env("BLUE", 1.023)])
    hue = film * (tint * env("GAIN", 2.02) * ambient) * (1.0 + veg * env("LEAF", 0.24))[:, :, None]
    del film, m
    on = float(np.interp(f, [14, 19, 21, 43, 46, 52], [0.0, 0.33, 1.0, 1.0, 0.6, 0.0]))
    if np.max(hand) > 0.015:
        restored = unscreen(raw, k, f, x0, y0, hand)
        bg = mix(raw, restored, ss(0.012, 0.315, hand)[:, :, None])
        del restored
        if on > 0.001:
            near = blur(hand, 10.5 * k)
            tight = blur(hand, 2.42 * k)
            hue *= 1.0 - (on * (0.51 * near + 0.31 * tight))[:, :, None] * np.float32(
                [0.76, 0.91, 1.01]
            )
            hue += np.float32([0.007, 0.002, 0.001]) * (near * on)[:, :, None]
        elif 82 <= f <= 109:
            # The open hand intercepts only a soft fraction of the front fill light.
            hue *= 1.0 - (blur(hand, 15 * k) * 0.156)[:, :, None] * np.float32([0.6, 0.89, 1.0])
    else:
        bg = raw
    # Light lime on the tips, olive at the root, delicate green spill under the leaves.
    v = ss(-0.012, 0.19, (hue[:, :, 1] - hue[:, :, 0]) / np.maximum(hue.max(2), 0.016))
    hue *= 1.0 + v[:, :, None] * np.float32([0.041, 0.124, -0.023])
    hue *= 1.0 + (v * ss(0.02, 0.29, hue[:, :, 1]))[:, :, None] * np.float32([0.146, 0.109, 0.012])
    hue = np.minimum(hue, 0.62) + 0.41 * (1.0 - np.exp(-np.maximum(0, hue - 0.62) / 0.41))
    lum = hue[:, :, 0] * 0.2126 + hue[:, :, 1] * 0.7152 + hue[:, :, 2] * 0.0722
    hue = mix(hue, lum[:, :, None], env("DESAT", 0.095))
    # Keep the bark fissures and the occluded base of each frond distinct.
    hue = hue * np.power(np.maximum(0.04, lum / 0.104), env("CONTRAST", 0.069))[:, :, None]
    hue += env("TOE", 0.0039) * (1.0 - sat(hue)) * np.float32([1.05, 0.97, 1.06])
    bg_lin = linear(bg)
    # Apply each pass once, in scene-linear color, before the lens PSF and grading.
    close = ss(0.56, 0.92, shade.mean(2))
    softpow = env("SHADE", 0.922) + env("DARKCONTACT", 0.306) * close
    light = np.maximum(0.004, 1.0 - shade) ** softpow[:, :, None]
    light *= 1.0 + np.clip(shade[:, :, 1:2], 0.0, 0.85) * np.float32([0.061, 0.028, -0.005])
    transmission = light * (1.0 - alpha)[:, :, None]
    surface = hue * alpha[:, :, None]
    layer = surface + transmission * bg_lin
    del light, transmission, surface, hue
    softness = env("FOOTPRINT", 0.302) * k
    if f <= 58 and not cal.get("placed"):
        softness += k * 0.116 * (1.0 - ss(48, 58, f))
    if f < 42 and not cal.get("placed"):
        softness += k * float(
            np.interp(f, [15, 22, 32, 36, 39, 42], [0.99, 0.83, 0.56, 0.43, 0.16, 0.015])
        )
    # Keep the camera's original texture and edge spread on unobstructed surfaces.
    lg = blur(layer, softness)
    w = ss(0.005, 0.94, blur(alpha, 0.47 * k))
    layer = mix(layer, lg, ss(0.0, 0.16, blur(alpha, 0.78 * k))[:, :, None])
    del lg
    comp = display(layer)
    detail = comp - blur(comp, 0.73 * k)
    comp += np.clip(detail, -0.139, 0.139) * (env("SHARP", 0.112) * w)[:, :, None]
    result = raw + (comp - bg) * (1.0 - hand)[:, :, None]
    if on > 0.001:
        touching = blur(alpha * (1.0 - hand), 3.65 * k) * hand
        result *= 1.0 - (0.25 * on * touching)[:, :, None]
    if not options.get("nonoise"):
        rng = np.random.default_rng(source_frame + 91217)
        tex = blur(rng.standard_normal(size=(H, W), dtype=np.float32), max(0.4, 0.184 * k))
        tex += blur(rng.standard_normal(size=(H, W), dtype=np.float32), max(0.4, 0.67 * k)) * 1.13
        result += (tex * w * (1.0 - hand) * env("GRAIN", 1.54) / 255)[:, :, None]
    if options.get("return_mattes"):
        return result, alpha, shade.mean(axis=2), hand
    product = im.copy()
    product[Y : Y + H, X : X + W] = np.uint8(np.rint(sat(result) * 255))[:, :, ::-1]
    return product


def get_rgba(src, f):
    folder = C / src
    meta = json.loads((folder / ("%03d.json" % f)).read_text())
    a = read(folder / ("%03d.exr" % f), cv2.IMREAD_UNCHANGED)
    if a.ndim != 3 or a.shape[2] != 4 or not np.all(np.isfinite(a)):
        raise ValueError(f"Invalid RGBA pass {f}")
    if meta.get("paper_bytes"):
        meta["_paper_path"] = str(folder / ("%03d.paper.exr" % f))
    return a[:, :, [2, 1, 0, 3]].copy(), meta


def unscreen(raw, k, f, x0, y0, hand):
    # Visible paper/laptop surrounding each open fingertip is a local clean plate.
    # Estimate it on the outer side of the defocus edge, including soft cast shade.
    unit = 4.8 if f <= 45 else (8.3 if f < 80 else 7.3)
    low = min(1.0, 0.84 / k)
    a = cv2.resize(raw, None, fx=low, fy=low, interpolation=cv2.INTER_AREA)
    g = cv2.resize(hand, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    weight = ss(0.17, 0.019, g)
    sigma = unit * k * low
    prem = blur(a * weight[:, :, None], sigma)
    norm = blur(weight, sigma)
    bg = prem / np.maximum(norm[:, :, None], 0.002)
    blend = ss(0.01, 0.18, norm)
    bg = mix(a, bg, blend[:, :, None])
    return cv2.resize(bg, (raw.shape[1], raw.shape[0]), interpolation=cv2.INTER_LINEAR)


def integrate(im, rgbfilm, info, options=None):
    if not info.get("paper_bytes"):
        raise ValueError("Missing light-transfer pass")
    return layered(im, rgbfilm, info, options or {})


def build(src, f, target=None, k=None, options=None):
    a, m = get_rgba(src, f)
    im = plate(f, 4 * m["pct"] / 100 if k is None else k)
    out = integrate(im, a, m, options)
    if target:
        save(Path(target) / ("%03d.png" % f), out)
    return out


def summary(src, f):
    a, m = get_rgba(src, f)
    v = a[:, :, 3]
    raw = a[:, :, :3]
    obj = v > 0.98
    pen = (v > 0.01) & (v < 0.72)
    nums = lambda a: (
        np.round(np.percentile(a, [1, 10, 50, 90, 99]), 5).tolist() if len(a) else "EMPTY"
    )
    print(
        "linear",
        f,
        a.shape,
        "coverage",
        round(obj.mean(), 4),
        "object",
        nums(raw[obj]),
        "partial",
        nums(raw[pen]),
        "alpha",
        nums(v[v > 0.003]),
        "max border",
        np.round([v[0].max(), v[-1].max(), v[:, 0].max(), v[:, -1].max()], 3).tolist(),
    )


def main():
    global C, CLEAN, cal
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("passes")
    p.add_argument("frames", nargs="+")
    p.add_argument(
        "--movie", type=Path, help="Encode the requested continuous span as silent BT.709 MP4"
    )
    p.add_argument("--profile", choices=sorted(PROFILE), default="hd")
    a = p.parse_args()
    C = workspace(a.work)
    CLEAN = C / "raw"
    safe_pass(a.passes)
    if (C / a.passes).resolve().parent != C or (C / a.passes).is_symlink():
        raise ValueError("Expected a local pass folder")
    cal = json.loads((C / "capture.json").read_text(encoding="utf8"))
    ids = parse_ids(a.frames)
    if a.movie:
        if ids != list(range(ids[0], ids[-1] + 1)):
            raise ValueError("Movie needs consecutive frame numbers")
        if a.movie.exists():
            raise FileExistsError(a.movie)
        if a.movie.suffix.lower() != ".mp4" or a.movie.resolve().is_relative_to(
            Path(__file__).resolve().parent.parent
        ):
            raise ValueError("Choose an MP4 outside the installed skill")
    _, missing, _ = verify(C, a.passes, [i for i in ids if i >= cal["show_frame"]], a.profile)
    if missing:
        raise ValueError(f"Missing passes for {missing}")
    k = 4 * PROFILE[a.profile][1] / 100
    out = C / "edit" / a.passes
    for j in ids:
        frame = plate(j, k) if j < cal.get("show_frame", 15) else build(a.passes, j)
        if frame.shape != (int(540 * k), int(960 * k), 3):
            raise ValueError(f"Incorrect frame size at {j}")
        save(out / ("%03d.png" % j), frame)
        print(j, frame.shape, flush=True)
    if a.movie:
        a.movie.parent.mkdir(exist_ok=True, parents=True)
        proc = sp.Popen(
            [
                "ffmpeg",
                "-v",
                "error",
                "-n",
                "-f",
                "image2pipe",
                "-c:v",
                "png",
                "-framerate",
                "30",
                "-i",
                "pipe:0",
                "-an",
                "-vf",
                "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                "-c:v",
                "libx264",
                "-x264-params",
                "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-crf",
                "7.5" if k <= 2 else "12",
                "-preset",
                "slow",
                "-maxrate",
                "58M" if k <= 2 else "135M",
                "-bufsize",
                "60M" if k <= 2 else "155M",
                "-g",
                "45",
                "-movie_timescale",
                "240000",
                "-colorspace",
                "bt709",
                "-color_primaries",
                "bt709",
                "-color_trc",
                "bt709",
                "-movflags",
                "+faststart",
                str(a.movie),
            ],
            stdin=-1,
        )
        try:
            for j in ids:
                proc.stdin.write((out / ("%03d.png" % j)).read_bytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding failed")
        r = sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=nb_frames,avg_frame_rate,color_space,color_primaries,color_transfer,width,height",
                "-of",
                "json",
                str(a.movie),
            ]
        )
        q = json.loads(r)["streams"][0]
        if not (
            int(q["nb_frames"]) == len(ids)
            and q["avg_frame_rate"] == "30/1"
            and (q["width"], q["height"]) == (int(960 * k), int(540 * k))
            and q.get("color_space")
            == q.get("color_transfer")
            == q.get("color_primaries")
            == "bt709"
        ):
            raise ValueError("Encoded stream validation failed")
        sp.run(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(a.movie), "-f", "null", "-"], check=True
        )
        print("validated", a.movie, len(ids))


if __name__ == "__main__":
    main()
