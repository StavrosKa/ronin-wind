"""Geometry helpers for the outfit: lofts, shells cut from the body, weight transfer, solidify."""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix, kdtree, noise
from common import *

P = 'mixamorig:'
TAU = 2 * math.pi
CUSTOM = ('Katana', 'Saya', 'Strip', 'Sash', 'Waki')


class BodyData:
    def __init__(self, body):
        self.obj = body
        me = body.data
        self.V = np.array([v.co[:] for v in me.vertices])
        self.N = np.array([v.normal[:] for v in me.vertices])
        self.names = [g.name for g in body.vertex_groups]
        W = np.zeros((len(me.vertices), len(self.names)), np.float32)
        for v in me.vertices:
            for g in v.groups:
                W[v.index, g.group] = g.weight
        W /= np.maximum(W.sum(1, keepdims=True), 1e-6)
        self.W = W
        self.kd = kdtree.KDTree(len(me.vertices))
        for i, v in enumerate(self.V):
            self.kd.insert(v, i)
        self.kd.balance()

    # -------- measurements (T pose)
    def ring(self, z, sel=None, center=None, nb=64, half=0.008, margin=0.0, smooth=2):
        """Radial profile of the body slice at height z: (centre, r[nb]) with theta=0 along +X, front is -Y."""
        V = self.V
        m = np.abs(V[:, 2] - z) < half
        if sel is not None:
            m &= sel
        S = V[m][:, :2]
        c = np.array(center) if center is not None else S.mean(0)
        d = S - c
        ang = (np.arctan2(d[:, 1], d[:, 0]) % TAU) / TAU * nb
        rad = np.linalg.norm(d, axis=1)
        r = np.zeros(nb)
        for k, a in zip(rad, ang.astype(int) % nb):
            r[a] = max(r[a], k)
        # fill gaps by circular interpolation
        good = np.where(r > 0)[0]
        if len(good) < nb:
            idx = np.arange(nb)
            r = np.interp(idx, np.concatenate([good - nb, good, good + nb]), np.tile(r[good], 3))
        for _ in range(smooth):
            r = (np.roll(r, 1) + 2 * r + np.roll(r, -1)) / 4
        return Vector((c[0], c[1])), r + margin

    def arm_axis(self, x, sx):
        V = self.V
        m = (np.abs(V[:, 0] - x) < 0.006) & (V[:, 2] > 1.2) & (V[:, 0] * sx > 0)
        S = V[m]
        c = S[:, 1:].mean(0)
        r = np.linalg.norm(S[:, 1:] - c, axis=1).max()
        return Vector((x, c[0], c[1])), r


def interp_ring(r, t):
    """r sampled on nb bins, t in turns."""
    nb = len(r)
    f = (t % 1.0) * nb
    i = int(f) % nb
    a = f - int(f)
    return r[i] * (1 - a) + r[(i + 1) % nb] * a


def grid(bm, rows, closed_u=False, uv=None, uvl=None):
    """rows: list of lists of Vector (same length). Returns faces."""
    vs = [[bm.verts.new(p) for p in row] for row in rows]
    faces = []
    n = len(rows[0])
    for j in range(len(rows) - 1):
        for i in range(n if closed_u else n - 1):
            i2 = (i + 1) % n
            f = bm.faces.new((vs[j][i], vs[j][i2], vs[j + 1][i2], vs[j + 1][i]))
            faces.append(f)
            if uvl is not None:
                U = uv if uv else (1.0, 1.0)
                for loop, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                    loop[uvl].uv = (a / (n if closed_u else n - 1) * U[0], b / (len(rows) - 1) * U[1])
    return vs, faces


def new_bm():
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UVMap')
    return bm, uvl


def add_box(bm, m, size, uvl=None):
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=m @ Matrix.Diagonal((*size, 1)))
    if uvl is not None:
        for v in r['verts']:
            for l in v.link_loops:
                l[uvl].uv = (v.co.x * 3, v.co.z * 3)
    return r['verts']


