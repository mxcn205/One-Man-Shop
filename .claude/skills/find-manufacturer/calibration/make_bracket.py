"""Makes bracket.stl, a complex test part: a floating ring, sloped ribs, slots and blind holes. Needs numpy."""
from pathlib import Path

import numpy as np

STEP = 1.25  # keeps the file under 10 MB
axes = [np.arange(lo - 1.37, hi + 1.5, STEP) for lo, hi in ((0, 70), (0, 55), (0, 80))]
X, Y, Z = np.meshgrid(*axes, indexing='ij')


def box(x0, x1, y0, y1, z0, z1, r=0.0):
    q = [np.abs(A - (a + b) / 2) - (b - a) / 2 + r for A, a, b in ((X, x0, x1), (Y, y0, y1), (Z, z0, z1))]
    return np.sqrt(sum(np.maximum(d, 0) ** 2 for d in q)) + np.minimum(np.maximum.reduce(q), 0) - r


def tube(A, B, a, b, r):
    return np.hypot(A - a, B - b) - r


both, cut = np.maximum, lambda a, b: np.maximum(a, -b)
flat = lambda z0, z1: both(z0 - Z, Z - z1)
part = box(0, 70, 0, 8, 0, 80, 2)                                             # wall plate
part = np.minimum(part, box(0, 70, 0, 55, 0, 5, 2))                             # foot
for x in (6, 58):                                                             # sloped side ribs
    part = np.minimum(part, both(box(x, x + 6, 2, 50, 2, 78), (Y - 6) * 0.86 + (Z - 78) * 0.5))
ring = np.hypot(np.hypot(X - 35, Y - 34) - 17, Z - 58) - 5                        # floating ring, needs supports
part = np.minimum(part, ring)
part = np.minimum(part, box(31, 39, 4, 19, 54, 62, 1))                          # arm holding the ring
for x in (20, 50):                                                            # sideways screw holes
    part = cut(part, both(tube(X, Z, x, 70, 2.5), np.abs(Y - 4) - 9))
for x in range(22, 52, 7):                                                    # slots through the wall
    part = cut(part, box(x, x + 3.5, -5, 12, 14, 42, 1.5))
part = np.minimum(part, both(tube(X, Y, 35, 32, 11), both(3 - Z, Z - 24)))         # small post
part = cut(part, both(tube(X, Y, 35, 32, 8), 8 - Z))                             # blind hole in the post
part = both(part, -Z)

# Marching tetrahedra: split each grid cell into six tetrahedra and cut each at the surface.
n = part.shape
ids = np.arange(part.size).reshape(n)
F = part.ravel()
P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
c = {(i, j, k): ids[i:n[0] - 1 + i, j:n[1] - 1 + j, k:n[2] - 1 + k].ravel() for i in (0, 1) for j in (0, 1) for k in (0, 1)}
tris = []
for order in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
    path, at = [(0, 0, 0)], [0, 0, 0]
    for a in order:
        at[a] = 1
        path.append(tuple(at))
    tet = np.stack([c[p] for p in path], 1)
    inside = F[tet] < 0
    count = inside.sum(1)
    tet = np.take_along_axis(tet, np.argsort(~inside, axis=1, kind='stable'), 1)

    def cross(t, i, j):
        lo, hi = np.minimum(t[:, i], t[:, j]), np.maximum(t[:, i], t[:, j])
        w = (F[lo] / (F[lo] - F[hi]))[:, None]
        return P[lo] + w * (P[hi] - P[lo])

    def add(t, a, b, d):
        tri = np.stack([a, b, d], 1)
        normal = np.cross(b - a, d - a)
        wrong = np.einsum('ij,ij->i', normal, P[t[:, 0]] - a) > 0             # normals must point outwards
        tri[wrong] = tri[wrong][:, ::-1]
        tris.append(tri)
    t = tet[count == 1]; add(t, cross(t, 0, 1), cross(t, 0, 2), cross(t, 0, 3))
    t = tet[count == 3][:, ::-1]
    tri = np.stack([cross(t, 0, 1), cross(t, 0, 2), cross(t, 0, 3)], 1)
    wrong = np.einsum('ij,ij->i', np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), P[t[:, 0]] - tri[:, 0]) < 0
    tri[wrong] = tri[wrong][:, ::-1]
    tris.append(tri)
    t = tet[count == 2]
    a, b, d, e = cross(t, 0, 2), cross(t, 0, 3), cross(t, 1, 3), cross(t, 1, 2)
    add(t, a, b, d); add(t, a, d, e)
mesh = np.concatenate(tris).astype('<f4')
mesh[..., 2] = np.where(np.abs(mesh[..., 2]) < 1e-4, 0, mesh[..., 2])
out = np.zeros(len(mesh), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
out['v'] = mesh
path = Path(__file__).with_name('bracket.stl')
path.write_bytes(b'wall bracket test part'.ljust(80) + np.uint32(len(mesh)).tobytes() + out.tobytes())
volume = np.einsum('ij,ij->i', mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() / 6
print(f'{len(mesh)} triangles, {volume / 1000:.1f} cm3, size {np.ptp(mesh.reshape(-1, 3), 0).round(1)}, {path.stat().st_size / 1e6:.1f} MB')
