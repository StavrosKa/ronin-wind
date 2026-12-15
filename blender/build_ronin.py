"""Build a detailed 3D ronin (kimono, hakama, armour, kasa, katana, saya, cape) and export GLB.

Run:  blender -b -P blender/build_ronin.py
Outputs: web/public/models/ronin.glb and workbench preview renders in renders/ (git-ignored).
Figure faces -Y in Blender (= +Z toward the default web camera). Tested with Blender 5.3.

Rig for the web side: empties ShoulderR > ElbowR > WristR > Katana are pivots at the joints;
the cape is one mesh the web code deforms with a spring chain.
"""
import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLB_PATH = os.path.join(ROOT, "web", "public", "models", "ronin.glb")
RENDER_DIR = os.path.join(ROOT, "renders")
random.seed(5)
V = Vector

PALETTE = {"paper": "#EFE3C8", "cream": "#F7F0DC", "ink": "#2B2118", "rust": "#B4532A", "teal": "#2F5D5A"}


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c) + (1.0,)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
MATS = {}
for n, h in PALETTE.items():
    m = bpy.data.materials.new(n)
    m.diffuse_color = lin(h)
    MATS[n] = m


# ------------------------------------------------------------------ geometry
def smoothstep_interp(pts, samples):
    """Catmull-Rom through control values (Vector or float lists) -> samples per segment."""
    out = []
    n = len(pts)
    for i in range(n - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n - 1)]
        for s in range(samples):
            t = s / samples
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1] * 1.0)
    return out


