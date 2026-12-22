"""Small solid-modelling kit. Sizes in mm, z is up. Needs numpy.

    from solid import box, cylinder, extrude, bar, save
    part = box(60, 40, 10) - cylinder(5, 20).move(30, 20, -5)
    save(part, folder)

Shapes:  box(x, y, z)   cylinder(radius, height)   extrude([(x, y), ...], height)
         bar((y0, z0), (y1, z1), thickness, width) = rounded strip in side view, running along x
Combine: a + b (join)   a - b (cut)   a & b (overlap)
Place:   .move(x, y, z)   .turn('x', degrees)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

EPS = 1e-5
sys.setrecursionlimit(20000)


class Poly:
    __slots__ = ('v', 'n', 'w')

    def __init__(self, v, n=None, w=None):
        self.v = v
        if n is None:
            n = sum(np.cross(v[i] - v[0], v[i + 1] - v[0]) for i in range(1, len(v) - 1))
            n = n / np.linalg.norm(n)
            w = float(n @ v[0])
        self.n, self.w = n, w

    def flip(self):
        return Poly(self.v[::-1], -self.n, -self.w)


class Node:
    """Binary space partition: the standard way to join and cut solids exactly."""
    def __init__(self, polys):
        self.n = self.front = self.back = None
        self.polys = []
        self.build(polys)

    def split(self, p, on_front, on_back, front, back):
        d = p.v @ self.n - self.w
        side = np.where(d > EPS, 1, np.where(d < -EPS, 2, 0))
        kind = int(np.bitwise_or.reduce(side))
        if kind == 0:
            (on_front if p.n @ self.n > 0 else on_back).append(p)
        elif kind == 1:
            front.append(p)
        elif kind == 2:
            back.append(p)
        else:
            f, b, count = [], [], len(p.v)
            for i in range(count):
                j = (i + 1) % count
                if side[i] != 2:
                    f.append(p.v[i])
                if side[i] != 1:
                    b.append(p.v[i])
                if side[i] | side[j] == 3:
                    cut = p.v[i] + (p.v[j] - p.v[i]) * (d[i] / (d[i] - d[j]))
                    f.append(cut)
                    b.append(cut)
            for part, out in ((f, front), (b, back)):
                if len(part) >= 3:
                    out.append(Poly(np.array(part), p.n, p.w))

    def build(self, polys):
        if not polys:
            return
        if self.n is None:
            self.n, self.w = polys[0].n, polys[0].w
        front, back = [], []
        for p in polys:
            self.split(p, self.polys, self.polys, front, back)
        for name, part in (('front', front), ('back', back)):
            if part:
                if getattr(self, name) is None:
                    setattr(self, name, Node(part))
                else:
                    getattr(self, name).build(part)

    def invert(self):
        self.polys = [p.flip() for p in self.polys]
        self.n, self.w = -self.n, -self.w
        for child in (self.front, self.back):
            if child:
                child.invert()
        self.front, self.back = self.back, self.front

    def clip(self, polys):
        front, back = [], []
        for p in polys:
            self.split(p, front, back, front, back)
        front = self.front.clip(front) if self.front else front
        return front + (self.back.clip(back) if self.back else [])

    def clip_to(self, other):
        self.polys = other.clip(self.polys)
        for child in (self.front, self.back):
            if child:
                child.clip_to(other)

    def all(self):
        return self.polys + sum((c.all() for c in (self.front, self.back) if c), [])


class Solid:
    def __init__(self, polys):
        self.polys = polys

    def __add__(self, other):
        a, b = Node(self.polys), Node(other.polys)
        a.clip_to(b); b.clip_to(a); b.invert(); b.clip_to(a); b.invert()
        a.build(b.all())
        return Solid(a.all())

    def __sub__(self, other):
        a, b = Node(self.polys), Node(other.polys)
        a.invert(); a.clip_to(b); b.clip_to(a); b.invert(); b.clip_to(a); b.invert()
        a.build(b.all()); a.invert()
        return Solid(a.all())

    def __and__(self, other):
        a, b = Node(self.polys), Node(other.polys)
        a.invert(); b.clip_to(a); b.invert(); a.clip_to(b); b.clip_to(a)
        a.build(b.all()); a.invert()
        return Solid(a.all())

    def move(self, x=0, y=0, z=0):
        return Solid([Poly(p.v + np.array([x, y, z], float)) for p in self.polys])

    def turn(self, axis, degrees):
        r = rotation(axis, degrees)
        return Solid([Poly(p.v @ r.T) for p in self.polys])


def rotation(axis, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array({'x': [[1, 0, 0], [0, c, -s], [0, s, c]], 'y': [[c, 0, s], [0, 1, 0], [-s, 0, c]],
                     'z': [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


def triangles_2d(points):
    """Cut any simple outline into triangles (ear clipping)."""
    cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    left, out = list(range(len(points))), []
    while len(left) > 3:
        for k in range(len(left)):
            a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
            A, B, C = points[a], points[b], points[c]
            if cross(A, B, C) <= 1e-12:
                continue
            if any(min(cross(A, B, points[p]), cross(B, C, points[p]), cross(C, A, points[p])) >= 0
                   for p in left if p not in (a, b, c)):
                continue
            out.append((a, b, c))
            left.pop(k)
            break
        else:
            raise ValueError('The outline crosses itself or repeats a point')
    return out + [tuple(left)]


def extrude(points, height):
    pts = [tuple(map(float, p)) for p in points]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
        pts = pts[::-1]
    low, high = np.array([(x, y, 0) for x, y in pts]), np.array([(x, y, height) for x, y in pts], float)
    polys = [Poly(np.array([low[i], low[j], high[j], high[i]])) for i, j in zip(range(len(pts)), [*range(1, len(pts)), 0])]
    for a, b, c in triangles_2d(pts):
        polys += [Poly(np.array([low[c], low[b], low[a]])), Poly(np.array([high[a], high[b], high[c]]))]
    return Solid(polys)


def box(x, y, z):
    return extrude([(0, 0), (x, 0), (x, y), (0, y)], z)


def cylinder(radius, height, sides=48):
    return extrude([(radius * math.cos(2 * math.pi * i / sides), radius * math.sin(2 * math.pi * i / sides))
                    for i in range(sides)], height)


def side(points, width):
    """Extrude a side view, given as (y, z) points, along x."""
    return Solid([Poly(p.v[:, [2, 0, 1]]) for p in extrude(points, width).polys])


def bar(start, end, thickness, width, round_ends=(True, True)):
    a, b = np.array(start, float), np.array(end, float)
    along = (b - a) / np.linalg.norm(b - a)
    across, r = np.array([-along[1], along[0]]), thickness / 2
    points = []
    for centre, facing, rounded in ((b, along, round_ends[1]), (a, -along, round_ends[0])):
        turn = across if facing is along else -across
        angles = np.linspace(90, -90, 7 if rounded else 2)
        points += [centre + r * (math.cos(math.radians(t)) * facing * rounded + math.sin(math.radians(t)) * turn) for t in angles]
    return side(points, width)


def mesh(solid):
    """Turn faces into triangles whose edges all meet, so the file has no gaps."""
    ids, points, faces = {}, [], []

    def point(v):
        cell = tuple(int(round(c * 5000)) for c in v)
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                for dz in (0, -1, 1):
                    i = ids.get((cell[0] + dx, cell[1] + dy, cell[2] + dz))
                    if i is not None and np.abs(points[i] - v).max() < 2e-4:
                        return i
        ids[cell] = len(points)
        points.append(v)
        return ids[cell]

    for p in solid.polys:
        loop = [point(v) for v in p.v]
        loop = [i for k, i in enumerate(loop) if i != loop[k - 1]]
        if len(set(loop)) >= 3:
            faces.append(loop)
    P, tris = np.array(points), []
    for loop in faces:
        full = []
        for a, b in zip(loop, loop[1:] + loop[:1]):
            edge = P[b] - P[a]
            length = np.linalg.norm(edge)
            t = (P - P[a]) @ edge / length
            off = np.linalg.norm(P - P[a] - np.outer(t, edge / length), axis=1)
            on = np.where((off < 2e-4) & (t > 2e-4) & (t < length - 2e-4))[0]
            full += [a, *on[np.argsort(t[on])]]
        if len(full) == 3:
            tris.append(full)
        else:
            centre = len(points)
            points.append(P[full].mean(0))
            tris += [(centre, a, b) for a, b in zip(full, full[1:] + full[:1])]
    return np.array(points)[np.array(tris)]


def write_stl(triangles, path):
    out = np.zeros(len(triangles), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    out['n'] = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    out['v'] = triangles
    Path(path).write_bytes(b'one-man-shop part, mm'.ljust(80) + np.uint32(len(triangles)).tobytes() + out.tobytes())


def for_printing(triangles, spec):
    """Turn the part the way it will sit on the printer, as set by print_turn in the spec."""
    axis, degrees = spec.get('print_turn') or ('x', 0)
    t = triangles @ rotation(axis, degrees).T
    return t - t.reshape(-1, 3).min(0)


def save(solid, folder):
    """Write part.stl (as used) and print.stl (as printed)."""
    folder = Path(folder)
    spec = json.loads((folder / 'spec.json').read_text(encoding='utf-8'))
    t = mesh(solid)
    write_stl(t, folder / 'part.stl')
    write_stl(for_printing(t, spec), folder / 'print.stl')
    print(f'Saved part.stl and print.stl: {len(t)} triangles')
