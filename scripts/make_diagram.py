#!/usr/bin/env python3
"""Generate a minimal math diagram SVG from a small JSON specification."""

from __future__ import annotations

import argparse
import json
import math
import re
from html import escape
from pathlib import Path
from typing import Any, Iterable


DEFAULT_STYLE = {
    "background": "#ffffff",
    "stroke": "#111111",
    "stroke_width": 5.0,
    "font_family": "'Times New Roman', Times, serif",
    "font_size": 62.0,
    "font_style": "italic",
    "point_font_style": "italic",
    "math_symbol_font_style": "italic",
    "value_font_style": "normal",
    "point_radius": 4.2,
    "minimum_visible_point_radius": 2.0,
    "right_angle_size": 26.0,
    "angle_label_min_gap": 6.5,
    "angle_label_width_factor": 0.56,
    "angle_label_height_factor": 0.74,
    "angle_label_arc": True,
    "angle_arc_stroke_scale": 0.78,
}


def number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    if not math.isfinite(float(value)):
        raise ValueError(f"{label} must be finite")
    return float(value)


def point(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{label} must be [x, y]")
    return number(value[0], f"{label}[0]"), number(value[1], f"{label}[1]")


def fmt(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text not in {"", "-0"} else "0"


def infer_font_style(text: str, style: dict[str, Any]) -> str:
    stripped = text.strip()
    if re.fullmatch(r"[A-Za-z\u0370-\u03ff]+", stripped):
        return str(style["math_symbol_font_style"])
    return str(style["value_font_style"])


def vector(origin: tuple[float, float], toward: tuple[float, float]) -> tuple[float, float]:
    return toward[0] - origin[0], toward[1] - origin[1]


def unit(origin: tuple[float, float], toward: tuple[float, float], label: str) -> tuple[float, float]:
    dx, dy = vector(origin, toward)
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        raise ValueError(f"{label} has zero length")
    return dx / length, dy / length


def normalized_dot(
    vertex: tuple[float, float],
    toward1: tuple[float, float],
    toward2: tuple[float, float],
) -> float:
    u1 = unit(vertex, toward1, "first ray")
    u2 = unit(vertex, toward2, "second ray")
    return u1[0] * u2[0] + u1[1] * u2[1]


def angle_between(
    vertex: tuple[float, float],
    toward1: tuple[float, float],
    toward2: tuple[float, float],
) -> float:
    dot = normalized_dot(vertex, toward1, toward2)
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def distance(
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    return math.hypot(end[0] - start[0], end[1] - start[1])


def line_distance(
    vertex: tuple[float, float],
    toward: tuple[float, float],
    p: tuple[float, float],
) -> float:
    direction = unit(vertex, toward, "angle boundary ray")
    offset = vector(vertex, p)
    return abs(direction[0] * offset[1] - direction[1] * offset[0])


def angle_value(value: Any, label: str) -> float:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    vertex = point(value.get("vertex"), f"{label}.vertex")
    toward1 = point(value.get("toward1"), f"{label}.toward1")
    toward2 = point(value.get("toward2"), f"{label}.toward2")
    return angle_between(vertex, toward1, toward2)


def segment(value: Any, label: str) -> tuple[tuple[float, float], tuple[float, float]]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{label} must contain two points")
    start = point(value[0], f"{label}[0]")
    end = point(value[1], f"{label}[1]")
    if distance(start, end) <= 1e-9:
        raise ValueError(f"{label} is degenerate")
    return start, end


def is_inside_minor_sector(
    vertex: tuple[float, float],
    toward1: tuple[float, float],
    toward2: tuple[float, float],
    p: tuple[float, float],
    tolerance_degrees: float = 1e-5,
) -> bool:
    if distance(vertex, p) <= 1e-9:
        return False
    total = angle_between(vertex, toward1, toward2)
    first = angle_between(vertex, toward1, p)
    second = angle_between(vertex, p, toward2)
    return abs((first + second) - total) <= tolerance_degrees


def angle_label_box(
    center: tuple[float, float],
    text: str,
    font_size: float,
    width_factor: float,
    height_factor: float,
) -> tuple[list[tuple[float, float]], float, float]:
    width = max(font_size * 0.55, font_size * width_factor * max(1, len(text)))
    height = font_size * height_factor
    half_width = width / 2
    half_height = height / 2
    corners = [
        (center[0] - half_width, center[1] - half_height),
        (center[0] + half_width, center[1] - half_height),
        (center[0] + half_width, center[1] + half_height),
        (center[0] - half_width, center[1] + half_height),
    ]
    return corners, width, height


def compute_angle_arc(
    item: dict[str, Any],
    index: int,
    style: dict[str, Any],
    stroke_width_num: float,
) -> tuple[float, str | None]:
    prefix = f"angle_labels[{index}]"
    show_arc = item.get("show_arc", style.get("angle_label_arc", True))
    if not isinstance(show_arc, bool):
        raise ValueError(f"{prefix}.show_arc must be true or false")
    if not show_arc:
        return 0.0, None
    vertex = point(item.get("vertex"), f"{prefix}.vertex")
    toward1 = point(item.get("toward1"), f"{prefix}.toward1")
    toward2 = point(item.get("toward2"), f"{prefix}.toward2")
    angle = angle_between(vertex, toward1, toward2)
    if angle <= 1e-6 or angle >= 179.999999:
        raise ValueError(f"{prefix} must use two non-opposite rays")
    u1 = unit(vertex, toward1, f"{prefix}.toward1")
    u2 = unit(vertex, toward2, f"{prefix}.toward2")
    ray_limit = min(distance(vertex, toward1), distance(vertex, toward2))
    font_size = number(item.get("font_size", style["font_size"]), f"{prefix}.font_size")
    if "arc_radius" in item:
        arc_r = number(item["arc_radius"], f"{prefix}.arc_radius")
        if arc_r <= 0 or arc_r >= ray_limit:
            raise ValueError(f"{prefix}.arc_radius must be between 0 and ray length")
    else:
        if angle >= 55.0:
            base_r = min(max(font_size * 0.52, 24.0), 38.0)
        elif angle >= 32.0:
            base_r = min(max(font_size * 0.64, 28.0), 46.0)
        else:
            base_r = min(max(font_size * 0.78, 32.0), 54.0)
        arc_r = min(base_r, ray_limit * 0.42)
    p1 = (vertex[0] + u1[0] * arc_r, vertex[1] + u1[1] * arc_r)
    p2 = (vertex[0] + u2[0] * arc_r, vertex[1] + u2[1] * arc_r)
    a1 = math.atan2(u1[1], u1[0])
    a2 = math.atan2(u2[1], u2[0])
    delta = (a2 - a1 + math.pi) % (2.0 * math.pi) - math.pi
    sweep = 1 if delta >= 0 else 0
    arc_sw = stroke_width_num * number(
        style.get("angle_arc_stroke_scale", 0.8), "style.angle_arc_stroke_scale"
    )
    arc_svg = (
        f'    <path data-role="angle-arc" '
        f'd="M {fmt(p1[0])} {fmt(p1[1])} '
        f'A {fmt(arc_r)} {fmt(arc_r)} 0 0 {sweep} {fmt(p2[0])} {fmt(p2[1])}" '
        f'stroke-width="{fmt(arc_sw)}"/>'
    )
    return arc_r, arc_svg


def place_angle_label(
    item: dict[str, Any],
    index: int,
    style: dict[str, Any],
    width: float,
    height: float,
    arc_radius: float = 0.0,
) -> tuple[tuple[float, float], float, float, float]:
    prefix = f"angle_labels[{index}]"
    vertex = point(item.get("vertex"), f"{prefix}.vertex")
    toward1 = point(item.get("toward1"), f"{prefix}.toward1")
    toward2 = point(item.get("toward2"), f"{prefix}.toward2")
    ensure_inside(vertex, width, height, f"{prefix}.vertex")

    spoken_as = item.get("spoken_as")
    if not isinstance(spoken_as, str) or not spoken_as.strip():
        raise ValueError(f"{prefix}.spoken_as must be a non-empty oral/written angle name")

    angle = angle_between(vertex, toward1, toward2)
    if angle <= 1e-6 or angle >= 179.999999:
        raise ValueError(f"{prefix} must use two non-opposite rays")

    u1 = unit(vertex, toward1, f"{prefix}.toward1")
    u2 = unit(vertex, toward2, f"{prefix}.toward2")
    bisector_raw = (u1[0] + u2[0], u1[1] + u2[1])
    bisector_length = math.hypot(*bisector_raw)
    if bisector_length <= 1e-9:
        raise ValueError(f"{prefix} has no stable minor-angle bisector")
    bisector = (bisector_raw[0] / bisector_length, bisector_raw[1] / bisector_length)

    text = str(item.get("text", ""))
    if not text:
        raise ValueError(f"{prefix}.text must not be empty")
    if "font_size" in item:
        font_size = number(item["font_size"], f"{prefix}.font_size")
    else:
        base_fs = number(style["font_size"], "style.font_size")
        has_digit_or_deg = any(ch.isdigit() or ch == "°" for ch in text)
        font_size = round(base_fs * (0.806 if has_digit_or_deg else 0.88), 2)
    min_gap = number(
        item.get("min_gap", style["angle_label_min_gap"]),
        f"{prefix}.min_gap",
    )
    width_factor = number(
        item.get("width_factor", style["angle_label_width_factor"]),
        f"{prefix}.width_factor",
    )
    height_factor = number(
        item.get("height_factor", style["angle_label_height_factor"]),
        f"{prefix}.height_factor",
    )
    if font_size <= 0 or min_gap < 0 or width_factor <= 0 or height_factor <= 0:
        raise ValueError(f"{prefix} has invalid label sizing")

    auto_avoid = item.get("auto_avoid", True)
    if not isinstance(auto_avoid, bool):
        raise ValueError(f"{prefix}.auto_avoid must be true or false")

    ray_limit = min(distance(vertex, toward1), distance(vertex, toward2))
    radius_value = item.get("radius")

    def try_search(cand_size: float, cand_gap: float, max_r_override: float | None = None):
        if radius_value is not None:
            radii: Iterable[float] = [number(radius_value, f"{prefix}.radius")]
        else:
            start_r = (
                arc_radius + cand_size * 0.48 + 5.0
                if arc_radius > 0
                else max(cand_size * 0.95, 28.0)
            )
            default_max_r = ray_limit - cand_size * 0.40
            max_r = (
                max_r_override
                if max_r_override is not None
                else number(item.get("max_radius", default_max_r), f"{prefix}.max_radius")
            )
            step_count = int((max_r - start_r) / 2.0) + 1 if max_r >= start_r else 0
            radii = (start_r + step * 2.0 for step in range(step_count))

        for radius in radii:
            if radius <= 0:
                continue
            center = (
                vertex[0] + bisector[0] * radius,
                vertex[1] + bisector[1] * radius,
            )
            corners, box_width, box_height = angle_label_box(
                center, text, cand_size, width_factor, height_factor
            )
            if any(not (0 <= p[0] <= width and 0 <= p[1] <= height) for p in corners):
                continue
            if any(distance(vertex, p) > ray_limit - cand_gap for p in corners):
                continue
            if any(
                not is_inside_minor_sector(vertex, toward1, toward2, p)
                for p in corners
            ):
                continue
            if any(
                line_distance(vertex, toward1, p) < cand_gap
                or line_distance(vertex, toward2, p) < cand_gap
                for p in corners
            ):
                continue
            return center, cand_size, box_width, box_height
        return None

    hit = try_search(font_size, min_gap)
    if hit is not None:
        return hit

    if auto_avoid and radius_value is None and "max_radius" not in item:
        for scale in (0.88, 0.78, 0.70):
            hit = try_search(font_size * scale, min(min_gap, 3.0), ray_limit - 3.0)
            if hit is not None:
                return hit
        if angle < 28.0:
            cand_size = font_size * 0.78
            ext_r = min(
                max(arc_radius + cand_size * 0.65 + 8.0, 46.0),
                max(ray_limit * 0.80, 50.0),
            )
            center = (
                vertex[0] + bisector[0] * ext_r,
                vertex[1] + bisector[1] * ext_r,
            )
            corners, box_width, box_height = angle_label_box(
                center, text, cand_size, width_factor, height_factor
            )
            if all(0 <= p[0] <= width and 0 <= p[1] <= height for p in corners):
                return center, cand_size, box_width, box_height

    raise ValueError(
        f"{prefix} cannot fit its full text box inside the {angle:.3f}° angle; "
        "extend the rays, widen the layout, or reduce the label size"
    )


def validate_angle_label_names(
    angle_labels: list[Any],
    labels: list[Any],
    named_points: list[Any],
) -> None:
    visible_point_names = {
        str(item.get("text", "")).strip()
        for item in labels
        if isinstance(item, dict)
        and re.fullmatch(r"[A-Z]", str(item.get("text", "")).strip())
    }
    visible_point_names.update(
        str(item.get("id", "")).strip()
        for item in named_points
        if isinstance(item, dict)
        and re.fullmatch(r"[A-Z]", str(item.get("id", "")).strip())
    )

    for index, item in enumerate(angle_labels, start=1):
        prefix = f"angle_labels[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{prefix} must be an object")

        spoken_as = item.get("spoken_as")
        if not isinstance(spoken_as, str):
            raise ValueError(
                f"{prefix}.spoken_as must be a three-letter angle such as ∠ABC"
            )
        match = re.fullmatch(r"∠([A-Z])([A-Z])([A-Z])", spoken_as.strip())
        if match is None:
            raise ValueError(
                f"{prefix}.spoken_as must be a three-letter angle such as ∠ABC; "
                "numbers and Greek letters are display labels only"
            )

        missing = sorted(set(match.groups()) - visible_point_names)
        if missing:
            raise ValueError(
                f"{prefix}.spoken_as uses point labels not visible in labels: "
                f"{', '.join(missing)}"
            )


def ensure_inside(
    p: tuple[float, float],
    width: float,
    height: float,
    label: str,
) -> None:
    if not (0 <= p[0] <= width and 0 <= p[1] <= height):
        raise ValueError(f"{label} {p} is outside the {fmt(width)}x{fmt(height)} canvas")


def point_on_segment(
    candidate: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
    tolerance_px: float,
) -> bool:
    if distance(start, end) <= 1e-9:
        return False
    if line_distance(start, end, candidate) > tolerance_px:
        return False
    dx, dy = vector(start, end)
    length_squared = dx * dx + dy * dy
    offset = vector(start, candidate)
    projection = (offset[0] * dx + offset[1] * dy) / length_squared
    margin = tolerance_px / math.sqrt(length_squared)
    return -margin <= projection <= 1.0 + margin


def parse_named_points(
    named_points: list[Any],
    width: float,
    height: float,
) -> dict[str, tuple[float, float]]:
    result: dict[str, tuple[float, float]] = {}
    for index, item in enumerate(named_points, start=1):
        prefix = f"named_points[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{prefix} must be an object")
        point_id = str(item.get("id", "")).strip()
        if re.fullmatch(r"[A-Z]", point_id) is None:
            raise ValueError(f"{prefix}.id must be one uppercase Latin letter")
        if point_id in result:
            raise ValueError(f"{prefix}.id is duplicated: {point_id}")
        at = point(item.get("at"), f"{prefix}.at")
        label_at = point(item.get("label_at"), f"{prefix}.label_at")
        ensure_inside(at, width, height, f"{prefix}.at")
        ensure_inside(label_at, width, height, f"{prefix}.label_at")
        role = str(item.get("role", "reference"))
        if role not in {"intersection", "reference", "endpoint"}:
            raise ValueError(
                f"{prefix}.role must be intersection, reference, or endpoint"
            )
        show_marker = item.get("show_marker", False)
        if not isinstance(show_marker, bool):
            raise ValueError(f"{prefix}.show_marker must be true or false")
        requires_angle_coverage = item.get(
            "requires_angle_coverage",
            role == "intersection",
        )
        if not isinstance(requires_angle_coverage, bool):
            raise ValueError(
                f"{prefix}.requires_angle_coverage must be true or false"
            )
        result[point_id] = at
    return result


def validate_full_angle_naming(
    named_point_map: dict[str, tuple[float, float]],
    named_points: list[Any],
    angle_vertices: list[Any],
    lines: list[Any],
    require_full_angle_naming: bool,
) -> dict[str, set[str]]:
    if require_full_angle_naming and not angle_vertices:
        raise ValueError(
            "require_full_angle_naming=true requires at least one angle_vertices entry"
        )

    parsed_lines: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for index, item in enumerate(lines, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"lines[{index}] must be an object")
        start = point(item.get("from"), f"lines[{index}].from")
        end = point(item.get("to"), f"lines[{index}].to")
        if distance(start, end) <= 1e-9:
            raise ValueError(f"lines[{index}] is degenerate")
        parsed_lines.append((start, end))

    vertex_rays: dict[str, set[str]] = {}
    covered_vertices: set[str] = set()
    direction_tolerance = math.cos(math.radians(0.5))

    for index, item in enumerate(angle_vertices, start=1):
        prefix = f"angle_vertices[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{prefix} must be an object")
        vertex_id = str(item.get("vertex_id", "")).strip()
        if vertex_id not in named_point_map:
            raise ValueError(f"{prefix}.vertex_id is not a named point: {vertex_id}")
        if vertex_id in covered_vertices:
            raise ValueError(f"{prefix}.vertex_id is duplicated: {vertex_id}")
        covered_vertices.add(vertex_id)
        vertex = named_point_map[vertex_id]
        tolerance_px = number(item.get("tolerance_px", 0.75), f"{prefix}.tolerance_px")
        if tolerance_px <= 0:
            raise ValueError(f"{prefix}.tolerance_px must be positive")
        ray_ids = item.get("ray_point_ids")
        if not isinstance(ray_ids, list) or len(ray_ids) < 2:
            raise ValueError(f"{prefix}.ray_point_ids must contain at least two point ids")
        normalized_ids = [str(value).strip() for value in ray_ids]
        if len(set(normalized_ids)) != len(normalized_ids):
            raise ValueError(f"{prefix}.ray_point_ids must not contain duplicates")

        expected_directions: list[tuple[float, float]] = []
        for line_start, line_end in parsed_lines:
            if not point_on_segment(vertex, line_start, line_end, tolerance_px):
                continue
            for endpoint in (line_start, line_end):
                if distance(vertex, endpoint) <= tolerance_px:
                    continue
                direction = unit(vertex, endpoint, f"{prefix} incident line")
                if not any(
                    direction[0] * other[0] + direction[1] * other[1]
                    >= direction_tolerance
                    for other in expected_directions
                ):
                    expected_directions.append(direction)

        if require_full_angle_naming and len(expected_directions) < 2:
            raise ValueError(
                f"{prefix}.vertex_id is not incident to enough drawn half-rays"
            )

        provided_directions: list[tuple[float, float]] = []
        for ray_id in normalized_ids:
            if ray_id == vertex_id:
                raise ValueError(f"{prefix} cannot use its vertex as a ray point")
            if ray_id not in named_point_map:
                raise ValueError(f"{prefix} uses an unknown ray point: {ray_id}")
            ray_point = named_point_map[ray_id]
            if not any(
                point_on_segment(vertex, start, end, tolerance_px)
                and point_on_segment(ray_point, start, end, tolerance_px)
                for start, end in parsed_lines
            ):
                raise ValueError(
                    f"{prefix} ray point {ray_id} is not on a drawn line through {vertex_id}"
                )
            direction = unit(vertex, ray_point, f"{prefix} ray point {ray_id}")
            if any(
                direction[0] * other[0] + direction[1] * other[1]
                >= direction_tolerance
                for other in provided_directions
            ):
                raise ValueError(
                    f"{prefix} assigns more than one point to the same half-ray"
                )
            provided_directions.append(direction)

        if require_full_angle_naming:
            missing_count = sum(
                1
                for expected in expected_directions
                if not any(
                    expected[0] * provided[0] + expected[1] * provided[1]
                    >= direction_tolerance
                    for provided in provided_directions
                )
            )
            if missing_count:
                raise ValueError(
                    f"{prefix} leaves {missing_count} incident half-ray(s) unnamed"
                )
        vertex_rays[vertex_id] = set(normalized_ids)

    if require_full_angle_naming:
        required_vertex_ids = {
            str(item.get("id", "")).strip()
            for item in named_points
            if isinstance(item, dict)
            and item.get(
                "requires_angle_coverage",
                str(item.get("role", "reference")) == "intersection",
            )
        }
        missing_vertices = sorted(required_vertex_ids - covered_vertices)
        if missing_vertices:
            raise ValueError(
                "require_full_angle_naming leaves angle vertices uncovered: "
                f"{', '.join(missing_vertices)}"
            )
    return vertex_rays


