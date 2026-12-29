"""Optional full-length codec and composition smoke test with synthetic EXR fixtures.

This checks frame order, pre-roll, pass handling and encoding. It neither runs
Cycles nor provides evidence of photorealism. All output is temporary.
"""

import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "branch-revival" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import revive
import cv2
import numpy as np


def run():
    with tempfile.TemporaryDirectory(prefix="branch-fixture-") as directory:
        work = Path(directory) / "测试 clip"
        plates = work / "raw"
        passes = work / "synthetic"
        plates.mkdir(parents=True)
        passes.mkdir()
        shot = dict(
            land=42,
            show_frame=15,
            placed=False,
            occlusion="none",
            motion=list(range(283)),
            support=[[[240, 10], [720, 10], [838, 435], [111, 426]]] * 283,
        )
        (work / "capture.json").write_text(json.dumps(shot), encoding="utf8")
        sig = revive.read_plan(work)[1]
        plate = np.full((2160, 3840, 3), 191, "uint8")
        ok, encoding = cv2.imencode(".png", plate)
        assert ok
        save = Path.cwd()
        try:
            os.chdir(passes)
            for n in range(283):
                encoding.tofile(str(plates / f"{n:03d}.png"))
                if n < shot["show_frame"]:
                    continue
                rgba = np.zeros((180, 320, 4), "f")
                shadow = np.ones((180, 320, 3), "f")
                cv2.circle(rgba, (n + 16, 85), 14, (0.018, 0.126, 0.037, 1.0), -1)
                cv2.circle(shadow, (n + 13, 92), 19, (0.63, 0.64, 0.62), -1)
                fg = f"{n:03d}.exr"
                matte = f"{n:03d}.paper.exr"
                if not cv2.imwrite(fg, rgba) or not cv2.imwrite(matte, shadow):
                    raise RuntimeError("Missing OpenEXR codec")
                desc = dict(
                    frame=n,
                    crop=[400, 225, 560, 315],
                    pct=50,
                    samples=48,
                    signature=sig,
                    nbytes=Path(fg).stat().st_size,
                    paper_bytes=Path(matte).stat().st_size,
                )
                Path(f"{n:03d}.json").write_text(json.dumps(desc), encoding="utf8")
        finally:
            os.chdir(save)
        for stage in ("proof", "preview", "render"):
            cmd = [
                sys.executable,
                str(SCRIPTS / "revive.py"),
                stage,
                str(work),
                "--passes",
                "synthetic",
                "--compose-only",
            ]
            log = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT)
            if log.returncode:
                raise RuntimeError(log.stdout.decode(errors="replace")[-2500:])
            print("Synthetic", stage, "validated", flush=True)
        movie = work / "results" / "synthetic-render.mp4"
        stream = cv2.VideoCapture(str(movie))
        count = 0
        while True:
            ok, im = stream.read()
            if not ok:
                break
            if im.shape != (1080, 1920, 3):
                raise ValueError("Dimensions")
            band = im[530:541, 800:1120]
            diff = band[:, :, 1].astype(int) - band[:, :, 2]
            if count < 15:
                if diff.max() > 12:
                    raise ValueError(f"Pre-roll contaminated at frame {count}")
            else:
                if (
                    np.abs((np.nonzero(diff > 28)[1]).mean() - (count + 16)) > 3.5
                    or diff.max() < 28
                ):
                    raise ValueError(f"Frame order or color mismatch at frame {count}")
            count += 1
        stream.release()
        if count != 283:
            raise ValueError("Bad length")
        print("Synthetic clip verified, including all 283 decoded frames and pre-roll.")


if __name__ == "__main__":
    run()
