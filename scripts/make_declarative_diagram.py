#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Declarative Math Geometry & Function Diagram Engine for draw-math-geometry-diagrams.

Core Guarantees:
1. Zero Curve-Point Drift (0.000 px):
   Curve keypoints (`on_curve`, `from_vertex`, `from_curve_x_intercept`,
   `from_curve_y_intercept`, `from_parabola_mirror`, `from_curve_intersect`)
   are computed directly from equations and injected as literal shared nodes
   into the serialized SVG `<path>` of every owning curve.
2. Zero Isometric Distortion:
   Reflections (`from_reflect`), rotations (`from_rotate`), perpendicular feet
   (`from_foot`), bisectors, circles, and right-angle markers run in exact 2D
   Euclidean coordinates with mandatory `equal_scale: true` and hard invariant
   verification gates.
3. Renderer-Proof Minimalist SVG:
   Explicit dashed ink segments (both endpoints guaranteed inked), explicit
   arrowheads, separate positioned `<text>` elements avoiding `<tspan>` kerning
   bugs across MuPDF / Chromium / librsvg / Word.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import re
import sys
from html import escape
from pathlib import Path
from typing import Any, Callable

try:
    from render_svg_png import render_svg_to_png
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from render_svg_png import render_svg_to_png

SAFE_FUNCS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "abs": abs,
    "pi": math.pi,
    "e": math.e,
}

Pt = tuple[float, float]


def eval_expr(expr: str | int | float, x: float | None = None) -> float:
    if isinstance(expr, (int, float)):
        return float(expr)
    env = dict(SAFE_FUNCS)
    if x is not None:
        env["x"] = float(x)

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in env:
            return float(env[node.id])
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = _eval(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            l, r = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Add):
                return l + r
            if isinstance(node.op, ast.Sub):
                return l - r
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                return l / r
            if isinstance(node.op, ast.Pow):
                return l ** r
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = env.get(node.func.id)
            if callable(fn) and len(node.args) == 1:
                return float(fn(_eval(node.args[0])))
        raise ValueError(f"Unsupported expression syntax: {expr!r}")

    return _eval(ast.parse(str(expr).strip(), mode="eval").body)


def fit_poly_deg2(expr: str) -> tuple[float, float, float] | None:
    """Return (a, b, c) if expr == a*x^2 + b*x + c everywhere, else None."""
    try:
        y0 = eval_expr(expr, 0.0)
        yp = eval_expr(expr, 1.0)
        ym = eval_expr(expr, -1.0)
        c = y0
        a = 0.5 * (yp + ym) - c
        b = 0.5 * (yp - ym)
        for tx in (0.5, -2.0, 2.5, 3.1):
            if abs((a * tx * tx + b * tx + c) - eval_expr(expr, tx)) > 1e-8:
                return None
        return (a, b, c)
    except Exception:
        return None


def find_numeric_roots(fn: Callable[[float], float], intervals: list[tuple[float, float]], steps: int = 480) -> list[float]:
    """Find real roots of fn(x)=0 across intervals, rejecting vertical asymptotes."""
    roots: list[float] = []

    def safe_f(xv: float) -> float | None:
        try:
            val = fn(xv)
            return val if math.isfinite(val) else None
        except Exception:
            return None

    for xa, xb in intervals:
        if xb < xa:
            xa, xb = xb, xa
        xs = [xa + (xb - xa) * i / steps for i in range(steps + 1)]
        vals = [safe_f(xv) for xv in xs]
        for i in range(steps):
            x0, x1 = xs[i], xs[i + 1]
            v0, v1 = vals[i], vals[i + 1]
            if v0 is None or v1 is None:
                continue
            if abs(v0) <= 1e-12:
                roots.append(x0)
                continue
            if v0 * v1 <= 0.0:
                lo, hi = x0, x1
                flo, fhi = v0, v1
                ok = True
                for _ in range(64):
                    mid = 0.5 * (lo + hi)
                    fmid = safe_f(mid)
                    if fmid is None:
                        ok = False
                        break
                    if abs(fmid) <= 1e-14:
                        lo = hi = mid
                        break
                    if flo * fmid <= 0.0:
                        hi, fhi = mid, fmid
                    else:
                        lo, flo = mid, fmid
                if ok:
                    cand = 0.5 * (lo + hi)
                    fc = safe_f(cand)
                    if fc is not None and abs(fc) <= 1e-7:
                        roots.append(cand)

    roots.sort()
    dedup: list[float] = []
    for r in roots:
        if not dedup or abs(r - dedup[-1]) > 1e-5:
            dedup.append(r)
    return dedup


def v_sub(a: Pt, b: Pt) -> Pt:
    return (a[0] - b[0], a[1] - b[1])


def v_add(a: Pt, b: Pt) -> Pt:
    return (a[0] + b[0], a[1] + b[1])


def v_mul(a: Pt, k: float) -> Pt:
    return (a[0] * k, a[1] * k)


def v_dot(a: Pt, b: Pt) -> float:
    return a[0] * b[0] + a[1] * b[1]


def v_cross(a: Pt, b: Pt) -> float:
    return a[0] * b[1] - a[1] * b[0]


def v_len(a: Pt) -> float:
    return math.hypot(a[0], a[1])


def dist(a: Pt, b: Pt) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def unit(a: Pt, b: Pt) -> Pt:
    d = v_sub(b, a)
    L = v_len(d)
    if L <= 1e-12:
        raise ValueError(f"Zero-length direction between {a} and {b}")
    return (d[0] / L, d[1] / L)


def foot_on_line(p: Pt, a: Pt, b: Pt) -> Pt:
    u = v_sub(b, a)
    L2 = v_dot(u, u)
    if L2 <= 1e-18:
        raise ValueError("Degenerate line in foot_on_line")
    t = v_dot(v_sub(p, a), u) / L2
    return (a[0] + t * u[0], a[1] + t * u[1])


def reflect_across_line(p: Pt, a: Pt, b: Pt) -> Pt:
    h = foot_on_line(p, a, b)
    return (2.0 * h[0] - p[0], 2.0 * h[1] - p[1])


def rotate_around(p: Pt, center: Pt, degrees_ccw: float) -> Pt:
    rad = math.radians(degrees_ccw)
    ca, sa = math.cos(rad), math.sin(rad)
    dx, dy = p[0] - center[0], p[1] - center[1]
    return (center[0] + dx * ca - dy * sa, center[1] + dx * sa + dy * ca)


def intersect_lines(a1: Pt, a2: Pt, b1: Pt, b2: Pt) -> Pt:
    r = v_sub(a2, a1)
    s = v_sub(b2, b1)
    denom = v_cross(r, s)
    if abs(denom) <= 1e-12:
        raise ValueError("Parallel or coincident lines have no unique intersection")
    t = v_cross(v_sub(b1, a1), s) / denom
    return (a1[0] + t * r[0], a1[1] + t * r[1])


def intersect_line_circle(a: Pt, b: Pt, center: Pt, radius: float) -> list[Pt]:
    d = v_sub(b, a)
    f = v_sub(a, center)
    A = v_dot(d, d)
    B = 2.0 * v_dot(f, d)
    C = v_dot(f, f) - radius * radius
    disc = B * B - 4.0 * A * C
    if disc < -1e-9:
        raise ValueError("Line misses circle (discriminant < 0)")
    s = math.sqrt(max(0.0, disc))
    t1 = (-B - s) / (2.0 * A)
    t2 = (-B + s) / (2.0 * A)
    p1 = (a[0] + t1 * d[0], a[1] + t1 * d[1])
    p2 = (a[0] + t2 * d[0], a[1] + t2 * d[1])
    return [p1] if dist(p1, p2) <= 1e-9 else [p1, p2]