def resolve_angle_labels(
    angle_labels: list[Any],
    named_point_map: dict[str, tuple[float, float]],
    vertex_rays: dict[str, set[str]],
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    id_fields = ("vertex_id", "ray1_point_id", "ray2_point_id")
    for index, item in enumerate(angle_labels, start=1):
        prefix = f"angle_labels[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{prefix} must be an object")
        uses_ids = any(field in item for field in id_fields)
        if not uses_ids:
            resolved.append(dict(item))
            continue
        if not all(field in item for field in id_fields):
            raise ValueError(f"{prefix} must provide all three point-id fields")
        vertex_id = str(item["vertex_id"]).strip()
        ray1_id = str(item["ray1_point_id"]).strip()
        ray2_id = str(item["ray2_point_id"]).strip()
        if vertex_id not in named_point_map:
            raise ValueError(f"{prefix}.vertex_id is not a named point: {vertex_id}")
        allowed_rays = vertex_rays.get(vertex_id)
        if allowed_rays is None:
            raise ValueError(
                f"{prefix}.vertex_id must have an angle_vertices coverage entry"
            )
        if ray1_id not in allowed_rays or ray2_id not in allowed_rays:
            raise ValueError(
                f"{prefix} must use two half-rays declared for vertex {vertex_id}"
            )
        if ray1_id == ray2_id:
            raise ValueError(f"{prefix} must use two different ray points")
        spoken_as = f"∠{ray1_id}{vertex_id}{ray2_id}"
        if "spoken_as" in item and str(item["spoken_as"]).strip() != spoken_as:
            raise ValueError(
                f"{prefix}.spoken_as conflicts with point ids; expected {spoken_as}"
            )
        resolved_item = dict(item)
        resolved_item["vertex"] = list(named_point_map[vertex_id])
        resolved_item["toward1"] = list(named_point_map[ray1_id])
        resolved_item["toward2"] = list(named_point_map[ray2_id])
        resolved_item["spoken_as"] = spoken_as
        resolved.append(resolved_item)
    return resolved


