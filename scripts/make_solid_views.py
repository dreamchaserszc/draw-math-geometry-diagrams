"""Deterministic prototype: cuboid / right rectangular pyramid, not a CAD kernel.
Coordinates: x right, y back, z up. All views share one model and scale.
"""
import json
import math
import sys
from pathlib import Path


def model(spec):
    kind = spec['kind']
    w, d, h = (float(spec[k]) for k in ('width', 'depth', 'height'))
    if not all(math.isfinite(v) and v > 0 for v in (w, d, h)):
        raise ValueError('Dimensions must be finite and positive')
    p = [(0, 0, 0), (w, 0, 0), (w, d, 0), (0, d, 0)]
    if kind == 'cuboid':
        p += [(x, y, h) for x, y, _ in p[:4]]
        faces = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4],
                 [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    elif kind == 'right_rectangular_pyramid':
        p += [(w / 2, d / 2, h)]
        faces = [[0, 3, 2, 1], [0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]
    else:
        raise ValueError('Supported: cuboid, right_rectangular_pyramid only')
    return p, faces


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def normal(p, face):
    a, b, c = [p[i] for i in face[:3]]
    u, v = ([b[i]-a[i] for i in range(3)], [c[i]-a[i] for i in range(3)])
    n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    length = math.sqrt(dot(n, n))
    return tuple(x/length for x in n)


VIEWS = {
    'front': ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    'left': ((0, 1, 0), (0, 0, 1), (-1, 0, 0)),
    'top': ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    'isometric': ((1/math.sqrt(2), 1/math.sqrt(2), 0),
                  (-1/math.sqrt(6), 1/math.sqrt(6), 2/math.sqrt(6)), (1, -1, 1)),
}


def project(p, faces, view):
    right, up, eye = VIEWS[view]
    points = [(dot(v, right), dot(v, up)) for v in p]
    edges = {}
    for face in faces:
        visible = dot(normal(p, face), eye) > 1e-9
        for a, b in zip(face, face[1:]+face[:1]):
            key = tuple(sorted((a, b)))
            edges[key] = edges.get(key, False) or visible
    # Exact coincident projected segments: visible wins. No partial-overlap solver.
    result = {}
    for (a, b), visible in edges.items():
        ends = tuple(sorted(tuple(round(c, 9) for c in points[i]) for i in (a, b)))
        if ends[0] != ends[1]:
            result[ends] = result.get(ends, False) or visible
    return points, result


def render(spec, destination):
    p, faces = model(spec)
    views = {v: project(p, faces, v) for v in VIEWS}
    # Model-derived shared scale; never fit the three orthographic views separately.
    max_extent = max(max(q[i] for q in pts)-min(q[i] for q in pts)
                     for pts, _ in views.values() for i in (0, 1))
    scale = 235 / max_extent
    width, depth, height = (float(spec[k]) for k in ('width', 'depth', 'height'))
    anchors = {'front': (70, 335), 'left': (560, 335), 'top': (70, 465+depth*scale),
               'isometric': (540, 710)}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="850" viewBox="0 0 1000 850">',
             '<rect width="1000" height="850" fill="white"/>',
             '<g font-family="Microsoft YaHei, sans-serif" font-size="28" fill="#111">',
             '<text x="50" y="48">同一模型 · 三视图与立体图（验证示例）</text>',
             '<text x="50" y="90" font-size="20">x 向右，y 向后，z 向上；主视方向为从前向后</text></g>']
    names = {'front': '主视图', 'left': '左视图', 'top': '俯视图', 'isometric': '立体图'}
    report = {'model': spec, 'scale': scale, 'views': {}}
    for view, (pts, edges) in views.items():
        ax, ay = anchors[view]
        if view == 'isometric':
            ax -= min(x for x, _ in pts)*scale
            ay = 750 + min(y for _, y in pts)*scale
        parts.append(f'<text x="{anchors[view][0]}" y="{150 if view in ("front", "left") else 425}" font-family="Microsoft YaHei" font-size="28">{names[view]}</text>')
        for (a, b), visible in sorted(edges.items(), key=lambda item: item[1]):
            if not visible and not spec.get('show_hidden', True):
                continue
            dash = '' if visible else ' stroke-dasharray="8 6"'
            parts.append(f'<line x1="{ax+a[0]*scale:.3f}" y1="{ay-a[1]*scale:.3f}" x2="{ax+b[0]*scale:.3f}" y2="{ay-b[1]*scale:.3f}" stroke="#111" stroke-width="2.4"{dash}/>')
        report['views'][view] = {
            'extent': [max(q[i] for q in pts)-min(q[i] for q in pts) for i in (0, 1)],
            'visible_segments': sum(edges.values()), 'hidden_segments': len(edges)-sum(edges.values())}
    parts.append('<text x="50" y="810" font-family="Microsoft YaHei" font-size="20">教学验证页；三视图为正投影，虚线表示被遮挡的棱。整页建议宽 18 cm。</text></svg>')
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    destination.with_suffix('.checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python make_solid_views.py spec.json output.svg')
    render(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')), sys.argv[2])
