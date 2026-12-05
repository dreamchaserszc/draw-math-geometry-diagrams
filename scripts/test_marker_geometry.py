"""Regression checks for visible-edge attachment, vertex-hugging angle arcs, acute auto-avoidance, and parallel-arrow ban (v4.0.0)."""
import math
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from make_diagram import generate_svg


def simple_right():
    return {
        "canvas": {"width": 400, "height": 300},
        "lines": [{"from": [100, 200], "to": [300, 200]},
                  {"from": [100, 200], "to": [100, 50]}],
        "right_angles": [{"vertex": [100, 200], "toward1": [300, 200],
                          "toward2": [100, 50], "size": 20}],
    }


class MarkerGeometryTests(unittest.TestCase):
    def test_attached_legacy_marker(self):
        root = ET.fromstring(generate_svg(simple_right()))
        marker = next(e for e in root.iter() if e.get("data-role") == "right-angle")
        self.assertEqual(marker.get("d"), "M 120 200 L 120 180 L 100 180")

    def assert_floating_rejected(self, spec):
        with self.assertRaisesRegex(ValueError, "not attached to a drawn edge"):
            generate_svg(spec)

    def test_missing_edge(self):
        s = simple_right()
        s["lines"].pop()
        self.assert_floating_rejected(s)

    def test_displaced_vertex(self):
        s = simple_right()
        s["right_angles"][0].update(vertex=[110, 190], toward1=[300, 190], toward2=[110, 50])
        self.assert_floating_rejected(s)

    def test_wrong_half_ray(self):
        s = simple_right()
        s["right_angles"][0]["toward2"] = [100, 250]
        self.assert_floating_rejected(s)

    def test_short_edge(self):
        s = simple_right()
        s["lines"][1]["to"] = [100, 190]
        self.assert_floating_rejected(s)

    def test_gap_at_vertex(self):
        s = simple_right()
        s["lines"][1]["from"] = [100, 195]
        self.assert_floating_rejected(s)

    def test_nonperpendicular(self):
        s = simple_right()
        s["right_angles"][0]["toward2"] = [130, 50]
        with self.assertRaisesRegex(ValueError, "not perpendicular"):
            generate_svg(s)

    def test_tolerance_cannot_disable_check(self):
        s = simple_right()
        s["right_angles"][0]["tolerance"] = 1
        with self.assertRaisesRegex(ValueError, "tolerance must"):
            generate_svg(s)

    def test_named_marker_and_conflicting_coordinates(self):
        s = simple_right()
        s["named_points"] = [
            {"id": name, "at": at, "label_at": at}
            for name, at in [("O", [100, 200]), ("A", [300, 200]), ("B", [100, 50])]
        ]
        s["right_angles"] = [{"vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "B"}]
        self.assertIn('data-role="right-angle"', generate_svg(s))
        s["right_angles"][0]["vertex"] = [150, 200]
        with self.assertRaisesRegex(ValueError, "conflicts with point ids"):
            generate_svg(s)

    def test_missing_named_point(self):
        s = simple_right()
        s["right_angles"] = [{"vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "B"}]
        with self.assertRaisesRegex(ValueError, "not a named point"):
            generate_svg(s)

    def test_slanted_right_marker_is_attached(self):
        s = simple_right()
        s["lines"] = [{"from": [100, 150], "to": [200, 50]},
                      {"from": [100, 150], "to": [200, 250]}]
        s["right_angles"] = [{"vertex": [100, 150], "toward1": [200, 50], "toward2": [200, 250]}]
        self.assertIn('data-role="right-angle"', generate_svg(s))

    def test_numbered_angle_draws_vertex_arc_by_default_and_can_opt_out(self):
        s = simple_right()
        s["right_angles"] = []
        s["named_points"] = [
            {"id": name, "at": at, "label_at": at}
            for name, at in [("O", [100, 200]), ("A", [300, 200]), ("B", [100, 50])]
        ]
        s["angle_vertices"] = [{"vertex_id": "O", "ray_point_ids": ["A", "B"]}]
        s["angle_labels"] = [{"text": "1", "vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "B"}]
        root = ET.fromstring(generate_svg(s))
        arcs = [e for e in root.iter() if e.get("data-role") == "angle-arc"]
        self.assertEqual(len(arcs), 1)
        label = next(e for e in root.iter() if e.get("data-role") == "angle-label")
        self.assertEqual(label.text, "1")
        self.assertGreater(float(label.get("x")), 100)
        self.assertLess(float(label.get("y")), 200)
        # Opt-out works cleanly
        s["angle_labels"][0]["show_arc"] = False
        root2 = ET.fromstring(generate_svg(s))
        self.assertEqual(len([e for e in root2.iter() if e.get("data-role") == "angle-arc"]), 0)

    def test_acute_25_degree_angle_with_12pt_font_auto_fits(self):
        rad = math.radians(25.0)
        bx, by = 150 + 320 * math.cos(rad), 360 - 320 * math.sin(rad)
        s = {
            "canvas": {"width": 920, "height": 540},
            "style": {"font_size": 65},
            "lines": [{"from": [150, 360], "to": [520, 360]},
                      {"from": [150, 360], "to": [bx, by]}],
            "named_points": [
                {"id": "O", "at": [150, 360], "label_at": [110, 380]},
                {"id": "A", "at": [520, 360], "label_at": [540, 370]},
                {"id": "B", "at": [bx, by], "label_at": [bx + 15, by - 10]},
            ],
            "angle_vertices": [{"vertex_id": "O", "ray_point_ids": ["A", "B"]}],
            "angle_labels": [{"text": "1", "vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "B"}],
        }
        svg = generate_svg(s)
        self.assertIn('data-role="angle-arc"', svg)
        self.assertIn('data-role="angle-label"', svg)

    def test_parallel_arrow_marks_rejected(self):
        s = simple_right()
        s["labels"] = [{"text": ">>", "at": [200, 200]}]
        with self.assertRaisesRegex(ValueError, "平行"):
            generate_svg(s)
        s2 = simple_right()
        s2["parallel_marks"] = [{"on": "AB"}]
        with self.assertRaisesRegex(ValueError, "parallel_marks"):
            generate_svg(s2)

    def test_contact_sheet_batch_renderer(self):
        script = Path(__file__).resolve().parent / "render_contact_sheet.js"
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "q1.svg").write_text(generate_svg(simple_right()), encoding="utf-8")
            (d / "q2.svg").write_text(generate_svg(simple_right()), encoding="utf-8")
            proc = subprocess.run(["node", str(script), str(d)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((d / "q1.png").is_file())
            self.assertTrue((d / "q2.png").is_file())
            self.assertTrue((d / "_contact_sheet.png").is_file())

    def test_bottom_left_vertex_label_auto_nudges_off_vertex(self):
        spec = {
            "canvas": {"width": 920, "height": 540},
            "style": {"font_size": 65},
            "lines": [
                {"from": [260, 430], "to": [660, 430]},
                {"from": [260, 430], "to": [497, 148]},
                {"from": [497, 148], "to": [660, 430]},
            ],
            "named_points": [
                {"id": "A", "at": [497, 148], "label_at": [472, 106]},
                {"id": "B", "at": [260, 430], "label_at": [236, 462]},
                {"id": "C", "at": [660, 430], "label_at": [684, 462]},
            ],
        }
        root = ET.fromstring(generate_svg(spec))
        b_label = next(
            e for e in root.iter()
            if e.get("data-role") == "named-point-label" and e.get("data-point-id") == "B"
        )
        lx, ly = float(b_label.get("x")), float(b_label.get("y"))
        # Right edge of 'B' (lx + 0.64*65) or top edge (ly - 0.72*65) must clear vertex (260, 430)
        box_x0, box_y0, box_x1, box_y1 = lx - 0.04 * 65, ly - 0.72 * 65, lx + 0.64 * 65, ly + 0.04 * 65
        dist_to_b = math.hypot(max(box_x0 - 260, 0.0, 260 - box_x1), max(box_y0 - 430, 0.0, 430 - box_y1))
        self.assertGreaterEqual(dist_to_b, 8.0)

    def test_v410_aligned_scale_defaults_on_920_canvas_and_base_spec(self):
        import json
        base_spec_path = Path(__file__).resolve().parents[1] / "assets" / "base-spec.json"
        base_svg = ET.fromstring(generate_svg(json.loads(base_spec_path.read_text(encoding="utf-8"))))
        stroke_group = next(e for e in base_svg.iter() if e.get("stroke-width") is not None)
        text_group = next(e for e in base_svg.iter() if e.get("font-size") is not None)
        self.assertEqual(float(stroke_group.get("stroke-width")), 5.0)
        self.assertEqual(float(text_group.get("font-size")), 62.0)

        spec_no_style = {
            "canvas": {"width": 920, "height": 540},
            "lines": [
                {"from": [200, 400], "to": [700, 400]},
                {"from": [200, 400], "to": [200, 120]},
                {"from": [200, 400], "to": [620, 180]},
            ],
            "named_points": [
                {"id": "O", "at": [200, 400], "label_at": [162, 434]},
                {"id": "A", "at": [700, 400], "label_at": [728, 412]},
                {"id": "B", "at": [200, 120], "label_at": [168, 102]},
                {"id": "C", "at": [620, 180], "label_at": [644, 174]},
            ],
            "angle_vertices": [{"vertex_id": "O", "ray_point_ids": ["A", "B", "C"]}],
            "right_angles": [{"vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "B"}],
            "angle_labels": [{"text": "28°", "vertex_id": "O", "ray1_point_id": "A", "ray2_point_id": "C"}],
        }
        root = ET.fromstring(generate_svg(spec_no_style))
        sg = next(e for e in root.iter() if e.get("stroke-width") is not None)
        tg = next(e for e in root.iter() if e.get("font-size") is not None)
        ra = next(e for e in root.iter() if e.get("data-role") == "right-angle")
        al = next(e for e in root.iter() if e.get("data-role") == "angle-label")
        self.assertEqual(float(sg.get("stroke-width")), 5.0)
        self.assertEqual(float(tg.get("font-size")), 62.0)
        self.assertEqual(ra.get("d"), "M 226 400 L 226 374 L 200 374")
        self.assertLessEqual(float(al.get("font-size")), 50.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