def validate_checks(checks: Iterable[dict[str, Any]]) -> None:
    for index, check in enumerate(checks, start=1):
        kind = check.get("type")
        prefix = f"checks[{index}]"
        if kind == "perpendicular":
            vertex = point(check.get("vertex"), f"{prefix}.vertex")
            toward1 = point(check.get("toward1"), f"{prefix}.toward1")
            toward2 = point(check.get("toward2"), f"{prefix}.toward2")
            tolerance = number(check.get("tolerance", 0.02), f"{prefix}.tolerance")
            dot = normalized_dot(vertex, toward1, toward2)
            if abs(dot) > tolerance:
                raise ValueError(
                    f"{prefix} is not perpendicular: normalized dot={dot:.6f}, "
                    f"tolerance={tolerance}"
                )
        elif kind == "collinear":
            values = check.get("points")
            if not isinstance(values, list) or len(values) < 3:
                raise ValueError(f"{prefix}.points must contain at least three points")
            points = [point(value, f"{prefix}.points") for value in values]
            tolerance = number(check.get("tolerance_px", 0.5), f"{prefix}.tolerance_px")
            start, end = points[0], points[-1]
            dx, dy = vector(start, end)
            length = math.hypot(dx, dy)
            if length <= 1e-9:
                raise ValueError(f"{prefix} has coincident endpoints")
            for p in points[1:-1]:
                distance = abs(dx * (start[1] - p[1]) - (start[0] - p[0]) * dy) / length
                if distance > tolerance:
                    raise ValueError(
                        f"{prefix} is not collinear: distance={distance:.6f}px, "
                        f"tolerance={tolerance}px"
                    )
        elif kind == "angle_bisector":
            vertex = point(check.get("vertex"), f"{prefix}.vertex")
            side1 = point(check.get("side1"), f"{prefix}.side1")
            bisector = point(check.get("bisector"), f"{prefix}.bisector")
            side2 = point(check.get("side2"), f"{prefix}.side2")
            tolerance = number(
                check.get("tolerance_degrees", 0.5),
                f"{prefix}.tolerance_degrees",
            )
            first = angle_between(vertex, side1, bisector)
            second = angle_between(vertex, bisector, side2)
            if abs(first - second) > tolerance:
                raise ValueError(
                    f"{prefix} does not bisect the angle: {first:.6f}° vs "
                    f"{second:.6f}°, tolerance={tolerance}°"
                )
        elif kind == "parallel":
            line1 = segment(check.get("line1"), f"{prefix}.line1")
            line2 = segment(check.get("line2"), f"{prefix}.line2")
            tolerance = number(check.get("tolerance", 0.002), f"{prefix}.tolerance")
            first = vector(*line1)
            second = vector(*line2)
            normalized_cross = abs(first[0] * second[1] - first[1] * second[0]) / (
                math.hypot(*first) * math.hypot(*second)
            )
            if normalized_cross > tolerance:
                raise ValueError(
                    f"{prefix} is not parallel: normalized cross={normalized_cross:.6f}, "
                    f"tolerance={tolerance}"
                )
        elif kind == "angle_measure":
            actual = angle_value(check, prefix)
            expected = number(check.get("degrees"), f"{prefix}.degrees")
            tolerance = number(
                check.get("tolerance_degrees", 0.5),
                f"{prefix}.tolerance_degrees",
            )
            if abs(actual - expected) > tolerance:
                raise ValueError(
                    f"{prefix} angle is {actual:.6f}°, expected {expected:.6f}° "
                    f"within {tolerance}°"
                )
        elif kind == "equal_angles":
            first = angle_value(check.get("angle1"), f"{prefix}.angle1")
            second = angle_value(check.get("angle2"), f"{prefix}.angle2")
            tolerance = number(
                check.get("tolerance_degrees", 0.5),
                f"{prefix}.tolerance_degrees",
            )
            if abs(first - second) > tolerance:
                raise ValueError(
                    f"{prefix} angles differ: {first:.6f}° vs {second:.6f}°, "
                    f"tolerance={tolerance}°"
                )
        else:
            raise ValueError(f"{prefix}.type is unsupported: {kind!r}")


