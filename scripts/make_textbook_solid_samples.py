"""Four fixed convex solids: textbook-style drawing study, not arbitrary mesh support."""
import json
import math
from pathlib import Path
from make_solid_views import model, normal, dot

K = math.sqrt(2) / 4  # 45-degree receding axis, half true length
EYE = (K, -1, K)      # null direction of (x+K*y, z+K*y)
FONT = 12 * 480 * 2.54 / (6.5 * 72)


def scene(kind):
    if kind in ('cuboid', 'pyramid'):
        p, faces = model(dict(kind='cuboid' if kind == 'cuboid' else 'right_rectangular_pyramid',
                             width=4, depth=3, height=3 if kind == 'cuboid' else 3.4))
        labels = ['A', 'B', 'C', 'D', 'A1', 'B1', 'C1', 'D1'] if kind == 'cuboid' else ['A', 'B', 'C', 'D', 'P']
    else:
        p = [(0, 0, 0), (4, 0, 0), (1.4, 3, 0)]
        if kind == 'triangular_prism':
            p += [(x, y, 2.8) for x, y, _ in p[:3]]
            faces = [[0, 2, 1], [3, 4, 5], [0, 1, 4, 3], [1, 2, 5, 4], [2, 0, 3, 5]]
            labels = ['A', 'B', 'C', 'A1', 'B1', 'C1']
        elif kind == 'tetrahedron':
            p[2] = (3, 3, 0)
            p += [(0.8, 0.5, 3.4)]
            faces = [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]]
            labels = ['A', 'B', 'C', 'P']
        else:
            raise ValueError(kind)
    center = tuple(sum(v[i] for v in p)/len(p) for i in range(3))
    for face in faces:
        outward = tuple(p[face[0]][i]-center[i] for i in range(3))
        if dot(normal(p, face), outward) < 0:
            face.reverse()
    return p, faces, labels


def draw(kind):
    p, faces, labels = scene(kind)
    q = [(x+K*y, -z-K*y) for x, y, z in p]
    span = [max(v[i] for v in q)-min(v[i] for v in q) for i in (0, 1)]
    scale = min(330/span[0], 245/span[1])
    mid = [(max(v[i] for v in q)+min(v[i] for v in q))/2 for i in (0, 1)]
    xy = [(240+(x-mid[0])*scale, 177+(y-mid[1])*scale) for x, y in q]
    edges = {}
    for face in faces:
        seen = dot(normal(p, face), EYE) > 1e-9
        for a, b in zip(face, face[1:]+face[:1]):
            edge = tuple(sorted((a, b)))
            edges[edge] = edges.get(edge, False) or seen
    offsets = {
        'cuboid': [(-14, 20), (10, 23), (19, 5), (-19, -7), (-21, -5), (-21, -19), (21, -8), (-9, -20)],
        'pyramid': [(-17, 20), (15, 21), (21, 2), (21, 16), (0, -21)],
        'triangular_prism': [(-16, 17), (14, 17), (17, -5), (-17, -8), (17, -4), (0, -20)],
        'tetrahedron': [(-16, 17), (16, 17), (17, -4), (0, -20)],
    }[kind]
    paths = []
    for (a, b), visible in sorted(edges.items(), key=lambda item: item[1]):
        x1, y1 = xy[a]
        x2, y2 = xy[b]
        length = math.hypot(x2-x1, y2-y1)
        # Fit whole short dashes so both vertices are reached by ink, not a gap.
        count = max(2, round(length/8))
        unit = length/(count*5+(count-1)*3)
        dash = '' if visible else f' stroke-dasharray="{5*unit:.4f} {3*unit:.4f}"'
        paths.append(f'<path d="M{x1:.3f},{y1:.3f} L{x2:.3f},{y2:.3f}" fill="none" stroke="#111" stroke-width="{1.35 if visible else 1.0}" stroke-linecap="butt" stroke-linejoin="round"{dash}/>')
    for (x, y), label, (dx, dy) in zip(xy, labels, offsets):
        content = label[0]
        if len(label) > 1:
            content += f'<tspan font-size="19" baseline-shift="sub" font-style="normal">{label[1:]}</tspan>'
        paths.append(f'<text x="{x+dx:.3f}" y="{y+dy:.3f}" text-anchor="middle" dominant-baseline="central" font-family="Times New Roman" font-style="italic" font-size="{FONT:.4f}">{content}</text>')
    # Closed convex polyhedron, outward faces, and visibility diagnostics.
    assert len(p)-len(edges)+len(faces) == 2
    for face in faces:
        n = normal(p, face)
        a = p[face[0]]
        assert all(dot(n, tuple(v[i]-a[i] for i in range(3))) < 1e-8 for v in p)
    report = {'kind': kind, 'vertices': len(p), 'edges': len(edges), 'faces': len(faces),
              'visible': sum(edges.values()), 'hidden': len(edges)-sum(edges.values()),
              'paper_width_cm': 6.5, 'label_pt': FONT*6.5*72/(480*2.54),
              'projection': 'u=x+sqrt(2)/4*y; v=z+sqrt(2)/4*y',
              'projected_vertices': xy, 'source_vertices': p,
              'edge_visibility': {labels[a]+'-'+labels[b]: visible for (a,b),visible in edges.items()}}
    return '\n'.join(paths), report


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    reports, sheet = [], []
    kinds = [('cuboid', '长方体'), ('pyramid', '四棱锥'), ('triangular_prism', '三棱柱'), ('tetrahedron', '三棱锥')]
    for i, (kind, title) in enumerate(kinds):
        content, report = draw(kind)
        reports.append(report)
        (output/f'{kind}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="960" height="720" viewBox="0 0 480 360"><rect width="480" height="360" fill="white"/>'+content+'</svg>', encoding='utf-8')
        x, y = (i%2)*520+30, (i//2)*435+75
        sheet.append(f'<text x="{x+240}" y="{y+12}" text-anchor="middle" font-family="Microsoft YaHei" font-size="22">{title}</text><g transform="translate({x},{y+40})">{content}</g>')
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="990" viewBox="0 0 1100 990"><rect width="1100" height="990" fill="white"/><text x="550" y="44" text-anchor="middle" font-family="Microsoft YaHei" font-size="27">高中立体几何题图 · 线型与投影试样</text>'+'\n'.join(sheet)+'</svg>'
    (output/'textbook-style.svg').write_text(svg, encoding='utf-8')
    (output/'checks.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    import sys
    main(Path(sys.argv[1]))
