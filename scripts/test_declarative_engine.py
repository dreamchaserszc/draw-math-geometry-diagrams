#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression and gate tests for scripts/make_declarative_diagram.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from make_declarative_diagram import build_diagram  # noqa: E402


class TestDeclarativeDiagramEngine(unittest.TestCase):
    def test_builtin_templates_cli_and_png(self) -> None:
        templates = [
            SKILL_DIR / "assets" / "declarative-function-template.json",
            SKILL_DIR / "assets" / "declarative-folding-template.json",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for tpl in templates:
                svg_out = tmp_dir / f"{tpl.stem}.svg"
                png_out = tmp_dir / f"{tpl.stem}.png"
                rep_out = tmp_dir / f"{tpl.stem}_report.json"
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPTS_DIR / "make_declarative_diagram.py"),
                        str(tpl),
                        str(svg_out),
                        "--png",
                        str(png_out),
                        "--report",
                        str(rep_out),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                self.assertTrue(svg_out.exists() and svg_out.stat().st_size > 200)
                self.assertTrue(png_out.exists() and png_out.stat().st_size > 1000)
                rep = json.loads(rep_out.read_text(encoding="utf-8"))
                self.assertEqual(rep["status"], "PASS")
                self.assertEqual(rep["max_curve_incidence_error_px"], 0.0)
                self.assertLess(rep["max_invariant_residual"], 1e-5)

    def test_hyperbola_and_linear_intersection_zero_drift(self) -> None:
        spec = {
            "title": "反比例函数 y=4/x 与一次函数 y=x-3 交点 A, B",
            "paper_width_cm": 6.2,
            "equal_scale": True,
            "axes": {"x": [-5.2, 5.5], "y": [-5.2, 4.8]},
            "curves": [
                {"id": "hyp", "expr": "4/x", "branches": [[-4.8, -0.82], [0.82, 4.8]]},
                {"id": "lin", "expr": "x - 3", "domain": [-2.2, 5.0]},
            ],
            "named_points": [
                {"id": "A", "from_curve_intersect": {"curve1": "hyp", "curve2": "lin", "branch": "left"}, "show_marker": True},
                {"id": "B", "from_curve_intersect": {"curve1": "hyp", "curve2": "lin", "branch": "right"}, "show_marker": True},
                {"id": "C", "from_curve_x_intercept": "lin", "show_marker": True},
            ],
            "lines": [
                {"from": "O", "to": "A", "dashed": True, "role": "auxiliary"},
                {"from": "O", "to": "B", "dashed": True, "role": "auxiliary"},
            ],
        }
        _, rep = build_diagram(spec)
        self.assertAlmostEqual(rep["points_math"]["A"][0], -1.0, places=5)
        self.assertAlmostEqual(rep["points_math"]["A"][1], -4.0, places=5)
        self.assertAlmostEqual(rep["points_math"]["B"][0], 4.0, places=5)
        self.assertAlmostEqual(rep["points_math"]["B"][1], 1.0, places=5)
        self.assertEqual(rep["max_curve_incidence_error_px"], 0.0)
        self.assertEqual(rep["curve_incidence_errors_px"]["hyp:A"], 0.0)
        self.assertEqual(rep["curve_incidence_errors_px"]["lin:A"], 0.0)
        self.assertEqual(rep["curve_incidence_errors_px"]["hyp:B"], 0.0)
        self.assertEqual(rep["curve_incidence_errors_px"]["lin:B"], 0.0)

    def test_circle_thales_secant_and_rotation(self) -> None:
        spec = {
            "title": "直径 AB 所对圆周角 ∠ACB=90° 及绕点 A 逆时针旋转 60°",
            "paper_width_cm": 6.0,
            "equal_scale": True,
            "circles": [{"id": "cO", "diameter": ["A", "B"]}],
            "named_points": [
                {"id": "A", "xy": [-3, 0], "show_marker": False},
                {"id": "B", "xy": [3, 0], "show_marker": False},
                {"id": "O", "from_circle_center": "cO", "show_marker": True},
                {"id": "C", "on_circle": {"circle": "cO", "deg": 125}, "show_marker": False},
                {"id": "P", "xy": [0, -1.2], "hidden": True},
                {"id": "D", "from_line_circle_intersect": {"line": ["C", "P"], "circle": "cO", "exclude": "C"}, "show_marker": False},
                {"id": "C'", "from_rotate": {"point": "C", "center": "A", "deg": 60}, "show_marker": False},
            ],
            "lines": [
                {"from": "A", "to": "B"},
                {"from": "A", "to": "C"},
                {"from": "B", "to": "C"},
                {"from": "C", "to": "D", "dashed": True, "role": "auxiliary"},
                {"from": "A", "to": "C'", "dashed": True, "role": "crease"},
                {"from": "C", "to": "C'", "dashed": True, "role": "auxiliary"},
            ],
            "right_angles": [{"vertex": "C", "ray1": "A", "ray2": "B"}],
        }
        _, rep = build_diagram(spec)
        self.assertLess(rep["max_invariant_residual"], 1e-5)

    def test_rejects_anisotropic_scale_with_reflection(self) -> None:
        bad_spec = {
            "equal_scale": False,
            "named_points": [
                {"id": "A", "xy": [0, 0]},
                {"id": "B", "xy": [4, 4]},
                {"id": "P", "xy": [3, 0]},
                {"id": "P'", "from_reflect": {"point": "P", "line": ["A", "B"]}},
            ],
            "lines": [{"from": "A", "to": "B"}],
        }
        with self.assertRaisesRegex(ValueError, "equal_scale=true"):
            build_diagram(bad_spec)

    def test_rejects_fake_right_angle(self) -> None:
        bad_spec = {
            "equal_scale": True,
            "named_points": [
                {"id": "A", "xy": [0, 0]},
                {"id": "B", "xy": [4, 0]},
                {"id": "C", "xy": [2, 3]},
            ],
            "lines": [{"from": "A", "to": "B"}, {"from": "A", "to": "C"}],
            "right_angles": [{"vertex": "A", "ray1": "B", "ray2": "C"}],
        }
        with self.assertRaisesRegex(ValueError, "not perpendicular"):
            build_diagram(bad_spec)


if __name__ == "__main__":
    unittest.main()