def add_tube(bm, pts, radius, seg=8, uvl=None, cap=True):
    """Sweep a circle along pts."""
    rows = []
    prev_n = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev_n is None:
            a = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            prev_n = (a - t * a.dot(t)).normalized()
        n = (prev_n - t * prev_n.dot(t)).normalized()
        prev_n = n
        b = t.cross(n)
        rr = radius(i / max(len(pts) - 1, 1)) if callable(radius) else radius
        rows.append([p + (n * math.cos(TAU * k / seg) + b * math.sin(TAU * k / seg)) * rr for k in range(seg)])
    vs, faces = grid(bm, rows, closed_u=True, uvl=uvl, uv=(1, len(pts) / 4))
    if cap:
        bm.faces.new(vs[0][::-1]); bm.faces.new(vs[-1])
    return vs


def solidify(o, t, offset=-1.0, rim=True):
    m = o.modifiers.new('solid', 'SOLIDIFY')
    m.thickness = t; m.offset = offset; m.use_rim = rim; m.use_even_offset = False
    bake_modifiers(o)


def shell(bd, mask, offset, name, relax=0):
    """Copy the body faces whose verts are all in mask, pushed along normals by offset(p, n) metres.
    The copy keeps the body's skin weights vertex-for-vertex."""
    me = bd.obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    src = bm.verts.layers.int.new('src')
    for v in bm.verts:
        v[src] = v.index
    dead = [f for f in bm.faces if not all(mask[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=dead, context='FACES_ONLY')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    rows = []
    for v in bm.verts:
        i = v[src]
        p = Vector(bd.V[i]); n = Vector(bd.N[i])
        v.co = p + n * offset(p, n)
        rows.append(bd.W[i])
    for _ in range(relax):  # cloth does not show every muscle
        bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary], factor=0.6,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    o = mesh_obj(name, bm)
    o.data.materials.clear()
    weights_from_rows(o, bd, np.array(rows))
    return o


def weights_from_rows(o, bd, rows, limit=4):
    o.vertex_groups.clear()
    groups = {}
    for vi, row in enumerate(rows):
        top = np.argsort(row)[::-1][:limit]
        w = row[top]
        s = w.sum()
        if s <= 0:
            continue
        for gi, wi in zip(top, w / s):
            if wi < 0.01:
                continue
            nm = bd.names[gi]
            if nm not in groups:
                groups[nm] = o.vertex_groups.new(name=nm)
            groups[nm].add([vi], float(wi), 'REPLACE')


def transfer_weights(o, bd, k=8, allowed=None, power=2.0, blend=None):
    """Weights from the k nearest body verts (inverse-distance), optionally restricted to bone names."""
    mask = None
    if allowed:
        mask = np.array([any(n == P + a or n == a for a in allowed) for n in bd.names], np.float32)
    rows = []
    mw = o.matrix_world
    for v in o.data.vertices:
        p = mw @ v.co
        hits = bd.kd.find_n(p, k)
        acc = np.zeros(len(bd.names), np.float32)
        for (co, i, d) in hits:
            acc += bd.W[i] / (d + 0.004) ** power
        if mask is not None:
            acc *= mask
        if blend:
            acc = blend(p, acc / max(acc.sum(), 1e-9), bd)
        rows.append(acc)
    weights_from_rows(o, bd, np.array(rows))


def rigid(o, bone_weights):
    """bone_weights: {bone: w} applied to every vertex (or callable(p)->dict)."""
    o.vertex_groups.clear()
    groups = {}
    for v in o.data.vertices:
        bw = bone_weights(o.matrix_world @ v.co) if callable(bone_weights) else bone_weights
        s = sum(bw.values())
        for b, w in bw.items():
            if w <= 0:
                continue
            nm = b if (b.startswith(P) or b.startswith(CUSTOM)) else P + b
            if nm not in groups:
                groups[nm] = o.vertex_groups.get(nm) or o.vertex_groups.new(name=nm)
            groups[nm].add([v.index], w / s, 'REPLACE')


def attach(o, rig, mat=None):
    o.parent = rig
    m = o.modifiers.new('Armature', 'ARMATURE')
    m.object = rig
    if mat:
        o.data.materials.clear()
        o.data.materials.append(mat)
    smooth(o)
    return o


def jitter(o, amp, scale=8.0, seed=0, axis=None):
    """Organic dents: displace verts along their normals with 3D noise."""
    me = o.data
    off = Vector((seed * 7.1, seed * 3.3, seed * 1.7))
    for v in me.vertices:
        n = noise.noise(v.co * scale + off)
        v.co += (axis or v.normal) * (n * amp)


def get_mat(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)