def resolve_right_angle(item, named_point_map, prefix):
    """Resolve a marker from named geometry; reject mixed coordinate sources."""
    fields = ("vertex_id", "ray1_point_id", "ray2_point_id")
    if not any(key in item for key in fields):
        return dict(item)  # Legacy coordinates still undergo drawn-edge checks.
    if not all(key in item for key in fields):
        raise ValueError(f"{prefix} must provide all three point-id fields")
    result = dict(item)
    for key, target in zip(fields, ("vertex", "toward1", "toward2")):
        point_id = str(item[key]).strip()
        if point_id not in named_point_map:
            raise ValueError(f"{prefix}.{key} is not a named point: {point_id}")
        value = named_point_map[point_id]
        if target in item and distance(point(item[target], prefix), value) > 1e-6:
            raise ValueError(f"{prefix}.{target} conflicts with point ids")
        result[target] = list(value)
    return result


def require_drawn_edge(vertex, endpoint, lines, prefix):
    """The complete marker leg must be backed by one actually drawn segment."""
    for line in lines:
        start = point(line.get("from"), "line.from")
        end = point(line.get("to"), "line.to")
        if (point_on_segment(vertex, start, end, 1e-5)
                and point_on_segment(endpoint, start, end, 1e-5)):
            return
    raise ValueError(f"{prefix} is not attached to a drawn edge (missing, wrong-side, short or displaced edge)")


