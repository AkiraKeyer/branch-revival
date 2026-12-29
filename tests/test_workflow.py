"""Local regression tests. No user video, Blender installation or network required."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "branch-revival" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import revive
import cv2
import numpy as np
import locate
import prepare
import track

QUAD = [[252, 160], [742, 178], [827, 438], [112, 399]]


def marks():
    return dict(
        paper={"0": QUAD},
        entry=13,
        focal_px=885,
        pinch={"12": [-400, 55, 53, 21], "25": [195, 205, 24, 13], "44": [340, 324, 0, 0]},
        tip=[682, 257],
        occlusion="left",
        beats={"land": 44, "near": 91, "peek": 138, "far": 184, "settle": 245},
    )


def placed():
    return dict(paper={"0": QUAD}, placed=True, contact=[340, 324], tip=[682, 257], focal_px=885)


def run_cli(*args):
    stream = io.StringIO()
    with patch.object(sys, "argv", ["revive", *map(str, args)]), contextlib.redirect_stdout(stream):
        revive.main()
    return stream.getvalue()


class Calibration(unittest.TestCase):
    def test_agent_example_and_retiming(self):
        md = (SCRIPTS.parent / "references" / "calibration.md").read_text(encoding="utf-8")
        cfg = json.loads(md.split("```json")[1].split("```")[0])
        sol = prepare.trajectory(cfg)
        self.assertLess(sol["residual"], 1.2)
        self.assertTrue(np.all(np.diff(sol["motion"]) > 0))
        self.assertEqual(len(sol["twig"]), 283)
        self.assertEqual(
            [round(sol["motion"][i]) for i in (13, 44, 91, 138, 184, 245)],
            [15, 42, 84, 121, 175, 247],
        )
        proof, _ = revive.frame_groups(sol, "proof")
        self.assertEqual(5, len(proof))
        self.assertEqual(proof[:1] + proof[2:], [44, 138, 184, 245])
        need, edit = revive.frame_groups(sol, "preview")
        self.assertTrue(set(proof) <= set(need))
        self.assertEqual(edit, list(range(85, 147)))
        need, edit = revive.frame_groups(sol, "render")
        self.assertEqual((len(need), len(edit)), (270, 283))
        self.assertEqual(sol["twig"][76], sol["twig"][282])

    def test_static_branch_starts_at_zero(self):
        sol = prepare.trajectory(placed())
        self.assertEqual(sol["show_frame"], 0)
        self.assertEqual(sol["twig"][0], sol["twig"][-1])
        self.assertEqual(sol["camera"][0], sol["camera"][-1])
        self.assertEqual(revive.frame_groups(sol, "proof")[0], [42, 94, 121, 175, 247])
        self.assertEqual(len(revive.frame_groups(sol, "render")[0]), 283)

    def test_bad_beats_or_paper(self):
        for extra in (
            {"entry": 44},
            {"entry": -1},
            {"entry": 1.6},
            {"beats": {"other": 4}},
            {"beats": {"peek": 172}},
            {"beats": {"settle": 280}},
            {"placed": "false"},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                prepare.motion(dict(marks(), **extra))
        for extra in (
            {"paper": {"0": list(reversed(QUAD))}},
            {"paper": {"000": QUAD}},
            {"paper": {"284": QUAD}},
            {"paper": {"0": [[4, 3]] * 4}},
            {"width_mm": 0},
            {"depth_mm": float("nan")},
            {"pinch": {"12": [40, 41, 4, 3], "44": [345, 210, 2, 0]}},
            {"tip": [float("inf"), 260]},
            {"pinch": {"20": [234, 256, 30, 0], "44": [345, 210, 0, 0]}},
            {"focal_px": 3},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                prepare.trajectory(dict(marks(), **extra))

    def test_automatic_proposal_with_blank_fallback(self):
        img = np.full((540, 960, 3), 52, np.uint8)
        self.assertIsNone(locate.quad_candidate(img))
        cv2.fillConvexPoly(img, np.array(QUAD, dtype="i"), (231, 234, 235))
        quad, error = locate.quad_candidate(img)
        self.assertLess(error, 3.0)
        self.assertLess(np.max(np.abs(quad - QUAD)), 5)

    def test_tracking_preserves_observed_corners_on_featureless_input(self):
        cfg = placed()
        cfg["paper"]["7"] = (np.array(QUAD) + [8, -2]).tolist()
        black = np.zeros((1080, 1920), np.uint8)
        with patch.object(track, "features", return_value=(black, black)):
            r = track.follow(Path("unused"), cfg)
        self.assertEqual(r["paper"]["0"], cfg["paper"]["0"])
        self.assertEqual(r["paper"]["7"], cfg["paper"]["7"])
        self.assertEqual(len(r["paper"]), 283)


class Operators(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="spring-")
        self.addCleanup(self.tmp.cleanup)
        self.job = Path(self.tmp.name) / "桌面 with spaces"
        self.job.mkdir()
        prepare.dump(
            self.job / "capture.json", dict(show_frame=15, land=42, motion=list(range(283)))
        )
        self.take = self.job / "take01"
        self.take.mkdir()

    def fixture_headers(self, n=42):
        # Header-only fixtures exercise bookkeeping, never composited as images.
        key = self.take / f"{n:03d}.json"
        h = b"v/1\x01" + bytes(2500)
        key.with_suffix(".exr").write_bytes(h)
        key.with_suffix(".paper.exr").write_bytes(h)
        prepare.dump(
            key,
            dict(
                frame=n,
                signature=revive.read_plan(self.job)[1],
                nbytes=len(h),
                paper_bytes=len(h),
                pct=50,
                samples=48,
                seconds=2.1,
            ),
        )
        return key

    def test_ranges_and_unsafe_names(self):
        self.assertEqual(revive.parse_ids(["0", "2-9-3", "2", "282"]), [0, 2, 5, 8, 282])
        self.assertEqual(revive.intervals([0, 1, 2, 7, 10, 11]), ["0-2", "7", "10-11"])
        for v in ("-1", "3-0", "1-3-0", "283", "0-282-", "0.5"):
            with self.assertRaises(ValueError):
                revive.parse_ids([v])
        for v in ("../main", "raw", "con", "Edit", "motioncheck", "A:2", "save", "check", "aux"):
            with self.assertRaises(ValueError):
                revive.safe_pass(v)
        with self.assertRaises(ValueError):
            revive.workspace(SCRIPTS / "work")

    def test_only_missing_ranges_planned(self):
        for n in (42, 93, 94, 95, 247):
            self.fixture_headers(n)
        with patch.object(revive.sp, "run") as run:
            result = run_cli("render", self.job, "--plan")
            self.assertIn("15-41 43-92 96-246 248-282", result)
            self.assertIn("0-282", result)
            self.assertIn("78-92 96-129 175", run_cli("preview", self.job, "--plan"))
            with self.assertRaisesRegex(ValueError, "121 175"):
                run_cli("proof", self.job, "--compose-only")
            self.assertIn("5 / 268", run_cli("status", self.job))
            run.assert_not_called()

    def test_incomplete_or_mixed_pass_cannot_be_reused(self):
        key = self.fixture_headers()

        def check():
            return revive.verify(self.job, "take01", [42], "hd")

        self.assertEqual(check()[0], [42])
        with self.assertRaisesRegex(ValueError, "different setup"):
            revive.verify(self.job, "take01", [42], "uhd")
        key.with_suffix(".exr").write_bytes(b"bad")
        self.assertEqual(check()[1], [42])
        key.with_suffix(".exr").write_bytes(bytes(2504))
        with self.assertRaisesRegex(ValueError, "header"):
            check()
        self.fixture_headers()
        with (self.job / "capture.json").open("ab") as f:
            f.write(b"\n")
        with self.assertRaisesRegex(ValueError, "different setup"):
            check()

    def test_missing_signature(self):
        key = self.fixture_headers()
        data = json.loads(key.read_text())
        del data["signature"]
        prepare.dump(key, data)
        with self.assertRaisesRegex(ValueError, "different setup"):
            run_cli("proof", self.job, "--compose-only")

    def test_pause_and_output_protection(self):
        (self.take / "PAUSE").touch()
        movie = self.job / "approved.mp4"
        movie.write_bytes(b"preserve")
        with patch.object(revive.sp, "run") as run:
            with self.assertRaisesRegex(ValueError, "PAUSE"):
                run_cli("proof", self.job)
            with self.assertRaises(FileExistsError):
                run_cli("render", self.job, "--output", movie)
            self.assertEqual(movie.read_bytes(), b"preserve")
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