def loft(ctrl, sides=16, samples=4, cap=(True, True), pleat=None, fixed_frame=None):
    """Tube along a path. ctrl = [(center, rx, ry), ...]; rx runs along world X-ish, ry across it."""
    cs = smoothstep_interp([V(c) for c, _, _ in ctrl], samples)
    rxs = smoothstep_interp([float(a) for _, a, _ in ctrl], samples)
    rys = smoothstep_interp([float(b) for _, _, b in ctrl], samples)
    bm = bmesh.new()
    rings = []
    for i, c in enumerate(cs):
        t = (cs[min(i + 1, len(cs) - 1)] - cs[max(i - 1, 0)]).normalized()
        ref = fixed_frame or V((1, 0, 0))
        u = ref - t * ref.dot(t)
        if u.length < 1e-4:
            u = V((0, 1, 0)) - t * t.y
        u.normalize()
        v = t.cross(u)
        ring = []
        for k in range(sides):
            a = 2 * math.pi * k / sides
            m = pleat(a, i / max(1, len(cs) - 1)) if pleat else 1.0
            ring.append(bm.verts.new(c + u * (rxs[i] * math.cos(a) * m) + v * (rys[i] * math.sin(a) * m)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(sides):
            bm.faces.new((r0[k], r0[(k + 1) % sides], r1[(k + 1) % sides], r1[k]))
    for ring, c, flip in ((rings[0], cs[0], True), (rings[-1], cs[-1], False)):
        if (cap[0] if flip else cap[1]):
            ctr = bm.verts.new(c)
            for k in range(sides):
                f = (ring[(k + 1) % sides], ring[k], ctr) if flip else (ring[k], ring[(k + 1) % sides], ctr)
                bm.faces.new(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def lathe(profile, sides=40):
    """Revolve [(r, h), ...] around Z; closed shell if the profile returns to the axis."""
    bm = bmesh.new()
    rings = []
    for r, h in profile:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / sides), r * math.sin(2 * math.pi * k / sides), h))
                      for k in range(sides)])
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(sides):
            bm.faces.new((r0[k], r0[(k + 1) % sides], r1[(k + 1) % sides], r1[k]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def ellipsoid(c, r, seg=14, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg // 2), radius=1.0)
    bmesh.ops.scale(bm, vec=V(r), verts=bm.verts)
    if rot:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=rot.to_3x3())
    bmesh.ops.translate(bm, vec=V(c), verts=bm.verts)
    return bm


def plate(c, size, rot=None, bevel=0.005):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=V(size), verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    if rot:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=rot.to_3x3())
    bmesh.ops.translate(bm, vec=V(c), verts=bm.verts)
    return bm


def sheet(pos_fn, nu, nv, thick=0.006):
    """Thin double-sided cloth: pos_fn(u,v)->Vector over a grid, solidified along its normal."""
    g = [[pos_fn(i / (nu - 1), j / (nv - 1)) for j in range(nv)] for i in range(nu)]
    bm = bmesh.new()
    top, bot = [], []
    for i in range(nu):
        tr, br = [], []
        for j in range(nv):
            du = g[min(i + 1, nu - 1)][j] - g[max(i - 1, 0)][j]
            dv = g[i][min(j + 1, nv - 1)] - g[i][max(j - 1, 0)]
            n = du.cross(dv).normalized() if du.cross(dv).length > 1e-9 else V((0, 0, 1))
            tr.append(bm.verts.new(g[i][j] + n * thick / 2))
            br.append(bm.verts.new(g[i][j] - n * thick / 2))
        top.append(tr)
        bot.append(br)
    for i in range(nu - 1):
        for j in range(nv - 1):
            bm.faces.new((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]))
            bm.faces.new((bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j], bot[i][j]))
    for i in range(nu - 1):
        bm.faces.new((top[i][0], bot[i][0], bot[i + 1][0], top[i + 1][0]))
        bm.faces.new((top[i + 1][-1], bot[i + 1][-1], bot[i][-1], top[i][-1]))
    for j in range(nv - 1):
        bm.faces.new((top[0][j], top[0][j + 1], bot[0][j + 1], bot[0][j]))
        bm.faces.new((top[-1][j + 1], top[-1][j], bot[-1][j], bot[-1][j + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


tri = lambda x: abs((x % 2.0) - 1.0) * 2.0 - 1.0  # triangle wave in [-1,1]: sharp, snapped folds

# ---------------------------------------------------------------- scene graph
root = bpy.data.objects.new("Ronin", None)
bpy.context.collection.objects.link(root)


def empty(name, world, parent):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.parent = parent
    e.location = V(world) - (parent.matrix_world.translation if parent != root else V((0, 0, 0)))
    bpy.context.view_layer.update()
    return e


def add(name, bm, mat, parent=None, smooth=True, local=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    me.materials.append(MATS[mat])
    for p in me.polygons:
        p.use_smooth = smooth
    parent = parent or root
    o.parent = parent
    bpy.context.view_layer.update()
    if not local:  # local=True: geometry already authored in the parent's own frame
        o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


# pivots of the sword arm
S_R, E_R, W_R = V((-0.21, 0.0, 1.40)), V((-0.40, 0.10, 1.56)), V((-0.33, 0.0, 1.84))
S_L, E_L, W_L = V((0.21, 0.0, 1.40)), V((0.33, -0.10, 1.17)), V((0.22, -0.17, 1.0))
shoulderR = empty("ShoulderR", S_R, root)
elbowR = empty("ElbowR", E_R, shoulderR)
wristR = empty("WristR", W_R, elbowR)

# ------------------------------------------------------------------ body core
torso = [(V((0, 0.0, 0.88)), .17, .115), (V((0, -.005, 1.03)), .148, .105), (V((0, -.02, 1.20)), .172, .118),
         (V((0, -.035, 1.34)), .198, .115), (V((0, -.03, 1.43)), .16, .09)]
add("Chest", loft(torso, 18, 4), "cream")
kim = [(c + V((0, -.004, 0)), rx * 1.07, ry * 1.09) for c, rx, ry in torso[1:]]
add("Kimono", loft(kim, 18, 4, cap=(False, False), pleat=lambda a, t: 1 + 0.012 * math.cos(5 * a)), "paper")
add("LapelR", loft([(V((-.075, -.105, 1.465)), .034, .009), (V((-.03, -.125, 1.30)), .034, .009), (V((.03, -.135, 1.06)), .034, .009)], 8, 4), "cream")
add("LapelL", loft([(V((.075, -.105, 1.465)), .034, .009), (V((.03, -.14, 1.30)), .034, .009), (V((-.03, -.15, 1.06)), .034, .009)], 8, 4), "cream")
add("Neck", loft([(V((0, -.01, 1.43)), .058, .058), (V((0, -.025, 1.55)), .052, .052)], 12, 3), "cream")
add("Collar", loft([(V((0, -.025, 1.40)), .17, .115), (V((0, -.03, 1.46)), .115, .085)], 20, 3, cap=(False, False)), "cream")
add("Obi", loft([(V((0, -.01, 0.97)), .175, .125), (V((0, -.01, 1.08)), .172, .125)], 22, 2, cap=(False, False)), "ink")
add("ObiKnot", plate((0, .13, 1.03), (.1, .045, .08), Matrix.Rotation(.1, 4, "Z"), .012), "ink")
add("HakamaWaist", loft([(V((0, .0, 0.74)), .225, .165), (V((0, 0, 0.93)), .19, .13)], 22, 3, cap=(False, False),
                        pleat=lambda a, t: 1 + 0.04 * math.cos(9 * a)), "teal")

# ----------------------------------------------------------------------- legs
def pleats(a, t):
    return 1 + 0.07 * (1 - t * .6) * math.cos(6 * a + 0.5)


def leg(tag, hip, knee, ankle, toe):
    path = [(hip, .135, .125), (hip.lerp(knee, .5), .128, .118), (knee, .112, .105), (knee.lerp(ankle, .5), .1, .092),
            (ankle + V((0, 0, .06)), .082, .075)]
    add("Hakama" + tag, loft(path, 18, 5, cap=(False, False), pleat=pleats), "teal")
    shin = [(knee.lerp(ankle, .3), .084, .08), (knee.lerp(ankle, .55), .078, .074), (knee.lerp(ankle, .85), .068, .064)]
    add("Suneate" + tag, loft(shin, 12, 3), "ink")
    add("Tabi" + tag, loft([(ankle + V((0, 0, .02)), .055, .06), (ankle.lerp(toe, .5) + V((0, 0, -.01)), .05, .042),
                           (toe + V((0, 0, .015)), .036, .028)], 12, 4), "cream")
    d = (toe - ankle)
    d.z = 0
    d.normalize()
    side = V((-d.y, d.x, 0))
    sole = plate(ankle.lerp(toe, .55) + V((0, 0, -.005)), (.115, .3, .02), Matrix.Rotation(math.atan2(d.x, -d.y) * -1, 4, "Z"), .006)
    add("Waraji" + tag, sole, "paper")
    for k, tt in enumerate((.1, .45)):
        p = ankle.lerp(toe, tt) + V((0, 0, .03))
        add("Strap%s%d" % (tag, k), loft([(p - side * .055, .006, .006), (p + V((0, 0, .03)), .006, .006), (p + side * .055, .006, .006)], 6, 3), "ink")


leg("L", V((.10, 0, .93)), V((.20, -.30, .50)), V((.22, -.48, .09)), V((.22, -.68, .045)))
leg("R", V((-.10, 0, .93)), V((-.21, .22, .52)), V((-.30, .52, .09)), V((-.44, .36, .045)))

# ----------------------------------------------------------------------- head
head = [(V((0, -.035, 1.535)), .032, .05), (V((0, -.03, 1.57)), .066, .075), (V((0, -.015, 1.615)), .085, .097),
        (V((0, -.005, 1.665)), .09, .102), (V((0, .0, 1.73)), .082, .098), (V((0, .0, 1.775)), .04, .05), (V((0, .0, 1.79)), .005, .01)]
add("Head", loft(head, 18, 3), "cream")
add("Nose", loft([(V((0, -.095, 1.65)), .011, .016), (V((0, -.123, 1.617)), .014, .015), (V((0, -.119, 1.608)), .008, .007)], 8, 3), "cream")
for sx, nm in ((1, "L"), (-1, "R")):
    add("Eye" + nm, ellipsoid((sx * .036, -.092, 1.653), (.014, .004, .0048), 8, Matrix.Rotation(sx * .18, 4, "Y")), "ink")
    add("Brow" + nm, plate((sx * .037, -.097, 1.676), (.034, .006, .007), Matrix.Rotation(-sx * .2, 4, "Y"), .002), "ink")
    add("Ear" + nm, ellipsoid((sx * .088, .0, 1.63), (.01, .02, .03), 8), "cream")
add("Moustache", loft([(V((-.032, -.09, 1.597)), .012, .005), (V((0, -.1, 1.602)), .018, .006), (V((.032, -.09, 1.597)), .012, .005)], 6, 4), "ink")
add("Beard", ellipsoid((0, -.07, 1.555), (.03, .02, .02), 8), "ink")
add("Hair", ellipsoid((0, .018, 1.705), (.094, .1, .088), 14), "ink")
add("Ponytail", loft([(V((0, .09, 1.70)), .028, .028), (V((.12, .17, 1.72)), .024, .024), (V((.26, .26, 1.77)), .017, .017), (V((.42, .34, 1.74)), .006, .006)], 8, 5), "ink")

# kasa (straw hat): shell with concentric ribs, tilted back
prof = []
for k in range(0, 15):
    t = k / 14
    r = .44 * t
    h = .2 * (1 - t ** 1.35) + (.007 if k % 3 == 0 else 0)
    prof.append((r, h))
prof += [(.44, -.012), (.43, -.02)]
for k in range(14, -1, -1):
    t = k / 14
    prof.append((.43 * t, .185 * (1 - t ** 1.35) - .02))
hat = lathe(prof, 44)
bmesh.ops.rotate(hat, verts=hat.verts, cent=(0, 0, 0), matrix=(Matrix.Rotation(-.16, 3, "X") @ Matrix.Rotation(.35, 3, "Z")))
bmesh.ops.translate(hat, vec=V((0, .02, 1.795)), verts=hat.verts)
add("Kasa", hat, "paper")
add("HatCord", loft([(V((-.13, -.07, 1.78)), .004, .004), (V((-.075, -.085, 1.56)), .004, .004), (V((.0, -.095, 1.53)), .004, .004),
                     (V((.075, -.085, 1.56)), .004, .004), (V((.13, -.07, 1.78)), .004, .004)], 6, 5), "rust")

# ------------------------------------------------------------ sword arm (rigged)
def arm(tag, S, E, W, piv_u, piv_f, piv_h):
    up = [(S, .08, .08), (S.lerp(E, .5), .085, .085), (E, .095, .095)]
    fo = [(E, .085, .085), (E.lerp(W, .5), .088, .082), (W + V((0, 0, -.02)), .098, .09)]
    add("UpperArm" + tag, loft(up, 14, 4, cap=(True, False)), "paper", piv_u)
    add("Sleeve" + tag, loft(fo, 14, 4, cap=(False, True), pleat=lambda a, t: 1 + .04 * math.cos(4 * a + t * 3)), "paper", piv_f)
    add("ForearmIn" + tag, loft([(E.lerp(W, .1), .045, .045), (W, .038, .038)], 10, 3), "cream", piv_f)
    add("Kote" + tag, loft([(E.lerp(W, .45), .056, .056), (E.lerp(W, .78), .05, .05), (W - (W - E).normalized() * .02, .046, .046)], 10, 3), "ink", piv_f)
    for k in range(3):  # shoulder plates
        sx = 1 if S.x > 0 else -1
        add("Sode%s%d" % (tag, k), plate(S + V((sx * (.07 + .012 * k), .0, .05 - .035 * k)), (.17, .15, .02),
                                          Matrix.Rotation(sx * (.55 + .1 * k), 4, "Y"), .007), "ink", piv_u)


arm("R", S_R, E_R, W_R, shoulderR, elbowR, wristR)
# left (guard) arm is static, hand resting on the saya mouth
armL = [(S_L, .08, .08), (S_L.lerp(E_L, .5), .085, .085), (E_L, .095, .095), (E_L.lerp(W_L, .5), .1, .095), (W_L + V((0, 0, .02)), .1, .09)]
add("SleeveL", loft(armL, 14, 4, pleat=lambda a, t: 1 + .035 * math.cos(4 * a + t * 3)), "paper")
add("KoteL", loft([(E_L.lerp(W_L, .5), .054, .054), (W_L + V((0, 0, .02)), .047, .047)], 10, 3), "ink")
add("HandL", ellipsoid(W_L + V((0, -.01, -.01)), (.05, .045, .045), 12), "cream")
for k in range(3):
    add("SodeL%d" % k, plate(S_L + V((.07 + .012 * k, 0, .05 - .035 * k)), (.17, .15, .02), Matrix.Rotation(.55 + .1 * k, 4, "Y"), .007), "ink")

# ------------------------------------------------------------------- katana
kat = empty("Katana", W_R, wristR)
d0 = V((-.12, .45, .88)).normalized()
kat.rotation_mode = "QUATERNION"
kat.rotation_quaternion = V((1, 0, 0)).rotation_difference(d0)
bpy.context.view_layer.update()


def kadd(name, bm, mat):
    return add(name, bm, mat, kat, local=True)


tsu = []
for k in range(11):
    x = -.26 + k * .026
    r = .02 + (.0022 if k % 2 else 0)
    tsu.append((V((x, 0, 0)), r, r * .82))
kadd("Tsuka", loft(tsu, 10, 1), "rust")
kadd("TsukaCore", loft([(V((-.262, 0, 0)), .016, .013), (V((-.005, 0, 0)), .016, .013)], 8, 1), "ink")
kadd("Kashira", ellipsoid((-.27, 0, 0), (.014, .022, .018), 10), "ink")
kadd("Fuchi", loft([(V((-.012, 0, 0)), .024, .02), (V((0.0, 0, 0)), .024, .02)], 10, 1), "ink")
kadd("Tsuba", loft([(V((0.002, 0, 0)), .055, .055), (V((.011, 0, 0)), .055, .055)], 28, 1,
                   pleat=lambda a, t: 1 + .09 * math.cos(4 * a)), "ink")
kadd("Habaki", loft([(V((.011, 0, 0)), .02, .015), (V((.04, 0, 0)), .018, .013)], 8, 1), "cream")
bb = bmesh.new()
secs = []
L = .72
for k in range(15):
    s = k / 14
    x = .04 + L * s
    zc = -.045 * s * s
    h = .0135 * (1 - .22 * s) * (1 if s < .93 else (1 - (s - .93) / .07 * .95))
    t = .0034 * (1 - .4 * s) * (1 if s < .93 else (1 - (s - .93) / .07))
    pts = [(-t, h), (t, h), (t * 1.15, h * .25), (0, -h), (-t * 1.15, h * .25)]
    secs.append([bb.verts.new((x, y, zc + z)) for y, z in pts])
for a, b in zip(secs, secs[1:]):
    for i in range(5):
        bb.faces.new((a[i], a[(i + 1) % 5], b[(i + 1) % 5], b[i]))
bb.faces.new(secs[0][::-1])
bb.faces.new(secs[-1])
bmesh.ops.recalc_face_normals(bb, faces=bb.faces)
kadd("Blade", bb, "cream")
kadd("Fist", ellipsoid((-.1, 0, 0), (.06, .042, .046), 12), "cream")
kadd("Thumb", ellipsoid((-.07, .03, .02), (.03, .016, .016), 8), "cream")

# ---------------------------------------------------------------- saya + cord
saya = [(V((.20, -.10, 1.0)), .03, .022), (V((.30, .25, .90)), .029, .021), (V((.42, .78, .80)), .026, .02), (V((.47, .98, .77)), .014, .012)]
add("Saya", loft(saya, 10, 5), "ink")
add("SayaMouth", loft([(V((.195, -.115, 1.005)), .036, .028), (V((.215, -.06, .985)), .034, .026)], 10, 2), "rust")
add("Sageo", loft([(V((.23, -.02, .97)), .006, .006), (V((.15, -.05, .78)), .006, .006), (V((.30, .0, .62)), .006, .006),
                   (V((.55, .22, .60)), .004, .004)], 6, 5), "rust")

# --------------------------------------------------------------- cloth pieces
def tail(name, o, d, ln, w, ph, mat):
    d = V(d).normalized()
    side = d.cross(V((0, 0, 1))).normalized()

    def f(u, v):
        s = v
        p = V(o) + d * (ln * s) + V((0, 0, -.12 * s * s + .06 * math.sin(s * 6 + ph)))
        p += side * ((u - .5) * w * (1 - .5 * s))
        p.z += .025 * tri(u * 3 + s * 2 + ph) * s
        return p
    add(name, sheet(f, 6, 14, .005), mat)


tail("ObiTailA", (.02, .15, 1.04), (.6, .75, .05), .6, .09, 0.0, "ink")
tail("ObiTailB", (-.02, .15, 1.0), (.75, .62, -.05), .5, .08, 1.6, "ink")

# the cape: anchored across the shoulders, lifted into a gust with angular, snapped folds
WIND = V((.78, .62, .08)).normalized()
LAT = V((-WIND.y, WIND.x, 0)).normalized()
LEN = 1.55


def cape(u, v):
    hem = 1 - (.1 if int(u * 28) % 5 == 0 else .0) - .05 * random.Random(int(u * 100)).random() * (1 if v > .9 else 0)
    s = v * hem
    p = V((0, .075, 1.42))
    steps = 12
    for k in range(int(steps * s) + 1):
        ss = k / steps
        phi = .22 + 1.12 * min(ss, 1.0)
        ds = LEN / steps
        p = p + V((0, 0, -1)) * (ds * math.cos(phi)) + WIND * (ds * math.sin(phi))
    frac = (s * steps) - int(s * steps)
    phi = .22 + 1.12 * s
    p = p + (V((0, 0, -1)) * math.cos(phi) + WIND * math.sin(phi)) * (LEN / steps * frac)
    wdt = .40 + .75 * s
    p += LAT * ((u - .5) * wdt)
    p += V((0, 0, 1)) * (.11 * (.15 + s) * tri(u * 5.0 + s * 2.2 + .3))
    p.z += .07 * s * math.sin(u * 7 + s * 4)
    return p


add("Cape", sheet(cape, 30, 26, .007), "rust", smooth=False)
add("CapeTieL", loft([(V((.09, -.05, 1.42)), .007, .007), (V((.1, -.12, 1.36)), .007, .007), (V((.14, -.1, 1.28)), .005, .005)], 6, 4), "rust")
add("CapeTieR", loft([(V((-.09, -.05, 1.42)), .007, .007), (V((-.1, -.12, 1.36)), .007, .007), (V((-.14, -.1, 1.28)), .005, .005)], 6, 4), "rust")

# -------------------------------------------------------------------- export
os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=GLB_PATH, export_format="GLB", use_visible=True, export_apply=False)
print("exported", GLB_PATH, os.path.getsize(GLB_PATH), "bytes")

# --------------------------------------------------- workbench preview renders
os.makedirs(RENDER_DIR, exist_ok=True)
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x, scene.render.resolution_y = 1000, 1000
sh = scene.display.shading
sh.light, sh.color_type, sh.show_object_outline = "STUDIO", "MATERIAL", True
scene.world = bpy.data.worlds.new("W")
scene.world.color = (.5, .5, .5)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
bpy.context.collection.objects.link(cam)
cam.data.lens = 70
scene.camera = cam
for name, ang in (("front", 0), ("three_quarter", 55), ("side", 100)):
    a = math.radians(ang)
    cam.location = V((math.sin(a) * 6.2, -math.cos(a) * 6.2, 1.15))
    d = V((0, 0, 1.0)) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(RENDER_DIR, "ronin_%s.png" % name)
    bpy.ops.render.render(write_still=True)
print("previews done")