def seg_point_dist(p: Pt, a: Pt, b: Pt) -> float:
    u = v_sub(b, a)
    L2 = v_dot(u, u)
    if L2 <= 1e-12:
        return dist(p, a)
    t = max(0.0, min(1.0, v_dot(v_sub(p, a), u) / L2))
    return dist(p, (a[0] + t * u[0], a[1] + t * u[1]))


def seg_intersects_box(a: Pt, b: Pt, box: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = box
    lo, hi = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p_val, q_val in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p_val) <= 1e-12:
            if q_val < 0:
                return False
        else:
            r = q_val / p_val
            if p_val < 0:
                lo = max(lo, r)
            else:
                hi = min(hi, r)
    return lo <= hi


def build_explicit_dashed_path(p1: Pt, p2: Pt, dash_len: float = 9.0, gap_len: float = 6.0) -> str:
    """Split segment p1->p2 into whole ink dashes so BOTH endpoints have ink on all renderers."""
    L = dist(p1, p2)
    if L <= dash_len * 1.2:
        return f"M {p1[0]:.3f} {p1[1]:.3f} L {p2[0]:.3f} {p2[1]:.3f}"
    period = dash_len + gap_len
    n = max(2, round((L + gap_len) / period))
    ratio = dash_len / period
    actual_unit = L / (n * ratio + (n - 1) * (1.0 - ratio))
    d_step = actual_unit * ratio
    g_step = actual_unit * (1.0 - ratio)
    u = unit(p1, p2)
    parts = []
    pos = 0.0
    for i in range(n):
        s = v_add(p1, v_mul(u, pos))
        e = p2 if i == n - 1 else v_add(p1, v_mul(u, min(L, pos + d_step)))
        parts.append(f"M {s[0]:.3f} {s[1]:.3f} L {e[0]:.3f} {e[1]:.3f}")
        pos += d_step + g_step
    return " ".join(parts)


def format_math_label_svg(
    raw: str,
    x: float,
    y: float,
    font_size: float,
    fill: str = "#111111",
) -> str:
    """Renderer-proof math label (avoids adjacent <tspan> kerning bugs in MuPDF/SVG)."""
    s = raw.strip().replace("'", "′")
    font = "'Times New Roman', Times, serif"
    if re.fullmatch(r"[-+0-9.°/]+", s):
        return (
            f'  <text x="{x:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{font_size:.2f}" font-style="normal" text-anchor="middle">{escape(s)}</text>'
        )
    if re.fullmatch(r"[A-Za-z\u0370-\u03ff]+′*", s):
        return (
            f'  <text x="{x:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{font_size:.2f}" font-style="italic" text-anchor="middle">{escape(s)}</text>'
        )
    m_sub = re.fullmatch(r"([A-Za-z\u0370-\u03ff]+)_([0-9a-zA-Z]+)", s)
    if m_sub:
        base, sub = m_sub.group(1), m_sub.group(2)
        sub_sz = font_size * 0.70
        base_x = x - sub_sz * 0.28
        sub_x = x + font_size * 0.34
        return (
            f'  <text x="{base_x:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{font_size:.2f}" font-style="italic" text-anchor="middle">{escape(base)}</text>\n'
            f'  <text x="{sub_x:.2f}" y="{y + font_size*0.20:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{sub_sz:.2f}" font-style="normal" text-anchor="middle">{escape(sub)}</text>'
        )
    m_comp = re.fullmatch(r"([A-Za-z]+′*)\(([A-Za-z]+′*)\)", s)
    if m_comp:
        outer, inner = m_comp.group(1), m_comp.group(2)
        sub_sz = font_size * 0.88
        return (
            f'  <text x="{x - font_size*0.72:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{font_size:.2f}" font-style="italic" text-anchor="middle">{escape(outer)}</text>\n'
            f'  <text x="{x + font_size*0.36:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
            f'font-size="{sub_sz:.2f}" font-style="italic" text-anchor="middle">({escape(inner)})</text>'
        )
    return (
        f'  <text x="{x:.2f}" y="{y:.2f}" fill="{fill}" font-family="{font}" '
        f'font-size="{font_size:.2f}" font-style="italic" text-anchor="middle">{escape(s)}</text>'
    )


def select_branch_value(items: list[Any], selector: dict[str, Any], key_fn: Callable[[Any], float] = float) -> Any:
    if not items:
        raise ValueError(f"Empty candidate set for selector {selector}")
    ordered = sorted(items, key=key_fn)
    if "index" in selector:
        return ordered[int(selector["index"])]
    br = selector.get("branch", "left")
    if br in ("left", "first", "bottom", "min"):
        return ordered[0]
    if br in ("right", "second", "last", "top", "max"):
        return ordered[-1]
    raise ValueError(f"Unknown branch selector: {br!r}")


def get_curve_intervals(c: dict[str, Any], axes_spec: dict[str, Any] | None) -> list[tuple[float, float]]:
    if "branches" in c:
        return [(float(eval_expr(b[0])), float(eval_expr(b[1]))) for b in c["branches"]]
    if "domain" in c:
        return [(float(eval_expr(c["domain"][0])), float(eval_expr(c["domain"][1])))]
    if axes_spec:
        return [(float(eval_expr(axes_spec["x"][0])) + 0.2, float(eval_expr(axes_spec["x"][1])) - 0.2)]
    return [(-3.0, 3.0)]


