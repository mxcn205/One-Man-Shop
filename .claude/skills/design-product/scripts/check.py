"""Check a finished part against its spec by measuring the file itself. Needs numpy, Pillow and Bambu Studio.

  python3 check.py --new FOLDER    create a blank spec.json
  python3 check.py FOLDER          measure, slice, draw views.png and save report.json
  python3 check.py FOLDER --quick  skip slicing while still shaping the part (never counts as a pass)
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

SKILL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL / 'scripts'), str(SKILL.parent / 'find-manufacturer' / 'scripts')]
from solid import for_printing, rotation  # noqa: E402

BED = 250  # mm, slightly inside a 256 mm printer
BLANK = {
    'name': '', 'material': 'PLA', 'units_per_order': 1,
    'references': [{'name': '', 'url': '', 'evidence': '', 'take': '', 'avoid': ''}],
    'different_because': '', 'gap_addressed': '', 'print_turn': ['x', 0],
    'max_size': [None, None, None], 'max_grams': None, 'max_hours': None, 'supports_allowed': False,
    'measure': [], 'fits': [], 'assumptions': []}


class DesignError(ValueError):
    pass


def fingerprint(folder):
    h = hashlib.sha256()
    for name in ('spec.json', 'part.stl', 'print.stl'):
        path = Path(folder) / name
        if not path.is_file():
            raise DesignError(f'{path} is missing')
        h.update(path.read_bytes())
    return h.hexdigest()


def approved(folder):
    """Return the spec, but only if the full check passed on exactly these files."""
    folder = Path(folder)
    path = folder / 'report.json'
    report = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if not report.get('passed'):
        raise DesignError('This design has not passed its check. Run check.py first')
    if report['fingerprint'] != fingerprint(folder):
        raise DesignError('The design changed after its last check. Run check.py again')
    return json.loads((folder / 'spec.json').read_text(encoding='utf-8'))


def read_stl(path):
    data = Path(path).read_bytes()
    count = int.from_bytes(data[80:84], 'little')
    if len(data) != 84 + 50 * count or not count:
        raise DesignError(f'{path} is not a binary STL file')
    return np.frombuffer(data, [('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')], count, 84)['v'].astype(float)


def volume(t):
    return np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6


def centre_of_mass(t):
    each = np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    return (each[:, None] * t.sum(1) / 4).sum(0) / each.sum()


def closed_and_pieces(t):
    """Every edge must be shared by exactly two triangles facing the same way."""
    _, ids = np.unique(np.round(t.reshape(-1, 3), 3), axis=0, return_inverse=True)
    f = ids.reshape(-1, 3)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    key = lambda e: np.sort(e[:, 0].astype(np.int64) * (ids.max() + 1) + e[:, 1])
    closed = np.array_equal(key(edges), key(edges[:, ::-1]))
    parent = list(range(ids.max() + 1))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b in edges:
        parent[root(a)] = root(b)
    return closed, len({root(i) for i in np.unique(f)})


def crossings(t, origin, direction):
    a, e1, e2 = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    h = np.cross(direction, e2)
    det = np.einsum('ij,ij->i', e1, h)
    ok = np.abs(det) > 1e-10
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = origin - a
    u = inv * np.einsum('ij,ij->i', s, h)
    q = np.cross(s, e1)
    v = inv * (q @ direction)
    dist = inv * np.einsum('ij,ij->i', e2, q)
    hit = np.sort(dist[ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)])
    return hit[np.r_[True, np.diff(hit) > 1e-4]] if len(hit) else hit


ODD = np.array([0.5377, 0.2919, 0.7912]) / np.linalg.norm([0.5377, 0.2919, 0.7912])  # avoids running along faces


def inside(t, points):
    points = np.asarray(points, float)
    corners = t.reshape(-1, 3)
    near = ((points >= corners.min(0)) & (points <= corners.max(0))).all(1)  # the rest cannot be inside
    if not near.all():
        near[near] = inside(t, points[near]) if near.any() else False
        return near
    a, e1, e2 = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    h = np.cross(ODD, e2)
    det = np.einsum('ij,ij->i', e1, h)
    ok = np.abs(det) > 1e-10
    a, e1, e2, h, inv = a[ok], e1[ok], e2[ok], h[ok], 1 / det[ok]
    out = []
    for i in range(0, len(points), 200):
        s = points[i:i + 200, None] - a
        u = (s * h).sum(2) * inv
        q = np.cross(s, e1)
        v, dist = q @ ODD * inv, (q * e2).sum(2) * inv
        out.append(((u >= 0) & (v >= 0) & (u + v <= 1) & (dist > 0)).sum(1) % 2 == 1)
    return np.concatenate(out)


def measure(t, point, direction):
    """Is this point solid or empty, and how far does that continue along the line, both ways?"""
    point, d = np.array(point, float), np.array(direction, float)
    d = d / np.linalg.norm(d)
    hits = crossings(t, point, d)
    ahead, behind = hits[hits > 0], hits[hits <= 0]
    length = (ahead[0] - behind[-1]) if len(ahead) and len(behind) else math.inf
    return ('solid' if inside(t, [point])[0] else 'empty'), float(length)


def item_points(item, shift=(0, 0, 0), step=2.0):
    """Points filling an item, such as a card case, standing at `at` and leaning back by `tilt` degrees."""
    w, d, h = item['size']
    axes = [np.linspace(lo + 0.05, hi - 0.05, max(2, int((hi - lo) / step) + 1)) for lo, hi in ((-w / 2, w / 2), (-d, 0), (0, h))]
    p = np.stack(np.meshgrid(*axes, indexing='ij'), -1).reshape(-1, 3)
    return (p + np.array(shift)) @ rotation('x', -item.get('tilt', 0)).T + np.array(item['at'])


def tip_angles(t, item=None):
    """Degrees the part can lean forward or backward before it falls, with the item on it."""
    grams, com = volume(t) / 1000 * 1.24, centre_of_mass(t)
    if item:
        w, d, h = item['size']
        load = np.array([0, -d / 2, h / 2]) @ rotation('x', -item.get('tilt', 0)).T + np.array(item['at'])
        com = (com * grams + load * item['grams']) / (grams + item['grams'])
    base = t.reshape(-1, 3)
    base = base[base[:, 2] < base[:, 2].min() + 0.05]
    lean = lambda reach: math.degrees(math.atan2(reach, com[2] - base[0, 2]))
    return {'forward': lean(com[1] - base[:, 1].min()), 'backward': lean(base[:, 1].max() - com[1]),
            'sideways': min(lean(com[0] - base[:, 0].min()), lean(base[:, 0].max() - com[0]))}


def slice_part(path, material, keep):
    from estimate import slice_order
    each, _ = slice_order(path, 1, True, material, keep)
    return each


def check(folder, quick=False, slicer=slice_part):
    folder = Path(folder)
    before = fingerprint(folder)
    spec = json.loads((folder / 'spec.json').read_text(encoding='utf-8'))
    t, printed = read_stl(folder / 'part.stl'), read_stl(folder / 'print.stl')
    rows = []
    add = lambda name, ok, want, got: rows.append({'check': name, 'ok': bool(ok), 'wanted': want, 'measured': got})

    refs = [r for r in spec['references'] if r.get('url') and r.get('evidence') and r.get('take')]
    add('References with evidence', len(refs) >= 3, 'at least 3', str(len(refs)))
    add('Says how it differs', len(spec['different_because']) > 20, 'filled in', 'yes' if spec['different_because'] else 'no')
    for part, name in ((t, 'part.stl'), (printed, 'print.stl')):
        closed, pieces = closed_and_pieces(part)
        add(f'{name} is closed', closed, 'no gaps', 'closed' if closed else 'has gaps')
        add(f'{name} is one piece', pieces == 1, '1', str(pieces))
    same = printed.shape == t.shape and np.abs(for_printing(t, spec) - printed).max() < 0.01
    add('Print file matches the part', same, 'same shape', 'same' if same else 'different')
    size = np.ptp(t.reshape(-1, 3), axis=0)
    for axis, limit, got in zip('xyz', spec['max_size'], size):
        add(f'Size {axis}', limit is not None and got <= limit + 0.01, f'up to {limit} mm', f'{got:.1f} mm')
    add('Fits a 256 mm printer', np.ptp(printed.reshape(-1, 3), axis=0).max() <= BED, f'up to {BED} mm', f'{np.ptp(printed.reshape(-1, 3), axis=0).max():.0f} mm')

    if not spec['measure']:
        add('Has key dimensions to measure', False, 'at least 1', '0')
    for m in spec['measure']:
        kind, length = measure(t, m['at'], m['along'])
        ok = kind == m['is'] and (m.get('min', 0) - 0.01 <= length <= m.get('max', math.inf) + 0.01)
        add(m['name'], ok, f'{m["is"]}, {m.get("min", 0)} to {m.get("max", "any")} mm', f'{kind}, {length:.2f} mm')
    for item in spec['fits']:
        clash = inside(t, item_points(item)).sum()
        add(f'{item["name"]} fits', clash == 0, 'no overlap', f'{clash} overlapping points')
        for word, shift in (('down', (0, 0, -0.6)), ('back', (0, 0.6, 0))):
            touching = inside(t, item_points(item, shift)).any()
            add(f'{item["name"]} rests {word}', touching, 'touching within 0.6 mm', 'touching' if touching else 'not supported')
        if item.get('min_tip_angle'):
            angles = tip_angles(t, item)
            way = min(angles, key=angles.get)
            add(f'{item["name"]} stays upright', angles[way] >= item['min_tip_angle'], f'at least {item["min_tip_angle"]} degrees',
                f'{angles[way]:.1f} degrees ({way})')

    if quick:
        add('Sliced', False, 'full check', 'skipped')
    else:
        s = slicer(folder / 'print.stl', spec['material'], folder / 'print.3mf')
        add('Weight', spec['max_grams'] and s['grams'] <= spec['max_grams'], f'up to {spec["max_grams"]} g', f'{s["grams"]:.1f} g')
        add('Print time', spec['max_hours'] and s['hours'] <= spec['max_hours'], f'up to {spec["max_hours"]} h', f'{s["hours"]:.2f} h')
        add('Supports', spec['supports_allowed'] or not s.get('supports'), 'allowed' if spec['supports_allowed'] else 'none',
            'needed' if s.get('supports') else 'none')
    if fingerprint(folder) != before:
        raise DesignError('A design file changed during the check. Run it again')
    return {'passed': all(r['ok'] for r in rows), 'fingerprint': before, 'checks': rows}


def draw(t, items, path):
    """Shaded front, side, back and top-corner views, with each item shown see-through in turn."""
    from PIL import Image, ImageDraw
    size, tiles = 520, []
    scene = [(t, np.array([70, 130, 190]))]
    if items:
        w, d, h = items[0]['size']
        c = np.array([[x, y, z] for x in (-w / 2, w / 2) for y in (-d, 0) for z in (0, h)])
        c = c @ rotation('x', -items[0].get('tilt', 0)).T + np.array(items[0]['at'])
        quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        scene.append((np.array([c[[q[0], q[i], q[i + 1]]] for q in quads for i in (1, 2)]), np.array([240, 170, 60])))
    everything = np.concatenate([s[0].reshape(-1, 3) for s in scene])
    middle, reach = (everything.min(0) + everything.max(0)) / 2, np.linalg.norm(np.ptp(everything, axis=0))
    for title, turn, lift, with_item in (('Front, from above', 25, 35, False), ('Side', 90, 0, False), ('Back', 205, 25, False),
                                         ('In use', 25, 25, True)):
        a, b = math.radians(turn), math.radians(lift)
        look = np.array([math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), -math.sin(b)])
        right = np.array([math.cos(a), -math.sin(a), 0])
        up = np.cross(right, look)
        shown = scene if with_item else scene[:1]
        pts = np.concatenate([s[0].reshape(-1, 3) for s in shown])
        middle, reach = (pts.min(0) + pts.max(0)) / 2, np.linalg.norm(np.ptp(pts, axis=0))
        image, scale = np.full((size, size, 3), 250.0), size * 0.92 / reach
        for solid_layer, (tri, colour) in enumerate(shown):
            depth, layer = np.full((size, size), np.inf), np.zeros((size, size, 3))
            for corner in tri - middle:
                n = np.cross(corner[1] - corner[0], corner[2] - corner[0])
                if np.linalg.norm(n) < 1e-9:
                    continue
                light = 0.45 + 0.55 * abs(n @ np.array([0.35, -0.55, 0.76])) / np.linalg.norm(n)
                x, y, z = corner @ right * scale + size / 2, size / 2 - corner @ up * scale, corner @ look
                x0, x1, y0, y1 = max(0, int(x.min())), min(size, int(x.max()) + 2), max(0, int(y.min())), min(size, int(y.max()) + 2)
                area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
                if abs(area) < 1e-9 or x0 >= x1 or y0 >= y1:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
                u = ((gx - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (gy - y[0])) / area
                v = ((x[1] - x[0]) * (gy - y[0]) - (gx - x[0]) * (y[1] - y[0])) / area
                far = z[0] + u * (z[1] - z[0]) + v * (z[2] - z[0])
                seen = (u >= 0) & (v >= 0) & (u + v <= 1) & (far < depth[y0:y1, x0:x1])
                depth[y0:y1, x0:x1][seen] = far[seen]
                layer[y0:y1, x0:x1][seen] = colour * light
            hit = np.isfinite(depth)
            image[hit] = image[hit] * 0.5 + layer[hit] * 0.5 if solid_layer else layer[hit]
        tile = Image.fromarray(image.astype('uint8'))
        ImageDraw.Draw(tile).text((10, 10), title, fill=(30, 30, 30))
        tiles.append(tile)
    sheet = Image.new('RGB', (size * 2, size * 2))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i % 2 * size, i // 2 * size))
    sheet.save(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folder', type=Path)
    p.add_argument('--new', action='store_true')
    p.add_argument('--quick', action='store_true')
    a = p.parse_args()
    try:
        if a.new:
            if (a.folder / 'spec.json').exists():
                raise DesignError(f'{a.folder} already has a spec.json, so nothing was changed')
            a.folder.mkdir(parents=True, exist_ok=True)
            (a.folder / 'spec.json').write_text(json.dumps(BLANK, indent=2) + '\n', encoding='utf-8')
            print(f'Created {a.folder / "spec.json"}')
            return
        report = check(a.folder, a.quick)
        (a.folder / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        draw(read_stl(a.folder / 'part.stl'), json.loads((a.folder / 'spec.json').read_text())['fits'], a.folder / 'views.png')
        print('| Check | Wanted | Measured | |\n|---|---|---|---|')
        for r in report['checks']:
            print(f'| {r["check"]} | {r["wanted"]} | {r["measured"]} | {"ok" if r["ok"] else "**FAIL**"} |')
        print(f'\n{"PASSED" if report["passed"] else "NOT PASSED"}. Now look at {a.folder / "views.png"}')
        sys.exit(0 if report['passed'] else 1)
    except (ValueError, KeyError) as e:
        sys.exit(f'Error: {type(e).__name__}: {e}')


if __name__ == '__main__':
    main()