def _point_label_box(lx: float, ly: float, fs: float) -> tuple[float, float, float, float]:
    return (lx - 0.04 * fs, ly - 0.72 * fs, lx + 0.64 * fs, ly + 0.04 * fs)


def _pt_to_rect_dist(box: tuple[float, float, float, float], pt: tuple[float, float]) -> float:
    x0, y0, x1, y1 = box
    return math.hypot(max(x0 - pt[0], 0.0, pt[0] - x1), max(y0 - pt[1], 0.0, pt[1] - y1))


def _rect_to_rect_dist(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float]) -> float:
    return math.hypot(max(b1[0] - b2[2], 0.0, b2[0] - b1[2]), max(b1[1] - b2[3], 0.0, b2[1] - b1[3]))


def _pt_to_seg_dist(pt: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 <= 1e-12:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    t = max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / l2))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def _segment_hits_rect(box: tuple[float, float, float, float], a: tuple[float, float], b: tuple[float, float]) -> bool:
    x0, y0, x1, y1 = box
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p_val, q_val in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p_val) <= 1e-12:
            if q_val < 0:
                return False
        else:
            r = q_val / p_val
            if p_val < 0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _rect_to_seg_dist(box: tuple[float, float, float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    if _segment_hits_rect(box, a, b):
        return 0.0
    x0, y0, x1, y1 = box
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return min(
        _pt_to_rect_dist(box, a),
        _pt_to_rect_dist(box, b),
        *(_pt_to_seg_dist(c, a, b) for c in corners),
    )


def nudge_named_point_label(
    at: tuple[float, float],
    label_at: tuple[float, float],
    fs: float,
    width: float,
    height: float,
    drawn_segments: list[tuple[tuple[float, float], tuple[float, float]]],
    all_vertices: list[tuple[float, float]],
    placed_boxes: list[tuple[float, float, float, float]],
) -> tuple[tuple[float, float], tuple[float, float, float, float]]:
    pad = 6.0
    seg_gap = max(6.5, 0.12 * fs)
    vtx_gap = max(8.0, 0.15 * fs)
    lbl_gap = 5.0

    def clearance(lx: float, ly: float) -> tuple[bool, float, tuple[float, float, float, float]]:
        box = _point_label_box(lx, ly, fs)
        inside = box[0] >= pad and box[1] >= pad and box[2] <= width - pad and box[3] <= height - pad
        if not inside:
            return False, -1.0, box
        min_seg = min((_rect_to_seg_dist(box, s[0], s[1]) for s in drawn_segments), default=1e9)
        min_vtx = min((_pt_to_rect_dist(box, v) for v in all_vertices), default=1e9)
        min_lbl = min((_rect_to_rect_dist(box, b) for b in placed_boxes), default=1e9)
        ok = min_seg >= seg_gap and min_vtx >= vtx_gap and min_lbl >= lbl_gap
        return ok, min(min_seg, min_vtx, min_lbl), box

    ok0, score0, box0 = clearance(label_at[0], label_at[1])
    if ok0:
        return label_at, box0

    if distance(at, label_at) > 1.0:
        ux, uy = unit(at, label_at, "point label direction")
    else:
        rx, ry = 0.0, 0.0
        for s_start, s_end in drawn_segments:
            if distance(at, s_start) <= 1.0 and distance(at, s_end) > 1.0:
                d = unit(at, s_end, "ray")
                rx += d[0]; ry += d[1]
            elif distance(at, s_end) <= 1.0 and distance(at, s_start) > 1.0:
                d = unit(at, s_start, "ray")
                rx += d[0]; ry += d[1]
        norm = math.hypot(rx, ry)
        ux, uy = (-rx / norm, -ry / norm) if norm > 1e-6 else (-0.70710678, 0.70710678)

    start_r = max(distance(at, label_at), 0.52 * fs)
    max_r = max(start_r + 12.0, 1.85 * fs)
    best_fallback: tuple[float, tuple[float, float], tuple[float, float, float, float]] = (score0, label_at, box0)

    for deg in (0.0, -15.0, 15.0, -30.0, 30.0, -45.0, 45.0, -65.0, 65.0, -90.0, 90.0, 180.0):
        rad = math.radians(deg)
        ca, sa = math.cos(rad), math.sin(rad)
        dx, dy = ux * ca - uy * sa, ux * sa + uy * ca
        r = start_r
        while r <= max_r + 1e-6:
            cx, cy = at[0] + dx * r, at[1] + dy * r
            lx, ly = cx - 0.30 * fs, cy + 0.34 * fs
            ok, sc, box = clearance(lx, ly)
            if ok:
                return (lx, ly), box
            if sc > best_fallback[0]:
                best_fallback = (sc, (lx, ly), box)
            r += 3.0

    return best_fallback[1], best_fallback[2]


def generate_svg(spec: dict[str, Any]) -> str:
    canvas = spec.get("canvas", {})
    width = number(canvas.get("width", 920), "canvas.width")
    height = number(canvas.get("height", 540), "canvas.height")
    if width <= 0 or height <= 0:
        raise ValueError("canvas dimensions must be positive")

    style = dict(DEFAULT_STYLE)
    overrides = spec.get("style", {})
    if not isinstance(overrides, dict):
        raise ValueError("style must be an object")
    if abs(width - 920.0) > 1e-6:
        canvas_ratio = width / 920.0
        if "stroke_width" not in overrides:
            style["stroke_width"] = round(DEFAULT_STYLE["stroke_width"] * canvas_ratio, 2)
        if "font_size" not in overrides:
            style["font_size"] = round(DEFAULT_STYLE["font_size"] * canvas_ratio, 2)
        if "right_angle_size" not in overrides:
            style["right_angle_size"] = round(DEFAULT_STYLE["right_angle_size"] * canvas_ratio, 1)
    style.update(overrides)
    minimum_visible_point_radius = number(
        style["minimum_visible_point_radius"],
        "style.minimum_visible_point_radius",
    )
    if minimum_visible_point_radius <= 0:
        raise ValueError("style.minimum_visible_point_radius must be positive")

    if "parallel_marks" in spec and spec.get("parallel_marks"):
        raise ValueError(
            "沪教版题图规范禁止在平行线上绘制单/双箭头平行标记（parallel_marks）；平行条件仅在题干文字中给出"
        )
    lines = spec.get("lines", [])
    points = spec.get("points", [])
    labels = spec.get("labels", [])
    named_points = spec.get("named_points", [])
    angle_vertices = spec.get("angle_vertices", [])
    angle_labels = spec.get("angle_labels", [])
    right_angles = spec.get("right_angles", [])
    checks = spec.get("checks", [])
    for name, values in (
        ("lines", lines),
        ("points", points),
        ("labels", labels),
        ("named_points", named_points),
        ("angle_vertices", angle_vertices),
        ("angle_labels", angle_labels),
        ("right_angles", right_angles),
        ("checks", checks),
    ):
        if not isinstance(values, list):
            raise ValueError(f"{name} must be an array")

    require_full_angle_naming = spec.get("require_full_angle_naming", False)
    if not isinstance(require_full_angle_naming, bool):
        raise ValueError("require_full_angle_naming must be true or false")
    named_point_map = parse_named_points(named_points, width, height)
    vertex_rays = validate_full_angle_naming(
        named_point_map,
        named_points,
        angle_vertices,
        lines,
        require_full_angle_naming,
    )
    resolved_angle_labels = resolve_angle_labels(
        angle_labels,
        named_point_map,
        vertex_rays,
    )
    validate_angle_label_names(resolved_angle_labels, labels, named_points)
    validate_checks(checks)

    svg: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{fmt(width)}" height="{fmt(height)}" '
            f'viewBox="0 0 {fmt(width)} {fmt(height)}">'
        )
    ]
    title = spec.get("title")
    if title:
        svg.append(f"  <title>{escape(str(title))}</title>")
    svg.append(
        f'  <rect width="{fmt(width)}" height="{fmt(height)}" '
        f'fill="{escape(str(style["background"]), quote=True)}"/>'
    )

    stroke = escape(str(style["stroke"]), quote=True)
    stroke_width_num = number(style["stroke_width"], "style.stroke_width")
    stroke_width = fmt(stroke_width_num)
    svg.append(
        f'  <g fill="none" stroke="{stroke}" stroke-width="{stroke_width}" '
        f'stroke-linecap="round" stroke-linejoin="round">'
    )

    drawn_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for index, item in enumerate(lines, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"lines[{index}] must be an object")
        start = point(item.get("from"), f"lines[{index}].from")
        end = point(item.get("to"), f"lines[{index}].to")
        ensure_inside(start, width, height, f"lines[{index}].from")
        ensure_inside(end, width, height, f"lines[{index}].to")
        if math.hypot(end[0] - start[0], end[1] - start[1]) <= 1e-9:
            raise ValueError(f"lines[{index}] is degenerate")
        drawn_segments.append((start, end))
        data_id = item.get("id")
        id_attribute = (
            f' data-id="{escape(str(data_id), quote=True)}"' if data_id is not None else ""
        )
        svg.append(
            f'    <line{id_attribute} x1="{fmt(start[0])}" y1="{fmt(start[1])}" '
            f'x2="{fmt(end[0])}" y2="{fmt(end[1])}"/>'
        )

    for index, item in enumerate(right_angles, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"right_angles[{index}] must be an object")
        item = resolve_right_angle(item, named_point_map, f"right_angles[{index}]")
        vertex = point(item.get("vertex"), f"right_angles[{index}].vertex")
        toward1 = point(item.get("toward1"), f"right_angles[{index}].toward1")
        toward2 = point(item.get("toward2"), f"right_angles[{index}].toward2")
        ensure_inside(vertex, width, height, f"right_angles[{index}].vertex")
        tolerance = number(
            item.get("tolerance", 0.02),
            f"right_angles[{index}].tolerance",
        )
        if not 0 <= tolerance <= 0.02:
            raise ValueError(f"right_angles[{index}].tolerance must be between 0 and 0.02")
        dot = normalized_dot(vertex, toward1, toward2)
        if abs(dot) > tolerance:
            raise ValueError(
                f"right_angles[{index}] is not perpendicular: "
                f"normalized dot={dot:.6f}, tolerance={tolerance}"
            )
        size = number(
            item.get("size", style["right_angle_size"]),
            f"right_angles[{index}].size",
        )
        if size <= 0:
            raise ValueError(f"right_angles[{index}].size must be positive")
        u1 = unit(vertex, toward1, "first right-angle ray")
        u2 = unit(vertex, toward2, "second right-angle ray")
        p1 = vertex[0] + u1[0] * size, vertex[1] + u1[1] * size
        corner = p1[0] + u2[0] * size, p1[1] + u2[1] * size
        p2 = vertex[0] + u2[0] * size, vertex[1] + u2[1] * size
        require_drawn_edge(vertex, p1, lines, f"right_angles[{index}].first_ray")
        require_drawn_edge(vertex, p2, lines, f"right_angles[{index}].second_ray")
        for name, p in (("p1", p1), ("corner", corner), ("p2", p2)):
            ensure_inside(p, width, height, f"right_angles[{index}].{name}")
        drawn_segments.append((p1, corner))
        drawn_segments.append((corner, p2))
        svg.append(
            f'    <path data-role="right-angle" '
            f'd="M {fmt(p1[0])} {fmt(p1[1])} '
            f'L {fmt(corner[0])} {fmt(corner[1])} '
            f'L {fmt(p2[0])} {fmt(p2[1])}"/>'
        )
    arc_radii: list[float] = []
    for index, item in enumerate(resolved_angle_labels, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"angle_labels[{index}] must be an object")
        arc_r, arc_svg = compute_angle_arc(item, index, style, stroke_width_num)
        arc_radii.append(arc_r)
        if arc_svg is not None:
            svg.append(arc_svg)
    svg.append("  </g>")

    for index, item in enumerate(points, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"points[{index}] must be an object")
        at = point(item.get("at"), f"points[{index}].at")
        ensure_inside(at, width, height, f"points[{index}].at")
        radius = number(
            item.get("radius", style["point_radius"]),
            f"points[{index}].radius",
        )
        if radius < minimum_visible_point_radius:
            raise ValueError(
                f"points[{index}].radius must be at least "
                f"style.minimum_visible_point_radius="
                f"{fmt(minimum_visible_point_radius)}; omit the point instead "
                "of drawing a nearly invisible marker"
            )
        svg.append(
            f'  <circle cx="{fmt(at[0])}" cy="{fmt(at[1])}" '
            f'r="{fmt(radius)}" fill="{stroke}"/>'
        )

    for index, item in enumerate(named_points, start=1):
        show_marker = item.get("show_marker", False)
        if not show_marker:
            continue
        at = named_point_map[str(item["id"]).strip()]
        radius = number(
            item.get("radius", style["point_radius"]),
            f"named_points[{index}].radius",
        )
        if radius < minimum_visible_point_radius:
            raise ValueError(
                f"named_points[{index}].radius must be at least "
                f"style.minimum_visible_point_radius="
                f"{fmt(minimum_visible_point_radius)}; set show_marker=false "
                "instead of drawing a nearly invisible marker"
            )
        svg.append(
            f'  <circle data-role="named-point" '
            f'data-point-id="{escape(str(item["id"]), quote=True)}" '
            f'cx="{fmt(at[0])}" cy="{fmt(at[1])}" '
            f'r="{fmt(radius)}" fill="{stroke}"/>'
        )

    font_family = escape(str(style["font_family"]), quote=True)
    default_font_size = number(style["font_size"], "style.font_size")
    font_size = fmt(default_font_size)
    point_font_style = str(
        style.get("point_font_style", style["font_style"])
    )
    svg.append(
        f'  <g fill="{stroke}" font-family="{font_family}" '
        f'font-size="{font_size}">'
    )
    all_vertices: list[tuple[float, float]] = list(named_point_map.values()) + [
        point(p.get("at"), "point.at") for p in points if isinstance(p, dict)
    ]
    placed_point_boxes: list[tuple[float, float, float, float]] = []
    for index, item in enumerate(named_points, start=1):
        point_id = str(item["id"]).strip()
        at_pt = named_point_map[point_id]
        raw_label_at = point(item.get("label_at"), f"named_points[{index}].label_at")
        size_attribute = ""
        eff_size = default_font_size
        if "font_size" in item:
            eff_size = number(
                item["font_size"],
                f"named_points[{index}].font_size",
            )
            size_attribute = f' font-size="{fmt(eff_size)}"'
        if item.get("auto_avoid", True) is not False:
            label_at, lbox = nudge_named_point_label(
                at_pt,
                raw_label_at,
                eff_size,
                width,
                height,
                drawn_segments,
                all_vertices,
                placed_point_boxes,
            )
            placed_point_boxes.append(lbox)
        else:
            label_at = raw_label_at
            placed_point_boxes.append(_point_label_box(label_at[0], label_at[1], eff_size))
        item_font_style = escape(
            str(item.get("font_style", point_font_style)),
            quote=True,
        )
        svg.append(
            f'    <text data-role="named-point-label" '
            f'data-point-id="{escape(point_id, quote=True)}" '
            f'x="{fmt(label_at[0])}" y="{fmt(label_at[1])}"'
            f'{size_attribute} font-style="{item_font_style}">'
            f"{escape(point_id)}</text>"
        )
    for index, item in enumerate(labels, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"labels[{index}] must be an object")
        at = point(item.get("at"), f"labels[{index}].at")
        ensure_inside(at, width, height, f"labels[{index}].at")
        raw_text = str(item.get("text", ""))
        if raw_text.strip() in {">", ">>", ">>>", "▸", "▸▸", "»", "//"}:
            raise ValueError(
                f"labels[{index}] 禁止用箭头符号（{raw_text.strip()}）在线上标平行；沪教版题图平行条件仅在题干文字给出"
            )
        text = escape(raw_text)
        size_attribute = ""
        if "font_size" in item:
            item_size = number(item["font_size"], f"labels[{index}].font_size")
            size_attribute = f' font-size="{fmt(item_size)}"'
        item_font_style = escape(
            str(item.get("font_style", infer_font_style(raw_text, style))),
            quote=True,
        )
        svg.append(
            f'    <text x="{fmt(at[0])}" y="{fmt(at[1])}"'
            f'{size_attribute} font-style="{item_font_style}">{text}</text>'
        )

    for index, item in enumerate(resolved_angle_labels, start=1):
        center, item_size, box_width, box_height = place_angle_label(
            item,
            index,
            style,
            width,
            height,
            arc_radius=arc_radii[index - 1],
        )
        raw_text = str(item.get("text", ""))
        text = escape(raw_text)
        spoken_as = escape(str(item.get("spoken_as", "")), quote=True)
        item_font_style = escape(
            str(item.get("font_style", infer_font_style(raw_text, style))),
            quote=True,
        )
        svg.append(
            f'    <text data-role="angle-label" data-spoken-as="{spoken_as}" '
            f'x="{fmt(center[0])}" y="{fmt(center[1])}" '
            f'font-size="{fmt(item_size)}" font-style="{item_font_style}" '
            f'text-anchor="middle" '
            f'dominant-baseline="central" data-box-width="{fmt(box_width)}" '
            f'data-box-height="{fmt(box_height)}">{text}</text>'
        )
    svg.append("  </g>")
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a minimal SVG math diagram from JSON."
    )
    parser.add_argument("spec", type=Path, help="UTF-8 JSON specification")
    parser.add_argument("output", nargs="?", type=Path, help="SVG output path")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Validate the specification without writing SVG",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.check_only and args.output is None:
        raise SystemExit("ERROR: output path is required unless --check-only is used")
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8-sig"))
        if not isinstance(spec, dict):
            raise ValueError("top-level JSON value must be an object")
        svg = generate_svg(spec)
        if args.check_only:
            print(f"PASS: {args.spec}")
            return 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
        print(
            f"WROTE: {args.output} | lines={len(spec.get('lines', []))} "
            f"points={len(spec.get('points', []))} "
            f"labels={len(spec.get('labels', []))} "
            f"named_points={len(spec.get('named_points', []))} "
            f"angle_vertices={len(spec.get('angle_vertices', []))} "
            f"angle_labels={len(spec.get('angle_labels', []))} "
            f"right_angles={len(spec.get('right_angles', []))}"
        )
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc


if __name__ == "__main__":
    raise SystemExit(main())