def build_diagram(spec: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    paper_width_cm = float(spec.get("paper_width_cm", 6.0))
    font_pt = float(spec.get("font_pt", 11.5))
    min_pt_sep_mm = float(spec.get("min_point_separation_mm", 2.0))
    curves_spec = spec.get("curves", [])
    axes_spec = spec.get("axes")
    circles_spec = spec.get("circles", [])

    curves: dict[str, dict[str, Any]] = {}
    for c in curves_spec:
        cid = c["id"]
        curves[cid] = {
            **c,
            "poly2": fit_poly_deg2(c["expr"]),
            "intervals": get_curve_intervals(c, axes_spec),
        }

    pts_math: dict[str, Pt] = {}
    pts_meta: dict[str, dict[str, Any]] = {}
    circles_math: dict[str, tuple[Pt, float, dict[str, Any]]] = {}
    curve_owned_points: dict[str, list[str]] = {cid: [] for cid in curves}
    if axes_spec:
        pts_math["O"] = (0.0, 0.0)

    pending_pts = list(spec.get("named_points", []))
    pending_circles = list(circles_spec)
    invariants_log: list[dict[str, Any]] = []

    def resolve_line_ref(ref: Any) -> tuple[Pt, Pt]:
        if ref == "x_axis":
            return (0.0, 0.0), (1.0, 0.0)
        if ref == "y_axis":
            return (0.0, 0.0), (0.0, 1.0)
        if isinstance(ref, list) and len(ref) == 2:
            return pts_math[ref[0]], pts_math[ref[1]]
        raise ValueError(f"Unknown line reference: {ref!r}")

    max_iters = len(pending_pts) + len(pending_circles) + 4
    for _ in range(max_iters):
        if not pending_pts and not pending_circles:
            break
        progressed = False

        # Resolve circles whose reference points are ready
        next_circles = []
        for c_item in pending_circles:
            cid = c_item["id"]
            try:
                if "diameter" in c_item:
                    p1, p2 = pts_math[c_item["diameter"][0]], pts_math[c_item["diameter"][1]]
                    center_xy = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
                    rad_val = dist(p1, p2) * 0.5
                else:
                    c_ref = c_item["center"]
                    center_xy = (
                        (float(eval_expr(c_ref[0])), float(eval_expr(c_ref[1])))
                        if isinstance(c_ref, list)
                        else pts_math[c_ref]
                    )
                    if "radius" in c_item:
                        rad_val = float(eval_expr(c_item["radius"]))
                    elif "through" in c_item:
                        rad_val = dist(center_xy, pts_math[c_item["through"]])
                    else:
                        raise ValueError(f"Circle {cid} needs radius, through, or diameter")
            except KeyError:
                next_circles.append(c_item)
                continue
            circles_math[cid] = (center_xy, rad_val, c_item)
            progressed = True
        pending_circles = next_circles

        # Resolve named points whose dependencies are ready
        still_pending = []
        for item in pending_pts:
            pid = item["id"]
            try:
                if "xy" in item:
                    xy = (float(eval_expr(item["xy"][0])), float(eval_expr(item["xy"][1])))
                elif "from_circle_center" in item:
                    xy = circles_math[item["from_circle_center"]][0]
                elif "from_midpoint" in item:
                    a, b = pts_math[item["from_midpoint"][0]], pts_math[item["from_midpoint"][1]]
                    xy = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
                elif "from_ratio" in item:
                    r = item["from_ratio"]
                    a, b = pts_math[r["from"]], pts_math[r["to"]]
                    t = float(eval_expr(r["t"]))
                    xy = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                elif "from_translate" in item:
                    tr = item["from_translate"]
                    src = pts_math[tr["point"]]
                    by = tr["by"]
                    if isinstance(by, list) and len(by) == 2 and isinstance(by[0], str) and by[0] in pts_math:
                        vec = v_sub(pts_math[by[1]], pts_math[by[0]])
                    elif isinstance(by, list) and len(by) == 2 and isinstance(by[0], str) and by[0].isalpha():
                        # Wait until vector endpoints exist
                        vec = v_sub(pts_math[by[1]], pts_math[by[0]])
                    else:
                        vec = (float(eval_expr(by[0])), float(eval_expr(by[1])))
                    xy = v_add(src, vec)
                elif "from_polar" in item:
                    pol = item["from_polar"]
                    orig = pts_math[pol["origin"]]
                    rad_len = float(eval_expr(pol["r"]))
                    deg = float(eval_expr(pol["deg"]))
                    xy = (
                        orig[0] + rad_len * math.cos(math.radians(deg)),
                        orig[1] + rad_len * math.sin(math.radians(deg)),
                    )
                elif "from_intersect" in item:
                    ins = item["from_intersect"]
                    a1, a2 = resolve_line_ref(ins["line1"])
                    b1, b2 = resolve_line_ref(ins["line2"])
                    xy = intersect_lines(a1, a2, b1, b2)
                elif "from_perp_bisector_intersect" in item:
                    pb = item["from_perp_bisector_intersect"]
                    p1, p2 = pts_math[pb["points"][0]], pts_math[pb["points"][1]]
                    mid = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
                    d = v_sub(p2, p1)
                    perp_pt = (mid[0] - d[1], mid[1] + d[0])
                    l1, l2 = resolve_line_ref(pb["line"])
                    xy = intersect_lines(mid, perp_pt, l1, l2)
                    invariants_log.append({
                        "type": "perp_bisector_equidistant",
                        "point": pid,
                        "residual": abs(dist(xy, p1) - dist(xy, p2)),
                    })
                elif "from_angle_bisector_intersect" in item:
                    ab = item["from_angle_bisector_intersect"]
                    v = pts_math[ab["vertex"]]
                    u1 = unit(v, pts_math[ab["ray1"]])
                    u2 = unit(v, pts_math[ab["ray2"]])
                    bis = v_add(v, v_add(u1, u2))
                    l1, l2 = resolve_line_ref(ab["line"])
                    xy = intersect_lines(v, bis, l1, l2)
                    u_bis = unit(v, xy)
                    invariants_log.append({
                        "type": "angle_bisector_cos_diff",
                        "point": pid,
                        "residual": abs(v_dot(u1, u_bis) - v_dot(u2, u_bis)),
                    })
                elif "from_foot" in item:
                    ft = item["from_foot"]
                    src_p = pts_math[ft["point"]]
                    l1, l2 = resolve_line_ref(ft["line"])
                    xy = foot_on_line(src_p, l1, l2)
                    u_line = unit(l1, l2)
                    u_perp = unit(xy, src_p) if dist(xy, src_p) > 1e-9 else (0.0, 0.0)
                    invariants_log.append({
                        "type": "foot_perpendicularity_cos",
                        "point": pid,
                        "residual": abs(v_dot(u_line, u_perp)),
                    })
                elif "from_reflect" in item:
                    rf = item["from_reflect"]
                    src_id = rf["point"]
                    src_p = pts_math[src_id]
                    l1, l2 = resolve_line_ref(rf["line"])
                    xy = reflect_across_line(src_p, l1, l2)
                    mid = ((src_p[0] + xy[0]) * 0.5, (src_p[1] + xy[1]) * 0.5)
                    u_axis = unit(l1, l2)
                    u_chord = unit(src_p, xy) if dist(src_p, xy) > 1e-9 else (0.0, 0.0)
                    invariants_log.append({
                        "type": "reflection_symmetry",
                        "source": src_id,
                        "image": pid,
                        "dist_l1_error": abs(dist(src_p, l1) - dist(xy, l1)),
                        "dist_l2_error": abs(dist(src_p, l2) - dist(xy, l2)),
                        "perp_cos_error": abs(v_dot(u_axis, u_chord)),
                        "midpoint_on_axis_error": abs(v_cross(v_sub(mid, l1), u_axis)),
                    })
                elif "from_rotate" in item:
                    rot = item["from_rotate"]
                    src_id = rot["point"]
                    src_p = pts_math[src_id]
                    c_p = pts_math[rot["center"]]
                    deg = float(eval_expr(rot["deg"]))
                    xy = rotate_around(src_p, c_p, deg)
                    r0, r1 = dist(src_p, c_p), dist(xy, c_p)
                    ang_err = 0.0
                    if r0 > 1e-9:
                        u0 = unit(c_p, src_p)
                        u1 = unit(c_p, xy)
                        actual_deg = math.degrees(math.atan2(v_cross(u0, u1), v_dot(u0, u1)))
                        diff = (actual_deg - deg + 180.0) % 360.0 - 180.0
                        ang_err = abs(diff)
                    invariants_log.append({
                        "type": "rotation_isometry",
                        "source": src_id,
                        "image": pid,
                        "radius_error": abs(r0 - r1),
                        "angle_deg_error": ang_err,
                    })
                elif "from_angle_ray" in item:
                    ar = item["from_angle_ray"]
                    v_p = pts_math[ar["vertex"]]
                    u_from = unit(v_p, pts_math[ar["from_ray"]])
                    u_to = unit(v_p, pts_math[ar["toward_ray"]])
                    cr = v_cross(u_from, u_to)
                    if abs(cr) <= 1e-9:
                        raise ValueError(f"from_angle_ray at {ar['vertex']}: reference rays are collinear")
                    full_deg = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(u_from, u_to)))))
                    deg = float(eval_expr(ar["deg"]))
                    if ar.get("require_interior", True) and not (0.0 < deg < full_deg):
                        raise ValueError(
                            f"from_angle_ray deg={deg} is not strictly inside reference angle {full_deg:.2f}°"
                        )
                    sign = 1.0 if cr > 0.0 else -1.0
                    r_len = float(eval_expr(ar.get("r", 4.0)))
                    base_pt = v_add(v_p, v_mul(u_from, r_len))
                    xy = rotate_around(base_pt, v_p, sign * deg)
                    u_out = unit(v_p, xy)
                    actual_sub_deg = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(u_from, u_out)))))
                    invariants_log.append({
                        "type": "angle_ray_deg_error",
                        "point": pid,
                        "residual": abs(actual_sub_deg - abs(deg)),
                    })
                elif "on_circle" in item:
                    oc = item["on_circle"]
                    c_xy, c_r, _ = circles_math[oc["circle"]]
                    deg = float(eval_expr(oc["deg"]))
                    xy = (
                        c_xy[0] + c_r * math.cos(math.radians(deg)),
                        c_xy[1] + c_r * math.sin(math.radians(deg)),
                    )
                    invariants_log.append({
                        "type": "circle_incidence",
                        "point": pid,
                        "residual": abs(dist(xy, c_xy) - c_r),
                    })
                elif "from_circle_tangent" in item:
                    ct = item["from_circle_tangent"]
                    c_xy, c_r, _ = circles_math[ct["circle"]]
                    if "at" in ct:
                        # Direction helper point along tangent line at circle point `at`
                        t_pt = pts_math[ct["at"]]
                        if abs(dist(t_pt, c_xy) - c_r) > 1e-4:
                            raise ValueError(f"Point {ct['at']} is not on circle {ct['circle']}")
                        u_rad = unit(c_xy, t_pt)
                        r_step = float(eval_expr(ct.get("step", c_r)))
                        u_tan = (-u_rad[1], u_rad[0])
                        xy = v_add(t_pt, v_mul(u_tan, r_step))
                        invariants_log.append({
                            "type": "tangent_perpendicularity_cos",
                            "point": pid,
                            "residual": abs(v_dot(u_rad, unit(t_pt, xy))),
                        })
                    else:
                        # Touchpoint from external point `point` to `circle`
                        ext_p = pts_math[ct["point"]]
                        d_pc = dist(ext_p, c_xy)
                        if d_pc < c_r - 1e-7:
                            raise ValueError(f"External point {ct['point']} lies inside circle {ct['circle']}")
                        alpha_deg = math.degrees(math.acos(max(-1.0, min(1.0, c_r / d_pc))))
                        u_cp = unit(c_xy, ext_p)
                        base_on_c = v_add(c_xy, v_mul(u_cp, c_r))
                        cand1 = rotate_around(base_on_c, c_xy, alpha_deg)
                        cand2 = rotate_around(base_on_c, c_xy, -alpha_deg)
                        cands = [cand1, cand2]
                        if ct.get("branch") == "top":
                            xy = max(cands, key=lambda q: q[1])
                        elif ct.get("branch") == "bottom":
                            xy = min(cands, key=lambda q: q[1])
                        else:
                            xy = select_branch_value(cands, ct, key_fn=lambda q: q[0])
                        invariants_log.append({
                            "type": "tangent_perpendicularity_cos",
                            "point": pid,
                            "residual": abs(v_dot(unit(c_xy, xy), unit(xy, ext_p))),
                        })
                elif "from_line_circle_intersect" in item:
                    lci = item["from_line_circle_intersect"]
                    l1, l2 = resolve_line_ref(lci["line"])
                    c_xy, c_r, _ = circles_math[lci["circle"]]
                    cands = intersect_line_circle(l1, l2, c_xy, c_r)
                    if "exclude" in lci:
                        ex_p = pts_math[lci["exclude"]]
                        filtered = [q for q in cands if dist(q, ex_p) > 1e-5]
                        if not filtered:
                            raise ValueError(f"Line is tangent at excluded point {lci['exclude']}")
                        xy = filtered[0]
                    elif lci.get("branch") == "top":
                        xy = max(cands, key=lambda q: q[1])
                    elif lci.get("branch") == "bottom":
                        xy = min(cands, key=lambda q: q[1])
                    else:
                        xy = select_branch_value(cands, lci, key_fn=lambda q: q[0])
                    invariants_log.append({
                        "type": "circle_incidence",
                        "point": pid,
                        "residual": abs(dist(xy, c_xy) - c_r),
                    })
                elif "from_vertex" in item:
                    cid = item["from_vertex"]
                    poly2 = curves[cid]["poly2"]
                    if poly2 is None or abs(poly2[0]) <= 1e-12:
                        raise ValueError(f"Curve {cid} is not a quadratic parabola")
                    a, b, c_coef = poly2
                    vx = -b / (2.0 * a)
                    vy = (a * vx + b) * vx + c_coef
                    xy = (vx, vy)
                    curve_owned_points[cid].append(pid)
                elif "on_curve" in item:
                    oc = item["on_curve"]
                    cid = oc["curve"]
                    if "x" in oc:
                        xv = float(eval_expr(oc["x"]))
                        yv = eval_expr(curves[cid]["expr"], xv)
                    elif "y" in oc:
                        yv = float(eval_expr(oc["y"]))
                        roots = find_numeric_roots(
                            lambda tx, _e=curves[cid]["expr"], _y=yv: eval_expr(_e, tx) - _y,
                            curves[cid]["intervals"],
                        )
                        xv = select_branch_value(roots, oc)
                    else:
                        raise ValueError(f"on_curve for {pid} requires 'x' or 'y'")
                    xy = (xv, yv)
                    curve_owned_points[cid].append(pid)
                elif "from_curve_y_intercept" in item:
                    cid = item["from_curve_y_intercept"]
                    xy = (0.0, eval_expr(curves[cid]["expr"], 0.0))
                    curve_owned_points[cid].append(pid)
                elif "from_parabola_mirror" in item:
                    pm = item["from_parabola_mirror"]
                    cid = pm["curve"]
                    src_p = pts_math[pm["point"]]
                    poly2 = curves[cid]["poly2"]
                    if poly2 is None or abs(poly2[0]) <= 1e-12:
                        raise ValueError(f"Curve {cid} is not a quadratic parabola")
                    a, b, _ = poly2
                    axis_x = -b / (2.0 * a)
                    xv = 2.0 * axis_x - src_p[0]
                    yv = eval_expr(curves[cid]["expr"], xv)
                    xy = (xv, yv)
                    curve_owned_points[cid].append(pid)
                elif "from_curve_x_intercept" in item:
                    ci = item["from_curve_x_intercept"]
                    cid = ci["curve"] if isinstance(ci, dict) else ci
                    poly2 = curves[cid]["poly2"]
                    if poly2 is not None:
                        a, b, c_coef = poly2
                        if abs(a) <= 1e-12:
                            if abs(b) <= 1e-12:
                                raise ValueError(f"Constant curve {cid} has no x-intercept")
                            roots = [-c_coef / b]
                        else:
                            disc = b * b - 4.0 * a * c_coef
                            if disc < -1e-9:
                                raise ValueError(f"Curve {cid} has no real x-intercepts")
                            s = math.sqrt(max(0.0, disc))
                            roots = sorted([(-b - s) / (2.0 * a), (-b + s) / (2.0 * a)])
                    else:
                        roots = find_numeric_roots(
                            lambda tx, _e=curves[cid]["expr"]: eval_expr(_e, tx),
                            curves[cid]["intervals"],
                        )
                    sel = ci if isinstance(ci, dict) else {"branch": "left"}
                    xv = select_branch_value(roots, sel)
                    xy = (xv, 0.0)
                    curve_owned_points[cid].append(pid)
                elif "from_curve_intersect" in item:
                    fci = item["from_curve_intersect"]
                    c1, c2 = fci["curve1"], fci["curve2"]
                    p1, p2 = curves[c1]["poly2"], curves[c2]["poly2"]
                    if p1 is not None and p2 is not None:
                        da, db, dc = p1[0] - p2[0], p1[1] - p2[1], p1[2] - p2[2]
                        if abs(da) <= 1e-12:
                            if abs(db) <= 1e-12:
                                raise ValueError(f"Curves {c1} and {c2} are parallel/identical")
                            roots = [-dc / db]
                        else:
                            disc = db * db - 4.0 * da * dc
                            if disc < -1e-9:
                                raise ValueError(f"Curves {c1} and {c2} do not intersect")
                            s = math.sqrt(max(0.0, disc))
                            roots = sorted([(-db - s) / (2.0 * da), (-db + s) / (2.0 * da)])
                    else:
                        # Intersect over union of intervals
                        all_ints = curves[c1]["intervals"] + curves[c2]["intervals"]
                        lo_x = min(iv[0] for iv in all_ints)
                        hi_x = max(iv[1] for iv in all_ints)
                        roots = find_numeric_roots(
                            lambda tx, _e1=curves[c1]["expr"], _e2=curves[c2]["expr"]: eval_expr(_e1, tx) - eval_expr(_e2, tx),
                            [(lo_x, hi_x)],
                            steps=720,
                        )
                    if "exclude_x" in fci:
                        ex_x = float(eval_expr(fci["exclude_x"]))
                        roots = [r for r in roots if abs(r - ex_x) > 1e-5]
                    xv = select_branch_value(roots, fci)
                    yv1 = eval_expr(curves[c1]["expr"], xv)
                    yv2 = eval_expr(curves[c2]["expr"], xv)
                    invariants_log.append({
                        "type": "curve_intersection_y_diff",
                        "point": pid,
                        "residual": abs(yv1 - yv2),
                    })
                    xy = (xv, 0.5 * (yv1 + yv2))
                    curve_owned_points[c1].append(pid)
                    curve_owned_points[c2].append(pid)
                else:
                    raise ValueError(f"Point {pid} missing coordinate or constructor")
            except KeyError:
                still_pending.append(item)
                continue

            pts_math[pid] = xy
            pts_meta[pid] = item
            for extra_c in item.get("also_on_curves", []):
                curve_owned_points[extra_c].append(pid)
            progressed = True

        if (still_pending or pending_circles) and not progressed:
            unresolved_p = [x["id"] for x in still_pending]
            unresolved_c = [x["id"] for x in pending_circles]
            raise ValueError(f"Unresolved dependencies: points={unresolved_p}, circles={unresolved_c}")
        pending_pts = still_pending

    # Viewport & Equal-Scale Mapping
    sample_xs = [pts_math[pid][0] for pid, m in pts_meta.items() if not m.get("hidden", False)]
    sample_ys = [pts_math[pid][1] for pid, m in pts_meta.items() if not m.get("hidden", False)]
    if axes_spec:
        sample_xs.extend([float(eval_expr(axes_spec["x"][0])), float(eval_expr(axes_spec["x"][1]))])
        sample_ys.extend([float(eval_expr(axes_spec["y"][0])), float(eval_expr(axes_spec["y"][1]))])
    grid_spec = spec.get("grid")
    if grid_spec:
        sample_xs.extend([float(eval_expr(grid_spec["x"][0])), float(eval_expr(grid_spec["x"][1]))])
        sample_ys.extend([float(eval_expr(grid_spec["y"][0])), float(eval_expr(grid_spec["y"][1]))])
    for c_xy, c_r, c_item in circles_math.values():
        if not c_item.get("hidden", False):
            sample_xs.extend([c_xy[0] - c_r, c_xy[0] + c_r])
            sample_ys.extend([c_xy[1] - c_r, c_xy[1] + c_r])

    min_x, max_x = min(sample_xs), max(sample_xs)
    min_y, max_y = min(sample_ys), max(sample_ys)
    span_x = max(1e-6, max_x - min_x)
    span_y = max(1e-6, max_y - min_y)

    equal_scale = bool(spec.get("equal_scale", True))
    has_isometry = (
        bool(circles_math)
        or bool(spec.get("right_angles"))
        or bool(spec.get("given_angles"))
        or any(
            any(
                k in m
                for k in (
                    "from_reflect",
                    "from_rotate",
                    "from_angle_ray",
                    "from_circle_tangent",
                    "from_foot",
                    "from_angle_bisector_intersect",
                    "from_perp_bisector_intersect",
                )
            )
            for m in pts_meta.values()
        )
    )
    if not equal_scale and has_isometry:
        raise ValueError("Isometric geometry / circles / right angles require equal_scale=true!")

    sx = 500.0 / span_x
    sy = sx if equal_scale else (360.0 / span_y)
    if span_y * sy > 440.0:
        scale_fix = 440.0 / (span_y * sy)
        sx *= scale_fix
        sy *= scale_fix

    pad_left, pad_right, pad_top, pad_bottom = 66.0, 66.0, 56.0, 56.0
    vb_w = pad_left + span_x * sx + pad_right
    vb_h = pad_top + span_y * sy + pad_bottom

    def to_px(p: Pt) -> Pt:
        return (
            round(pad_left + (p[0] - min_x) * sx, 4),
            round(pad_top + (max_y - p[1]) * sy, 4),
        )

    px_per_mm = vb_w / (paper_width_cm * 10.0)
    unit_per_pt = vb_w * 2.54 / (paper_width_cm * 72.0)
    font_px = font_pt * unit_per_pt
    solid_w = max(1.6, 0.72 * unit_per_pt)
    curve_w = max(1.9, 0.85 * unit_per_pt)
    axis_w = max(1.4, 0.58 * unit_per_pt)
    dash_w = max(1.35, 0.54 * unit_per_pt)
    ra_size = max(13.5, 6.2 * unit_per_pt)
    dot_r = max(2.9, 1.38 * unit_per_pt)

    pts_px: dict[str, Pt] = {k: to_px(v) for k, v in pts_math.items()}
    svg_body: list[str] = []
    obstacle_segs: list[tuple[Pt, Pt]] = []

    def add_seg(p1: Pt, p2: Pt, stroke: str, width: float, dashed: bool = False) -> None:
        if dashed:
            d_path = build_explicit_dashed_path(p1, p2, dash_len=dash_w * 5.2, gap_len=dash_w * 3.6)
            svg_body.append(
                f'  <path d="{d_path}" fill="none" stroke="{stroke}" '
                f'stroke-width="{width:.2f}" stroke-linecap="butt"/>'
            )
        else:
            svg_body.append(
                f'  <line x1="{p1[0]:.3f}" y1="{p1[1]:.3f}" x2="{p2[0]:.3f}" y2="{p2[1]:.3f}" '
                f'stroke="{stroke}" stroke-width="{width:.2f}" stroke-linecap="round"/>'
            )
        obstacle_segs.append((p1, p2))

    # Polygons
    for poly in spec.get("polygons", []):
        coords = [pts_px[pid] for pid in poly["points"]]
        fill = poly.get("fill", "#f3f4f6")
        pts_str = " ".join(f"{x:.3f},{y:.3f}" for x, y in coords)
        svg_body.append(f'  <polygon points="{pts_str}" fill="{fill}" stroke="none"/>')

    # Optional Square Grid (for lattice / grid geometry problems)
    if grid_spec:
        gx0, gx1 = int(round(float(eval_expr(grid_spec["x"][0])))), int(round(float(eval_expr(grid_spec["x"][1]))))
        gy0, gy1 = int(round(float(eval_expr(grid_spec["y"][0])))), int(round(float(eval_expr(grid_spec["y"][1]))))
        g_col = grid_spec.get("stroke", "#888888")
        g_w = max(0.95, 0.40 * unit_per_pt)
        for gx in range(gx0, gx1 + 1):
            add_seg(to_px((float(gx), float(gy0))), to_px((float(gx), float(gy1))), g_col, g_w)
        for gy in range(gy0, gy1 + 1):
            add_seg(to_px((float(gx0), float(gy))), to_px((float(gx1), float(gy))), g_col, g_w)

    # Coordinate Axes & Optional Ticks
    axis_labels_to_place: list[tuple[str, Pt, Pt]] = []
    tick_labels_to_place: list[tuple[str, Pt, float]] = []
    if axes_spec:
        x_lo, x_hi = float(eval_expr(axes_spec["x"][0])), float(eval_expr(axes_spec["x"][1]))
        y_lo, y_hi = float(eval_expr(axes_spec["y"][0])), float(eval_expr(axes_spec["y"][1]))
        ax_l, ax_r = to_px((x_lo, 0.0)), to_px((x_hi, 0.0))
        ay_b, ay_t = to_px((0.0, y_lo)), to_px((0.0, y_hi))
        add_seg(ax_l, ax_r, "#111111", axis_w)
        add_seg(ay_b, ay_t, "#111111", axis_w)
        ah = max(8.5, 4.2 * unit_per_pt)
        aw = ah * 0.44
        svg_body.append(
            f'  <path d="M {ax_r[0]-ah:.2f} {ax_r[1]-aw:.2f} L {ax_r[0]:.2f} {ax_r[1]:.2f} '
            f'L {ax_r[0]-ah:.2f} {ax_r[1]+aw:.2f}" fill="none" stroke="#111111" '
            f'stroke-width="{axis_w:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        svg_body.append(
            f'  <path d="M {ay_t[0]-aw:.2f} {ay_t[1]+ah:.2f} L {ay_t[0]:.2f} {ay_t[1]:.2f} '
            f'L {ay_t[0]+aw:.2f} {ay_t[1]+ah:.2f}" fill="none" stroke="#111111" '
            f'stroke-width="{axis_w:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        obstacle_segs.extend([
            ((ax_r[0] - ah, ax_r[1] - aw), ax_r),
            ((ax_r[0] - ah, ax_r[1] + aw), ax_r),
            ((ay_t[0] - aw, ay_t[1] + ah), ay_t),
            ((ay_t[0] + aw, ay_t[1] + ah), ay_t),
        ])
        axis_labels_to_place.append(("x", ax_r, (font_px * 0.45, font_px * 0.65)))
        axis_labels_to_place.append(("y", ay_t, (-font_px * 0.58, font_px * 0.35)))

        if axes_spec.get("symmetry_axis_x") is not None:
            sym_x = float(eval_expr(axes_spec["symmetry_axis_x"]))
            s_bot = to_px((sym_x, y_lo + 0.12 * (y_hi - y_lo)))
            s_top = to_px((sym_x, y_hi - 0.05 * (y_hi - y_lo)))
            add_seg(s_bot, s_top, "#666666", dash_w, dashed=True)

        ticks_cfg = axes_spec.get("ticks")
        if isinstance(ticks_cfg, dict):
            t_half = max(3.8, 1.8 * unit_per_pt)
            for xv in ticks_cfg.get("x", []):
                xvf = float(eval_expr(xv))
                tp = to_px((xvf, 0.0))
                add_seg((tp[0], tp[1] - t_half), (tp[0], tp[1] + t_half), "#111111", axis_w)
                lbl = str(int(round(xvf))) if abs(xvf - round(xvf)) < 1e-9 else f"{xvf:g}"
                tick_labels_to_place.append((lbl, (tp[0], tp[1] + font_px * 0.78), font_px * 0.85))
            for yv in ticks_cfg.get("y", []):
                yvf = float(eval_expr(yv))
                tp = to_px((0.0, yvf))
                add_seg((tp[0] - t_half, tp[1]), (tp[0] + t_half, tp[1]), "#111111", axis_w)
                lbl = str(int(round(yvf))) if abs(yvf - round(yvf)) < 1e-9 else f"{yvf:g}"
                tick_labels_to_place.append((lbl, (tp[0] - font_px * 0.72, tp[1]), font_px * 0.85))

    # Circles
    for cid, (c_xy, c_r, c_item) in circles_math.items():
        if c_item.get("hidden", False):
            continue
        cp_px = to_px(c_xy)
        r_px = round(c_r * sx, 4)
        is_dashed = bool(c_item.get("dashed", False))
        col = "#666666" if is_dashed else "#111111"
        w = dash_w if is_dashed else solid_w
        if is_dashed:
            n_arc = 72
            for k in range(0, n_arc, 2):
                a0 = 2.0 * math.pi * k / n_arc
                a1 = 2.0 * math.pi * (k + 1.15) / n_arc
                s0 = (cp_px[0] + r_px * math.cos(a0), cp_px[1] + r_px * math.sin(a0))
                s1 = (cp_px[0] + r_px * math.cos(a1), cp_px[1] + r_px * math.sin(a1))
                svg_body.append(
                    f'  <path d="M {s0[0]:.3f} {s0[1]:.3f} A {r_px:.3f} {r_px:.3f} 0 0 1 {s1[0]:.3f} {s1[1]:.3f}" '
                    f'fill="none" stroke="{col}" stroke-width="{w:.2f}"/>'
                )
        else:
            svg_body.append(
                f'  <circle data-circle="{escape(cid)}" cx="{cp_px[0]:.4f}" cy="{cp_px[1]:.4f}" '
                f'r="{r_px:.4f}" fill="none" stroke="{col}" stroke-width="{w:.2f}"/>'
            )
        # Approximate circle perimeter in obstacle_segs so labels never sit on circle arcs
        n_obs = 48
        ring = [
            (cp_px[0] + r_px * math.cos(2.0 * math.pi * i / n_obs), cp_px[1] + r_px * math.sin(2.0 * math.pi * i / n_obs))
            for i in range(n_obs + 1)
        ]
        obstacle_segs.extend(zip(ring, ring[1:]))

    # Curves (single or multi-branch, sharing exact keypoint pixel nodes!)
    curve_incidence_errors_px: dict[str, float] = {}
    curve_label_requests: list[tuple[str, Pt]] = []
    for cid, c in curves.items():
        all_branch_pts: list[Pt] = []
        y_clip = c.get("y_clip")
        for xa, xb in c["intervals"]:
            if xb < xa:
                xa, xb = xb, xa
            n_steps = int(c.get("samples", 160))
            xs = [xa + (xb - xa) * i / n_steps for i in range(n_steps + 1)]
            for pid in curve_owned_points[cid]:
                px_math = pts_math[pid][0]
                if xa - 1e-9 <= px_math <= xb + 1e-9:
                    xs.append(px_math)
            xs = sorted(set(round(v, 10) for v in xs))

            sub_runs: list[list[Pt]] = [[]]
            for xv in xs:
                matched_pid = next(
                    (pid for pid in curve_owned_points[cid] if abs(pts_math[pid][0] - xv) <= 1e-9),
                    None,
                )
                if matched_pid is not None:
                    pt_px = pts_px[matched_pid]
                    sub_runs[-1].append(pt_px)
                    all_branch_pts.append(pt_px)
                else:
                    try:
                        yv = eval_expr(c["expr"], xv)
                    except Exception:
                        if sub_runs[-1]:
                            sub_runs.append([])
                        continue
                    if not math.isfinite(yv) or (y_clip and not (float(y_clip[0]) <= yv <= float(y_clip[1]))):
                        if sub_runs[-1]:
                            sub_runs.append([])
                        continue
                    pt_px = to_px((xv, yv))
                    sub_runs[-1].append(pt_px)
                    all_branch_pts.append(pt_px)

            for poly_pts in sub_runs:
                if len(poly_pts) < 2:
                    continue
                if c.get("dashed", False):
                    for p1, p2 in zip(poly_pts, poly_pts[1:]):
                        obstacle_segs.append((p1, p2))
                    d_str = "M " + " L ".join(f"{x:.4f} {y:.4f}" for x, y in poly_pts)
                    svg_body.append(
                        f'  <path data-curve="{escape(cid)}" d="{d_str}" fill="none" '
                        f'stroke="#555555" stroke-width="{dash_w:.2f}" stroke-dasharray="7 5"/>'
                    )
                else:
                    d_str = "M " + " L ".join(f"{x:.4f} {y:.4f}" for x, y in poly_pts)
                    svg_body.append(
                        f'  <path data-curve="{escape(cid)}" d="{d_str}" fill="none" '
                        f'stroke="#111111" stroke-width="{curve_w:.2f}" '
                        f'stroke-linecap="round" stroke-linejoin="round"/>'
                    )
                    for p1, p2 in zip(poly_pts, poly_pts[1:]):
                        obstacle_segs.append((p1, p2))

        for pid in set(curve_owned_points[cid]):
            target_px = pts_px[pid]
            curve_incidence_errors_px[f"{cid}:{pid}"] = (
                min(dist(target_px, q) for q in all_branch_pts) if all_branch_pts else float("inf")
            )

        if c.get("label") and all_branch_pts:
            idx = max(0, min(len(all_branch_pts) - 1, int(len(all_branch_pts) * float(c.get("label_pos", 0.88)))))
            curve_label_requests.append((c["label"], all_branch_pts[idx]))

    # Straight Lines (Dashed first, Solid second)
    lines_spec = sorted(spec.get("lines", []), key=lambda item: not item.get("dashed", False))
    for ln in lines_spec:
        p1, p2 = pts_px[ln["from"]], pts_px[ln["to"]]
        if ln.get("dashed", False):
            role = ln.get("role", "original")
            col = "#777777" if role == "original" else "#222222"
            add_seg(p1, p2, col, dash_w, dashed=True)
        else:
            add_seg(p1, p2, "#111111", solid_w, dashed=False)

    # Right-Angle Markers
    for ra in spec.get("right_angles", []):
        v = pts_px[ra["vertex"]]
        u1 = unit(v, pts_px[ra["ray1"]])
        u2 = unit(v, pts_px[ra["ray2"]])
        dot_err = abs(v_dot(u1, u2))
        if dot_err > 1e-3:
            raise ValueError(f"Right-angle at {ra['vertex']} not perpendicular: cos={dot_err}")
        invariants_log.append({"type": "right_angle_cos", "vertex": ra["vertex"], "residual": dot_err})
        sz = float(ra.get("size_scale", 1.0)) * ra_size
        q1 = v_add(v, v_mul(u1, sz))
        qc = v_add(q1, v_mul(u2, sz))
        q2 = v_add(v, v_mul(u2, sz))
        svg_body.append(
            f'  <path d="M {q1[0]:.2f} {q1[1]:.2f} L {qc[0]:.2f} {qc[1]:.2f} '
            f'L {q2[0]:.2f} {q2[1]:.2f}" fill="none" stroke="#111111" '
            f'stroke-width="{dash_w:.2f}" stroke-linejoin="miter"/>'
        )
        obstacle_segs.extend([(q1, qc), (qc, q2)])

    # Given Angles
    angle_texts: list[tuple[str, Pt]] = []
    for ang in spec.get("given_angles", []):
        vm = pts_math[ang["vertex"]]
        um1 = unit(vm, pts_math[ang["ray1"]])
        um2 = unit(vm, pts_math[ang["ray2"]])
        actual_deg_math = math.degrees(math.acos(max(-1.0, min(1.0, v_dot(um1, um2)))))
        if "expect_deg" in ang:
            invariants_log.append({
                "type": "given_angle_deg_error",
                "vertex": ang["vertex"],
                "residual": abs(actual_deg_math - float(ang["expect_deg"])),
            })
        v = pts_px[ang["vertex"]]
        u1 = unit(v, pts_px[ang["ray1"]])
        u2 = unit(v, pts_px[ang["ray2"]])
        r_arc = ra_size * float(ang.get("arc_scale", 1.65))
        if ang.get("show_arc", False):
            a1 = math.atan2(u1[1], u1[0])
            a2 = math.atan2(u2[1], u2[0])
            diff = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
            sweep = 1 if diff > 0 else 0
            s1 = (v[0] + r_arc * math.cos(a1), v[1] + r_arc * math.sin(a1))
            s2 = (v[0] + r_arc * math.cos(a2), v[1] + r_arc * math.sin(a2))
            svg_body.append(
                f'  <path d="M {s1[0]:.2f} {s1[1]:.2f} A {r_arc:.2f} {r_arc:.2f} '
                f'0 0 {sweep} {s2[0]:.2f} {s2[1]:.2f}" fill="none" stroke="#111111" '
                f'stroke-width="{dash_w:.2f}"/>'
            )
            obstacle_segs.append((s1, s2))
        bis = unit((0.0, 0.0), v_add(u1, u2))
        lbl_r = r_arc + font_px * float(ang.get("label_offset_factor", 0.90))
        if "text" in ang and ang["text"]:
            angle_texts.append((ang["text"], v_add(v, v_mul(bis, lbl_r))))

    # Point Dots
    for pid, meta in pts_meta.items():
        if meta.get("hidden", False):
            continue
        if meta.get("show_marker", bool(axes_spec)):
            p = pts_px[pid]
            col = "#666666" if meta.get("ghost", False) else "#111111"
            svg_body.append(
                f'  <circle cx="{p[0]:.3f}" cy="{p[1]:.3f}" r="{dot_r:.2f}" fill="{col}"/>'
            )

    # Check Paper Minimum Point Separation
    visible_point_px: dict[str, Pt] = {
        pid: pts_px[pid] for pid, meta in pts_meta.items() if not meta.get("hidden", False)
    }
    if axes_spec and axes_spec.get("show_origin", True):
        if not any(dist(op, pts_px["O"]) < 2.0 for op in visible_point_px.values()):
            visible_point_px["O"] = pts_px["O"]

    min_sep_mm_observed = float("inf")
    vis_items = list(visible_point_px.items())
    for i in range(len(vis_items)):
        for j in range(i + 1, len(vis_items)):
            k1, p1 = vis_items[i]
            k2, p2 = vis_items[j]
            d_mm = dist(p1, p2) / px_per_mm
            min_sep_mm_observed = min(min_sep_mm_observed, d_mm)
            if d_mm < min_pt_sep_mm:
                raise ValueError(
                    f"Paper readability gate failed: points {k1} and {k2} are only "
                    f"{d_mm:.2f} mm apart (< {min_pt_sep_mm:.2f} mm). Use a local zoom inset or adjust free parameter."
                )

    # Collision-Free & Ownership-Verified Label Placement
    placed_boxes: list[tuple[float, float, float, float]] = []
    label_collisions = 0

    def estimate_box(cx: float, cy: float, text: str, fsize: float) -> tuple[float, float, float, float]:
        clean = text.replace("_", "").replace("'", "′")
        w = max(fsize * 0.65, len(clean) * fsize * 0.62)
        h = fsize * 0.90
        return (cx - w * 0.5, cy - h * 0.5, cx + w * 0.5, cy + h * 0.5)

    def boxes_overlap(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float], pad: float = 3.0) -> bool:
        return not (
            b1[2] + pad < b2[0] or b2[2] + pad < b1[0] or b1[3] + pad < b2[1] or b2[3] + pad < b1[1]
        )

    for txt, anchor_p, (dx, dy) in axis_labels_to_place:
        cx, cy = anchor_p[0] + dx, anchor_p[1] + dy
        placed_boxes.append(estimate_box(cx, cy, txt, font_px))
        svg_body.append(format_math_label_svg(txt, cx, cy + font_px * 0.34, font_px))

    for txt, center_p, f_tk in tick_labels_to_place:
        placed_boxes.append(estimate_box(center_p[0], center_p[1], txt, f_tk))
        svg_body.append(format_math_label_svg(txt, center_p[0], center_p[1] + f_tk * 0.34, f_tk))

    for txt, center_p in angle_texts:
        f_ang = font_px * 0.86
        placed_boxes.append(estimate_box(center_p[0], center_p[1], txt, f_ang))
        svg_body.append(format_math_label_svg(txt, center_p[0], center_p[1] + f_ang * 0.34, f_ang))

    point_label_jobs: list[tuple[str, str, Pt, str, dict[str, Any]]] = []
    if "O" in visible_point_px and "O" not in pts_meta:
        point_label_jobs.append(("O", "O", pts_px["O"], "#111111", {}))

    for pid, meta in pts_meta.items():
        if meta.get("hidden", False) or meta.get("hide_label", False):
            continue
        disp = meta.get("label", pid)
        col = "#777777" if meta.get("ghost", False) else "#111111"
        point_label_jobs.append((pid, disp, pts_px[pid], col, meta))

    for c_lbl, c_anchor in curve_label_requests:
        point_label_jobs.append((f"__curve_{c_lbl}", c_lbl, c_anchor, "#111111", {}))

    cand_degs = [i * 15 for i in range(24)]
    for pid, disp, target, col, meta in point_label_jobs:
        if "label_offset_deg" in meta:
            ang = math.radians(float(meta["label_offset_deg"]))
            radius = font_px * float(meta.get("label_dist_scale", 1.0))
            cx = target[0] + radius * math.cos(ang)
            cy = target[1] - radius * math.sin(ang)  # mathematical CCW angle from +x
            bx = estimate_box(cx, cy, disp, font_px)
            placed_boxes.append(bx)
            svg_body.append(format_math_label_svg(disp, cx, cy + font_px * 0.34, font_px, fill=col))
            continue

        inc_dirs: list[Pt] = []
        for s1, s2 in obstacle_segs:
            if dist(target, s1) < 2.5 and dist(target, s2) > 4.0:
                inc_dirs.append(unit(s1, s2))
            elif dist(target, s2) < 2.5 and dist(target, s1) > 4.0:
                inc_dirs.append(unit(s2, s1))
        outward_pref = None
        if inc_dirs:
            sx_sum = -sum(u[0] for u in inc_dirs)
            sy_sum = -sum(u[1] for u in inc_dirs)
            if math.hypot(sx_sum, sy_sum) > 1e-3:
                outward_pref = math.atan2(sy_sum, sx_sum)

        best_choice = None
        base_mults = (1.08, 1.32, 1.58, 1.85) if len(disp) >= 3 else (0.94, 1.20, 1.48, 1.78)
        for r_mult in base_mults:
            radius = font_px * r_mult
            for deg in cand_degs:
                ang = math.radians(deg)
                cx = target[0] + radius * math.cos(ang)
                cy = target[1] + radius * math.sin(ang)
                bx = estimate_box(cx, cy, disp, font_px)
                if bx[0] < 6 or bx[1] < 6 or bx[2] > vb_w - 6 or bx[3] > vb_h - 6:
                    continue
                safe_bx = (bx[0] - 3.0, bx[1] - 3.0, bx[2] + 3.0, bx[3] + 3.0)
                if any(boxes_overlap(bx, ob, 3.0) for ob in placed_boxes):
                    continue
                if any(seg_intersects_box(s1, s2, safe_bx) for s1, s2 in obstacle_segs):
                    continue
                if any(
                    safe_bx[0] - 3 <= op[0] <= safe_bx[2] + 3 and safe_bx[1] - 3 <= op[1] <= safe_bx[3] + 3
                    for op in visible_point_px.values()
                ):
                    continue
                own_d = dist((cx, cy), target)
                if any(
                    dist((cx, cy), op) < own_d + 4.0
                    for ok, op in visible_point_px.items()
                    if ok != pid and dist(op, target) > 3.0
                ):
                    continue

                min_seg_clearance = min(
                    (seg_point_dist((cx, cy), s1, s2) for s1, s2 in obstacle_segs),
                    default=50.0,
                )
                align_bonus = 6.0 * math.cos(ang - outward_pref) if outward_pref is not None else 0.0
                score = min(min_seg_clearance, 13.0) + align_bonus - r_mult * 16.0
                if best_choice is None or score > best_choice[0]:
                    best_choice = (score, cx, cy, bx)

        if best_choice is None:
            label_collisions += 1
            cx, cy = target[0] + font_px * 0.95, target[1] - font_px * 0.95
            bx = estimate_box(cx, cy, disp, font_px)
        else:
            _, cx, cy, bx = best_choice

        placed_boxes.append(bx)
        svg_body.append(format_math_label_svg(disp, cx, cy + font_px * 0.34, font_px, fill=col))

    header = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{vb_w:.1f}" height="{vb_h:.1f}" '
        f'viewBox="0 0 {vb_w:.1f} {vb_h:.1f}" data-paper-width-cm="{paper_width_cm}">',
        f'  <rect x="0" y="0" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#ffffff"/>',
    ]
    svg_text = "\n".join(header + svg_body + ["</svg>"]) + "\n"

    max_curve_err = max(curve_incidence_errors_px.values(), default=0.0)
    max_inv_err = max(
        (max(v for v in rec.values() if isinstance(v, float)) for rec in invariants_log),
        default=0.0,
    )
    if max_curve_err > 1e-6:
        raise ValueError(f"Curve incidence gate failed: {curve_incidence_errors_px}")
    if max_inv_err > 1e-4:
        raise ValueError(f"Geometric invariant gate failed: {invariants_log}")
    if spec.get("strict_label_gate", True) and label_collisions > 0:
        raise ValueError(
            f"Label collision gate failed ({label_collisions} unplaced labels). "
            "Increase canvas/axis padding or set label_offset_deg on crowded points."
        )

    summary = {
        "status": "PASS",
        "title": spec.get("title", ""),
        "canvas_viewbox": [round(vb_w, 2), round(vb_h, 2)],
        "paper_width_cm": paper_width_cm,
        "font_pt": font_pt,
        "equal_scale": equal_scale,
        "min_point_separation_mm": None if min_sep_mm_observed == float("inf") else round(min_sep_mm_observed, 3),
        "points_math": {k: [round(v[0], 6), round(v[1], 6)] for k, v in pts_math.items()},
        "curve_incidence_errors_px": curve_incidence_errors_px,
        "max_curve_incidence_error_px": max_curve_err,
        "invariants": invariants_log,
        "max_invariant_residual": max_inv_err,
        "label_collision_fallbacks": label_collisions,
    }
    return svg_text, summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate zero-drift SVG (+ optional PNG & gate report) from a declarative math diagram JSON spec."
    )
    parser.add_argument("spec_json", help="Input declarative JSON spec path")
    parser.add_argument("output_svg", help="Output SVG path")
    parser.add_argument("--png", dest="output_png", default=None, help="Optional output PNG path (rendered via PyMuPDF)")
    parser.add_argument("--report", dest="report_json", default=None, help="Optional verification report JSON path")
    parser.add_argument("--scale", type=float, default=2.5, help="PNG rasterization scale (default: 2.5)")
    args = parser.parse_args()

    spec_path = Path(args.spec_json).resolve()
    svg_path = Path(args.output_svg).resolve()

    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        svg_text, report = build_diagram(spec)
        svg_path.parent.mkdir(parents=True, exist_ok=True)
        svg_path.write_text(svg_text, encoding="utf-8")
        msg = (
            f"PASS | SVG: {svg_path} | curve_err={report['max_curve_incidence_error_px']:.6f}px "
            f"| inv_err={report['max_invariant_residual']:.2e}"
        )
        if args.output_png:
            png_path = Path(args.output_png).resolve()
            w, h = render_svg_to_png(svg_path, png_path, scale=args.scale)
            report["png_path"] = str(png_path)
            report["png_size"] = [w, h]
            msg += f" | PNG: {png_path} ({w}x{h})"
        if args.report_json:
            rep_path = Path(args.report_json).resolve()
            rep_path.parent.mkdir(parents=True, exist_ok=True)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            msg += f" | REPORT: {rep_path}"
        print(msg)
        return 0
    except Exception as exc:
        print(f"REJECTED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
