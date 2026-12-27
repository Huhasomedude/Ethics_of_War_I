"""Small signed-distance sculpting kit in numpy (no third-party dependencies).

Primitives return distances for an (N,3) float32 array. Combine with smin / ssub,
then mesh with `surface_nets`.
"""
import numpy as np


def V(*a):
    return np.array(a, np.float32)


def capsule(a, b, r0, r1=None):
    """Tapered capsule from a (radius r0) to b (radius r1)."""
    a, b = V(*a), V(*b)
    r1 = r0 if r1 is None else r1
    ab = b - a

    def f(p):
        t = np.clip((p - a) @ ab / max(float(ab @ ab), 1e-12), 0, 1)
        return np.linalg.norm(p - a - t[:, None] * ab, axis=1) - (r0 + (r1 - r0) * t)
    return f


def chain(points, radii, k=0.004):
    parts = [capsule(points[i], points[i + 1], radii[i], radii[i + 1]) for i in range(len(points) - 1)]
    return union(parts, k)


def rot(rx=0.0, ry=0.0, rz=0.0):
    cx, cy, cz = np.cos(np.radians([rx, ry, rz]))
    sx, sy, sz = np.sin(np.radians([rx, ry, rz]))
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], np.float32)
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], np.float32)
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], np.float32)
    return Z @ Y @ X


def ellipsoid(c, r, R=None):
    c, r = V(*c), V(*r)

    def f(p):
        q = p - c
        if R is not None:
            q = q @ R
        k0 = np.linalg.norm(q / r, axis=1)
        k1 = np.linalg.norm(q / (r * r), axis=1)
        return k0 * (k0 - 1) / np.maximum(k1, 1e-9)
    return f


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def ssub(a, b, k):
    """Smoothly remove b from a."""
    return -smin(-a, b, k)


def union(fs, k=0.0):
    def f(p):
        d = fs[0](p)
        for g in fs[1:]:
            d = smin(d, g(p), k)
        return d
    return f


def blend(base, adds=(), subs=()):
    """base, then [(prim, k)] added and [(prim, k)] carved, in order."""
    def f(p):
        d = base(p)
        for g, k in adds:
            d = smin(d, g(p), k)
        for g, k in subs:
            d = ssub(d, g(p), k)
        return d
    return f


def _hash(i, j, k, seed):
    n = (i * 374761393 + j * 668265263 + k * 1440662683 + seed * 1274126177) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1103515245) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def noise(p, scale, seed=0):
    """Value noise in 0..1; `scale` is features per metre."""
    q = p.astype(np.float64) * scale
    i = np.floor(q).astype(np.int64)
    t = (q - i).astype(np.float32)
    t = t * t * (3 - 2 * t)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (t[:, 0] if dx else 1 - t[:, 0]) * (t[:, 1] if dy else 1 - t[:, 1]) * (t[:, 2] if dz else 1 - t[:, 2])
                out = out + w * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm(p, scale, seed=0, octaves=4):
    total, amp, norm = 0, 1.0, 0.0
    for o in range(octaves):
        total = total + amp * noise(p, scale * 2 ** o, seed + o)
        norm += amp
        amp *= 0.55
    return total / norm


def polyline_distance(p, pts):
    return np.min(np.stack([capsule(pts[i], pts[i + 1], 0)(p) for i in range(len(pts) - 1)]), axis=0)


def surface_nets(f, lo, hi, h):
    """Mesh the zero level of f inside [lo, hi] with voxel size h. Returns verts, quads."""
    axes = [np.arange(lo[i], hi[i] + h, h, dtype=np.float32) for i in range(3)]
    shape = tuple(len(a) for a in axes)
    F = np.empty(shape, np.float32)
    Y, Z = np.meshgrid(axes[1], axes[2], indexing="ij")
    Y, Z = Y.ravel(), Z.ravel()
    for i in range(0, shape[0], 8):
        xs = axes[0][i:i + 8]
        p = np.stack([np.repeat(xs, len(Y)), np.tile(Y, len(xs)), np.tile(Z, len(xs))], 1)
        F[i:i + len(xs)] = f(p).reshape(len(xs), shape[1], shape[2])
    # keep the volume closed
    for ax in range(3):
        for edge in (0, -1):
            sl = [slice(None)] * 3
            sl[ax] = edge
            F[tuple(sl)] = np.maximum(F[tuple(sl)], h * 0.5)
    inside = F < 0
    cells = tuple(s - 1 for s in shape)
    acc = np.zeros((int(np.prod(cells)), 3))
    cnt = np.zeros(int(np.prod(cells)))
    quads = []
    for ax in range(3):
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[ax], b[ax] = slice(0, -1), slice(1, None)
        cross = inside[tuple(a)] != inside[tuple(b)]
        idx = np.argwhere(cross)
        v0 = F[tuple(a)][cross]
        v1 = F[tuple(b)][cross]
        t = v0 / (v0 - v1)
        pt = np.stack([axes[i][idx[:, i]] for i in range(3)], 1).astype(np.float64)
        pt[:, ax] += t * h
        u, w = (ax + 1) % 3, (ax + 2) % 3
        ring = []
        ok = (idx[:, u] > 0) & (idx[:, w] > 0) & (idx[:, u] < cells[u]) & (idx[:, w] < cells[w])
        idx, pt, first_inside = idx[ok], pt[ok], inside[tuple(a)][cross][ok]
        for du, dw in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            c = idx.copy()
            c[:, u] += du
            c[:, w] += dw
            flat = np.ravel_multi_index(c.T, cells)
            np.add.at(acc, flat, pt)
            np.add.at(cnt, flat, 1)
            ring.append(flat)
        q = np.stack(ring, 1)
        q[~first_inside] = q[~first_inside][:, ::-1]
        quads.append(q)
    quads = np.concatenate(quads)
    used, inv = np.unique(quads, return_inverse=True)
    verts = (acc[used] / cnt[used][:, None]).astype(np.float32)
    return verts, inv.reshape(-1, 4)
