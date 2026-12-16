"""Build the ronin: dark, weathered, in profile. Lamellar shoulder guards, kasa, braided hilt, saya.

Run:  blender -b -P blender/build_ronin.py
Outputs: web/public/models/ronin.glb and workbench previews in renders/ (git-ignored).
Figure faces -Y in Blender (= +Z on the web). Material names (cloth, armor, straw, skin, lacquer,
steel, cord) are mapped to painted PBR materials by the web code.

Rig for the web side: ShoulderR > ElbowR > WristR are IK pivots for the right arm; "Katana" is a
free-standing object whose origin sits at the tsuba, blade along local +X, grip at x = -0.12.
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
TAU = 2 * math.pi

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
GREY = {"cloth": .12, "armor": .2, "straw": .6, "skin": .3, "lacquer": .05, "steel": .8, "cord": .1}
MATS = {}
for n, g in GREY.items():
    m = bpy.data.materials.new(n)
    m.diffuse_color = (g, g, g, 1)
    MATS[n] = m


# ------------------------------------------------------------------ geometry
def interp(pts, samples):
    out, n = [], len(pts)
    for i in range(n - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n - 1)]
        for s in range(samples):
            t = s / samples
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1] * 1.0)
    return out


def loft(ctrl, sides=16, samples=4, cap=(True, True), pleat=None, ref=None):
    """Tube along a path. ctrl = [(center, rx, ry)]; rx along world X-ish, ry across."""
    cs = interp([V(c) for c, _, _ in ctrl], samples)
    rxs = interp([float(a) for _, a, _ in ctrl], samples)
    rys = interp([float(b) for _, _, b in ctrl], samples)
    bm = bmesh.new()
    rings = []
    for i, c in enumerate(cs):
        t = (cs[min(i + 1, len(cs) - 1)] - cs[max(i - 1, 0)]).normalized()
        r0 = ref or V((1, 0, 0))
        u = r0 - t * r0.dot(t)
        if u.length < 1e-4:
            u = V((0, 1, 0)) - t * t.y
        u.normalize()
        v = t.cross(u)
        ring = []
        for k in range(sides):
            a = TAU * k / sides
            m = pleat(a, i / max(1, len(cs) - 1)) if pleat else 1.0
            ring.append(bm.verts.new(c + u * (rxs[i] * math.cos(a) * m) + v * (rys[i] * math.sin(a) * m)))
        rings.append(ring)
    uvl = bm.loops.layers.uv.new("UVMap")
    vs = [0.0]
    for i in range(1, len(cs)):
        vs.append(vs[-1] + (cs[i] - cs[i - 1]).length)
    for i, (r0, r1) in enumerate(zip(rings, rings[1:])):
        circ = TAU * (rxs[i] + rys[i]) / 2
        for k in range(sides):
            f = bm.faces.new((r0[k], r0[(k + 1) % sides], r1[(k + 1) % sides], r1[k]))
            ua, ub = circ * k / sides, circ * (k + 1) / sides  # metres, so one texture tile means the same size everywhere
            for lp, uv in zip(f.loops, ((ua, vs[i]), (ub, vs[i]), (ub, vs[i + 1]), (ua, vs[i + 1]))):
                lp[uvl].uv = uv
    for ring, c, first in ((rings[0], cs[0], True), (rings[-1], cs[-1], False)):
        if cap[0] if first else cap[1]:
            ctr = bm.verts.new(c)
            for k in range(sides):
                f = (ring[(k + 1) % sides], ring[k], ctr) if first else (ring[k], ring[(k + 1) % sides], ctr)
                bm.faces.new(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def lathe(profile, sides=40, ripple=None):
    bm = bmesh.new()
    rings = []
    for r, h in profile:
        rings.append([bm.verts.new((r * (ripple(TAU * k / sides, r) if ripple else 1) * math.cos(TAU * k / sides),
                                    r * (ripple(TAU * k / sides, r) if ripple else 1) * math.sin(TAU * k / sides), h))
                      for k in range(sides)])
    uvl = bm.loops.layers.uv.new("UVMap")
    vs = [0.0]
    for (ra, ha), (rb, hb) in zip(profile, profile[1:]):
        vs.append(vs[-1] + math.hypot(rb - ra, hb - ha))
    for i, (r0, r1) in enumerate(zip(rings, rings[1:])):
        for k in range(sides):
            f = bm.faces.new((r0[k], r0[(k + 1) % sides], r1[(k + 1) % sides], r1[k]))
            ua, ub = profile[i][0] * TAU * k / sides, profile[i][0] * TAU * (k + 1) / sides
            for lp, uv in zip(f.loops, ((ua, vs[i]), (ub, vs[i]), (ub, vs[i + 1]), (ua, vs[i + 1]))):
                lp[uvl].uv = uv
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


def sheet(pos_fn, nu, nv, thick=0.006):
    """Thin double-sided cloth/plate: grid solidified along its normal."""
    g = [[pos_fn(i / (nu - 1), j / (nv - 1)) for j in range(nv)] for i in range(nu)]
    bm = bmesh.new()
    top, bot = [], []
    for i in range(nu):
        tr, br = [], []
        for j in range(nv):
            du = g[min(i + 1, nu - 1)][j] - g[max(i - 1, 0)][j]
            dv = g[i][min(j + 1, nv - 1)] - g[i][max(j - 1, 0)]
            c = du.cross(dv)
            n = c.normalized() if c.length > 1e-9 else V((0, 0, 1))
            tr.append(bm.verts.new(g[i][j] + n * thick / 2))
            br.append(bm.verts.new(g[i][j] - n * thick / 2))
        top.append(tr)
        bot.append(br)
    uvl = bm.loops.layers.uv.new("UVMap")
    for i in range(nu - 1):
        for j in range(nv - 1):
            quad = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            f = bm.faces.new((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]))
            for lp, (a, b) in zip(f.loops, quad):
                lp[uvl].uv = (a * .0105, b * .02)  # sode plates: ~1cm per column
            f = bm.faces.new((bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j], bot[i][j]))
            for lp, (a, b) in zip(f.loops, quad[::-1]):
                lp[uvl].uv = (a * .0105, b * .02)
    for i in range(nu - 1):
        bm.faces.new((top[i][0], bot[i][0], bot[i + 1][0], top[i + 1][0]))
        bm.faces.new((top[i + 1][-1], bot[i + 1][-1], bot[i][-1], top[i][-1]))
    for j in range(nv - 1):
        bm.faces.new((top[0][j], top[0][j + 1], bot[0][j + 1], bot[0][j]))
        bm.faces.new((top[-1][j + 1], top[-1][j], bot[-1][j], bot[-1][j + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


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
    if not local:
        o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


# pose anchors (Blender axes: facing -Y, right hand = -X, camera sees the right side from -X)
S_R, E_R, W_R = V((-.22, -.05, 1.38)), V((-.32, .00, 1.12)), V((-.10, -.22, 1.04))
S_L, E_L, W_L = V((.22, -.05, 1.38)), V((.30, -.10, 1.12)), V((.17, -.19, 1.01))
MOUTH = V((.12, -.14, 1.0))
A = V((.12, .95, -.28)).normalized()  # saya axis, pointing back and slightly down

shoulderR = empty("ShoulderR", S_R, root)
elbowR = empty("ElbowR", E_R, shoulderR)
wristR = empty("WristR", W_R, elbowR)

# ------------------------------------------------------------------ torso, armour
torso = [(V((0, 0.0, .88)), .185, .125), (V((0, -.01, 1.02)), .165, .115), (V((0, -.03, 1.18)), .19, .13),
         (V((0, -.05, 1.33)), .215, .13), (V((0, -.07, 1.42)), .17, .105)]
add("Chest", loft(torso, 20, 4), "cloth")
add("Kimono", loft([(c + V((0, -.006, 0)), rx * 1.08, ry * 1.1) for c, rx, ry in torso[1:]], 20, 4, cap=(False, False),
                   pleat=lambda a, t: 1 + .015 * math.cos(6 * a)), "cloth")
# lamellar chest armour (do): horizontal rows, each slightly proud of the one above
rows = []
for k in range(15):
    z = 1.04 + k * .0245
    s = k / 14
    rows.append((V((0, -.025 - .045 * s, z)), (.17 + .025 * s) + (.007 if k % 2 else 0), (.128 + .008 * s) + (.007 if k % 2 else 0)))
add("Do", loft(rows, 72, 1, cap=(False, False), pleat=lambda a, t: 1 + .016 * abs(math.sin(12 * a)) + .006 * math.cos(30 * a)), "armor")
add("Neck", loft([(V((0, -.06, 1.42)), .06, .06), (V((0, -.10, 1.53)), .055, .055)], 12, 3), "skin")
for k in range(4):  # gorget rings
    add("Nodowa%d" % k, loft([(V((0, -.065 - .007 * k, 1.43 + k * .028)), .1 - .007 * k, .095 - .007 * k),
                              (V((0, -.065 - .007 * k, 1.452 + k * .028)), .1 - .007 * k, .095 - .007 * k)], 18, 1, cap=(False, False)), "armor")
add("Obi", loft([(V((0, -.015, .96)), .195, .145), (V((0, -.015, 1.07)), .192, .143)], 24, 2, cap=(False, False)), "cord")
add("ObiKnot", ellipsoid((0, .125, 1.02), (.07, .04, .06), 10), "cord")

# hakama: long pleated skirt, hem pushed back by the wind
skirt = [(V((0, 0, .98)), .215, .165), (V((0, .012, .80)), .25, .19), (V((0, .04, .55)), .3, .235),
         (V((0, .085, .30)), .34, .27), (V((0, .13, .07)), .37, .29)]
add("Hakama", loft(skirt, 96, 7, cap=(False, False),
                   pleat=lambda a, t: 1 + (.03 + .06 * t) * math.cos(22 * a + .4) + .02 * t * math.cos(5 * a) + .012 * t * math.cos(44 * a)), "cloth")
for sx in (-1, 1):
    add("Foot%s" % ("R" if sx < 0 else "L"), ellipsoid((sx * .11, -.23 + (.03 if sx > 0 else 0), .035), (.05, .11, .035), 10), "cord")

# ----------------------------------------------------------------------- head
head = [(V((0, -.105, 1.50)), .03, .045), (V((0, -.10, 1.535)), .062, .07), (V((0, -.085, 1.58)), .082, .09),
        (V((0, -.07, 1.635)), .088, .098), (V((0, -.045, 1.70)), .08, .092), (V((0, -.03, 1.74)), .04, .05), (V((0, -.025, 1.76)), .005, .01)]
add("Head", loft(head, 18, 3), "skin")
add("Nose", loft([(V((0, -.17, 1.60)), .011, .014), (V((0, -.2, 1.57)), .013, .014)], 8, 3), "skin")
add("Jaw", ellipsoid((0, -.105, 1.52), (.05, .058, .045), 12), "skin")
add("Chin", ellipsoid((0, -.138, 1.497), (.024, .026, .02), 10), "skin")
add("Brow", ellipsoid((0, -.145, 1.615), (.058, .026, .014), 10), "skin")
add("Lips", ellipsoid((0, -.152, 1.548), (.02, .012, .008), 8), "skin")
add("EarR", ellipsoid((-.088, -.06, 1.575), (.012, .02, .03), 8), "skin")
add("Mask", loft([(V((0, -.113, 1.515)), .05, .06), (V((0, -.14, 1.58)), .075, .08), (V((0, -.14, 1.62)), .08, .085)], 14, 3, cap=(False, False)), "cloth")

# kasa: tall ribbed cone, front dipped over the face
prof = []
N = 32
for k in range(N + 1):
    t = k / N
    prof.append((.52 * t, .34 * (1 - t) ** 1.05 + (.005 if k % 2 == 0 and k else 0)))
prof += [(.525, -.01), (.5, -.022)]
for k in range(N, -1, -1):
    t = k / N
    prof.append((.5 * t, .322 * (1 - t) ** 1.05 - .022))
hat = lathe(prof, 120, ripple=lambda a, r: 1 + .012 * math.cos(60 * a) * min(1, r / .3))
bmesh.ops.rotate(hat, verts=hat.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-.26, 3, "X"))
bmesh.ops.translate(hat, vec=V((0, .0, 1.70)), verts=hat.verts)
add("Kasa", hat, "straw")
add("HatCord", loft([(V((-.11, -.1, 1.67)), .004, .004), (V((-.085, -.11, 1.52)), .004, .004), (V((0, -.14, 1.49)), .004, .004),
                     (V((.085, -.11, 1.52)), .004, .004), (V((.11, -.1, 1.67)), .004, .004)], 6, 5), "cord")


# ------------------------------------------------------------- shoulder guards
def sode(sx, S, pivot=None):
    for k in range(7):
        zk = S.z + .06 - k * .038
        R = .098 + .007 * k
        ax = V((S.x + sx * .02, S.y, zk))

        def f(u, v, R=R, ax=ax, k=k):
            th = (u - .5) * math.pi * .95
            rr = R * (1 - .045 * abs(math.sin(15 * th)) ** .35) + v * .012
            return ax + V((sx * rr * math.cos(th), rr * 1.1 * math.sin(th), -v * .05))
        add("Sode%s%d" % ("R" if sx < 0 else "L", k), sheet(f, 110, 3, .008), "armor", pivot)


sode(-1, S_R, shoulderR)
sode(1, S_L)


# ---------------------------------------------------------------------- arms
def sleeve_and_kote(tag, S, E, W, pu, pf):
    add("UpperArm" + tag, loft([(S, .085, .085), (S.lerp(E, .5), .095, .095), (E, .105, .105)], 14, 4, cap=(True, False)), "cloth", pu)
    add("Sleeve" + tag, loft([(E, .105, .105), (E.lerp(W, .5), .115, .105), (W + (E - W).normalized() * -.0 + V((0, 0, -.02)), .125, .11)],
                              14, 4, cap=(False, True), pleat=lambda a, t: 1 + .05 * math.cos(4 * a + 3 * t)), "cloth", pf)
    d = (W - E).normalized()
    p = [(E.lerp(W, .42) + d * .0, .056, .056), (E.lerp(W, .62), .052, .052), (W - d * .02, .047, .047)]
    add("Kote" + tag, loft(p, 12, 3, pleat=lambda a, t: 1 + .07 * abs(math.sin(5 * a))), "armor", pf)


sleeve_and_kote("R", S_R, E_R, W_R, shoulderR, elbowR)
sleeve_and_kote("L", S_L, E_L, W_L, root, root)
add("HandL", ellipsoid(W_L + V((-.02, -.03, 0)), (.05, .045, .05), 12), "skin")
add("ThumbL", ellipsoid(W_L + V((-.05, -.06, .035)), (.016, .035, .016), 8), "skin")

# ---------------------------------------------------------------- saya + cord
tip = MOUTH + A * .8
saya = [(MOUTH - A * .03, .03, .022), (MOUTH + A * .3, .029, .021), (MOUTH + A * .6, .026, .02), (tip, .016, .014)]
add("Saya", loft(saya, 12, 5), "lacquer")
add("Koiguchi", loft([(MOUTH - A * .035, .038, .028), (MOUTH + A * .035, .036, .027)], 12, 2), "armor")
add("Kurikata", ellipsoid(MOUTH + A * .12 + V((.03, 0, .0)), (.014, .03, .02), 8), "armor")
add("Sageo", loft([(MOUTH + A * .12 + V((.03, 0, 0)), .005, .005), (MOUTH + A * .2 + V((.1, .05, -.1)), .005, .005),
                   (MOUTH + A * .28 + V((.1, .15, -.34)), .005, .005), (MOUTH + A * .42 + V((.08, .3, -.42)), .004, .004)], 6, 5), "cord")


# ------------------------------------------------------------------- katana
kat = bpy.data.objects.new("Katana", None)
bpy.context.collection.objects.link(kat)
kat.parent = root
kat.location = MOUTH
kat.rotation_mode = "QUATERNION"
kat.rotation_quaternion = V((1, 0, 0)).rotation_difference(A)
bpy.context.view_layer.update()


def kadd(name, bm, mat):
    return add(name, bm, mat, kat, local=True)


tsu = [(V((-.265 + k * .0265, 0, 0)), .0195, .0165) for k in range(11)]
kadd("Tsuka", loft(tsu, 24, 3, pleat=lambda a, t: 1 + .09 * abs(math.sin(3 * a + t * 24)) * abs(math.sin(3 * a - t * 24))), "cord")
kadd("Kashira", ellipsoid((-.272, 0, 0), (.012, .022, .018), 10), "armor")
kadd("Fuchi", loft([(V((-.012, 0, 0)), .024, .02), (V((0, 0, 0)), .024, .02)], 12, 1), "armor")
kadd("Tsuba", loft([(V((.002, 0, 0)), .056, .052), (V((.011, 0, 0)), .056, .052)], 32, 1, pleat=lambda a, t: 1 + .07 * math.cos(4 * a)), "armor")
kadd("Habaki", loft([(V((.011, 0, 0)), .02, .015), (V((.04, 0, 0)), .018, .013)], 8, 1), "steel")
bb = bmesh.new()
secs = []
L = .72
for k in range(15):
    s = k / 14
    x, zc = .04 + L * s, -.045 * s * s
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
kadd("Blade", bb, "steel")
# right hand wrapped round the braid: knuckle ridges + thumb
kadd("Fist", loft([(V((-.215, 0, 0)), .034, .034), (V((-.15, 0, 0)), .04, .042), (V((-.08, 0, 0)), .038, .04), (V((-.05, 0, 0)), .03, .032)],
                  14, 3, pleat=lambda a, t: 1 + .06 * abs(math.sin(4 * a + t * 3))), "skin")
kadd("ThumbR", ellipsoid((-.06, .03, .03), (.03, .015, .015), 8), "skin")

# --------------------------------------------------------------- loose cloth
def tail(name, o, d, ln, w, ph, mat):
    d = V(d).normalized()
    side = d.cross(V((0, 0, 1))).normalized()

    def f(u, v):
        p = V(o) + d * (ln * v) + V((0, 0, -.14 * v * v + .05 * math.sin(v * 6 + ph)))
        p += side * ((u - .5) * w * (1 - .45 * v))
        p.z += .022 * (abs(((u * 3 + v * 2 + ph) % 2.0) - 1) * 2 - 1) * v
        return p
    add(name, sheet(f, 6, 14, .005), mat)


tail("ObiTailA", (.03, .15, 1.03), (.15, .9, -.3), .55, .09, 0.0, "cord")
tail("ObiTailB", (-.03, .15, 1.0), (-.1, .85, -.45), .45, .08, 1.7, "cord")

# -------------------------------------------------------------------- export
os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=GLB_PATH, export_format="GLB", use_visible=True, export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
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
for name, ang in (("profile", -90), ("three_quarter", -50), ("front", 0)):
    a = math.radians(ang)
    cam.location = V((math.sin(a) * 6.0, -math.cos(a) * 6.0, 1.2))
    d = V((0, 0, 1.05)) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(RENDER_DIR, "ronin_%s.png" % name)
    bpy.ops.render.render(write_still=True)
print("previews done")

