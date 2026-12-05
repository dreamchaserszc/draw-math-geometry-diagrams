"""Two teacher demonstration plates, reusing the approved drawing study."""
import json
import sys
from pathlib import Path
from make_textbook_solid_samples import scene, draw
from make_solid_views import project


def create(kind, output):
    vertices, faces, labels = scene(kind)
    solid, solid_report = draw(kind)
    title = {'cuboid': '长方体', 'pyramid': '四棱锥'}[kind]
    scale = 60
    anchors = {'front': (110, 345), 'left': (640, 345), 'top': (110, 695)}
    names = {'front': '主视图', 'left': '左视图', 'top': '俯视图'}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="850" viewBox="0 0 1000 850">',
             '<rect width="1000" height="850" fill="white"/>',
             f'<text x="500" y="46" text-anchor="middle" font-family="Microsoft YaHei" font-size="27">{title} · 立体图与三视图</text>']
    report = {'kind': kind, 'orthographic_scale': scale, 'views': {}, 'solid': solid_report}
    for name, (ax, ay) in anchors.items():
        points, edges = project(vertices, faces, name)
        parts.append(f'<text x="{ax}" y="{110 if name != "top" else 465}" font-family="Microsoft YaHei" font-size="23">{names[name]}</text>')
        for (a, b), visible in sorted(edges.items(), key=lambda pair: pair[1]):
            dash = '' if visible else ' stroke-dasharray="5 3"'
            parts.append(f'<path d="M{ax+a[0]*scale:.3f},{ay-a[1]*scale:.3f} L{ax+b[0]*scale:.3f},{ay-b[1]*scale:.3f}" fill="none" stroke="#111" stroke-width="{1.35 if visible else 1}" stroke-linecap="butt"{dash}/>')
        report['views'][name] = {'extent': [max(q[i] for q in points)-min(q[i] for q in points) for i in (0, 1)],
                                 'visible': sum(edges.values()), 'hidden': len(edges)-sum(edges.values()),
                                 'anchor': [ax, ay]}
    parts += ['<text x="620" y="465" font-family="Microsoft YaHei" font-size="23">立体图</text>',
              '<g transform="translate(530,470)">'+solid+'</g>',
              '<text x="110" y="806" font-family="Microsoft YaHei" font-size="19">以 AB 所在的前侧为正面；三视图采用同一比例。</text>', '</svg>']
    expected = {'front': [4, 3 if kind == 'cuboid' else 3.4],
                'left': [3, 3 if kind == 'cuboid' else 3.4], 'top': [4, 3]}
    for name, extent in expected.items():
        assert report['views'][name]['extent'] == extent
        assert report['views'][name]['hidden'] == 0
        assert report['views'][name]['visible'] == (4 if kind == 'cuboid' else 8 if name == 'top' else 3)
    assert anchors['front'][0] == anchors['top'][0]
    assert anchors['front'][1] == anchors['left'][1]
    report['checks'] = 'PASS: extents, scale, alignment, coincident edges, visibility'
    output.mkdir(parents=True, exist_ok=True)
    (output/f'{kind}.svg').write_text('\n'.join(parts), encoding='utf-8')
    (output/f'{kind}.checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    for kind in ('cuboid', 'pyramid'):
        create(kind, Path(sys.argv[1]))
