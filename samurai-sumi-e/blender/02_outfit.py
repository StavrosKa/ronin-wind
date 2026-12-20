"""Stage 2: clothing, armour, kasa, swords and cloth strips, all skinned to the rig (T rest pose).
Character left = +X, front = -Y, metres.

blender -b --factory-startup -P blender/02_outfit.py
"""
import bpy, sys, os, math, random, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import *

random.seed(7)
open_blend(stage('01_rig'))
rig = bpy.data.objects['Rig']
body = bpy.data.objects['Body']
bd = BodyData(body)
V, N = bd.V, bd.N
X, Y, Z = V[:, 0], V[:, 1], V[:, 2]
AX = np.abs(X)
MAT = {n: get_mat(n) for n in ('M_Skin', 'M_ClothDark', 'M_ClothMid', 'M_ClothLight', 'M_Lacquer', 'M_LacquerWorn',
                                'M_Lacing', 'M_Metal', 'M_Steel', 'M_Straw', 'M_Wrap', 'M_Hair', 'M_Rope')}
body.data.materials.clear(); body.data.materials.append(MAT['M_Skin'])
coll = bpy.context.scene.collection
parts = []


def done(o, mat, weights=None, **kw):
    if weights == 'transfer':
        transfer_weights(o, bd, **kw)
    elif weights is not None:
        rigid(o, weights)
    attach(o, rig, MAT[mat])
    parts.append(o.name)
    return o


def fold(p, freq, amp, seed=0.0):
    return amp * noise.noise(Vector((p.x * freq, p.y * freq, p.z * freq + seed)))


# ======================================================================= CLOTH
# --- kosode (outer kimono top): torso + upper arms, loose, sagging under the arms, V neck
def kosode_mask():
    vneck = 1.32 + 1.7 * AX  # front opening
    top = np.where(Y < 0.02, np.minimum(vneck, 1.47), 1.47)
    return (Z > 0.84) & (Z < top) & (AX < 0.60)


def kosode_off(p, n):
    o = 0.024
    if abs(p.x) > 0.2:  # sleeve: baggy, sagging (in the relaxed pose the sag hangs behind/under the arm)
        t = min((abs(p.x) - 0.2) / 0.3, 1.0)
        o = 0.026 + 0.018 * math.sin(t * math.pi * 0.85) + 0.016 * max(0.0, -n.z) * t
        o += fold(p, 26, 0.012) + 0.006 * math.sin(abs(p.x) * 70 + 3 * noise.noise(p * 9))
    else:
        o += fold(p, 18, 0.008) + 0.004 * math.sin(p.z * 55 + p.x * 20)
    return o


kosode = shell(bd, kosode_mask(), kosode_off, 'Kosode', relax=12)
solidify(kosode, 0.006)
done(kosode, 'M_ClothDark')

# --- juban (under-kimono) showing in the V of the neck
juban = shell(bd, (Z > 1.24) & (Z < 1.5) & (AX < 0.2) & ~((Y > 0.02) & (Z > 1.47)), lambda p, n: 0.014, 'Juban')
solidify(juban, 0.004)
done(juban, 'M_ClothLight')

# --- collar band (eri) following the kosode opening
bm, uvl = new_bm()
pts = []
for k in range(41):
    t = k / 40  # 0 = front (left lapel end), 0.5 = back of neck, 1 = front (right lapel end)
    phi = -math.pi / 2 + 0.03 + t * (TAU - 0.06)
    s = abs(t - 0.5) * 2
    pts.append(Vector((math.cos(phi), math.sin(phi), 1.47 - 0.17 * s ** 1.6)))
# lapel crossing: left over right, both ends meet low in front
rows = []
for p in pts:
    c, r = bd.ring(min(max(p.z, 1.26), 1.46), sel=AX < 0.2, nb=64, margin=0.035)
    d = Vector((p.x, p.y, 0))
    ang = math.atan2(d.y, d.x) / TAU
    rr = interp_ring(r, ang)
    q = Vector((c.x, c.y, p.z)) + d.normalized() * rr
    rows.append([q + Vector((0, 0, -0.018)), q + Vector((0, 0, 0.022)) + d.normalized() * 0.008])
vs, f = grid(bm, list(map(list, zip(*rows))), uvl=uvl, uv=(8, 1))
eri = mesh_obj('Eri', bm)
solidify(eri, 0.012)
done(eri, 'M_ClothLight', 'transfer', k=6, allowed=['Spine2', 'Neck', 'Spine1'])

# --- hakama: two pleated, gathered legs (tattsuke style, tied at the calf)
def leg_center(z, sx):
    c, r = bd.ring(z, sel=(X * sx > 0.0), nb=48)
    return c, r


HAKAMA_PUFF = 0.5  # how far the legs balloon out from the body
bm, uvl = new_bm()
for sx in (1, -1):
    rows = []
    zs = np.linspace(1.03, 0.30, 26)
    for j, z in enumerate(zs):
        t = j / (len(zs) - 1)
        c, r = bd.ring(min(z, 1.0), sel=(X * sx > -0.01) & (AX < 0.24), nb=64)
        cx, cy = c.x, c.y
        bulge = HAKAMA_PUFF * (0.035 + 0.085 * math.sin(min(t / 0.8, 1.0) * math.pi * 0.6) - (0.075 * ((t - 0.86) / 0.14) ** 1.3 if t > 0.86 else 0))
        row = []
        for i in range(96):
            a = i / 96
            th = a * TAU
            dirv = Vector((math.cos(th), math.sin(th)))
            inner = (dirv.x * sx) < -0.2
            base = interp_ring(r, a)
            rr = base + bulge * (0.45 if inner else 1.0)
            # box pleats: 5 deep folds in front, 2 at the back
            front = dirv.y < 0
            npl = 10 if front else 4
            ph = (th * npl / TAU) % 1.0  # box pleat: flat face then a sharp fold
            pleat = (0.5 - abs(ph - 0.5)) * 2
            pleat = pleat ** 3 * (0.012 + 0.022 * t)
            rr += pleat * (1.0 if front else 0.7) + fold(Vector((th * 0.6, z * 4, sx)), 1.5, 0.008 * t)
            row.append(Vector((cx + dirv.x * rr, cy + dirv.y * rr * (0.92 if front else 1.0), z)))
        rows.append(row)
    grid(bm, rows, closed_u=True, uvl=uvl, uv=(6, 3))
hakama = mesh_obj('Hakama', bm)
solidify(hakama, 0.006)


def hakama_blend(p, w, bd):
    # the upper hakama follows the pelvis, the lower part the thighs/shins
    i_h = bd.names.index(P + 'Hips')
    t = max(0.0, min(1.0, (p.z - 0.72) / 0.25))
    w = w * (1 - t)
    w[i_h] += t
    return w


done(hakama, 'M_ClothMid', 'transfer', k=24, power=1.0, blend=hakama_blend,
     allowed=['Hips', 'LeftUpLeg', 'RightUpLeg', 'LeftLeg', 'RightLeg'])

# --- calf ties of the hakama
bm, uvl = new_bm()
for sx in (1, -1):
    for z0 in (0.315, 0.335):
        c, r = bd.ring(z0, sel=X * sx > 0, nb=48, margin=0.04)
        pts = [Vector((c.x + math.cos(a * TAU / 40) * interp_ring(r, a / 40), c.y + math.sin(a * TAU / 40) * interp_ring(r, a / 40), z0)) for a in range(41)]
        add_tube(bm, pts, 0.006, seg=6, uvl=uvl)
ties = mesh_obj('HakamaTies', bm)
done(ties, 'M_Rope', 'transfer', k=6, allowed=['LeftLeg', 'RightLeg'])

# --- obi (sash) wrapped three times, knot at the front-right
bm, uvl = new_bm()
for layer, (z0, h, extra) in enumerate([(0.93, 0.10, 0.0), (0.955, 0.075, 0.012)]):
    rows = []
    for zz in np.linspace(z0, z0 + h, 4):
        c, r = bd.ring(min(zz, 1.02), sel=AX < 0.22, nb=64, margin=0.075 + extra)
        rows.append([Vector((c.x + math.cos(i / 64 * TAU) * interp_ring(r, i / 64), c.y + math.sin(i / 64 * TAU) * interp_ring(r, i / 64), zz)) for i in range(64)])
    grid(bm, rows, closed_u=True, uvl=uvl, uv=(10, 1))
# knot
knot = Matrix.Translation((-0.09, -0.19, 0.975)) @ Matrix.Rotation(0.35, 4, 'Y')
add_box(bm, knot, (0.07, 0.05, 0.06), uvl)
obi = mesh_obj('Obi', bm)
solidify(obi, 0.008, offset=0)
done(obi, 'M_Wrap', 'transfer', k=8, allowed=['Hips', 'Spine'])

# --- kyahan (shin wraps) with spiral binding ridges
kyahan = shell(bd, (Z > 0.10) & (Z < 0.36), lambda p, n: 0.014 + 0.004 * math.sin(p.z * 160 + math.atan2(p.y, p.x - math.copysign(0.12, p.x)) * 1.0), 'Kyahan')
solidify(kyahan, 0.004)
done(kyahan, 'M_ClothLight')

# --- tabi socks
tabi = shell(bd, (Z < 0.14), lambda p, n: 0.007, 'Tabi')
solidify(tabi, 0.003)
done(tabi, 'M_ClothLight')

# --- waraji straw sandals: sole from the footprint + straps
bm, uvl = new_bm()
for sx in (1, -1):
    F = V[(Z < 0.025) & (X * sx > 0)]
    cxy = F[:, :2].mean(0)
    ymin, ymax = F[:, 1].min() - 0.015, F[:, 1].max() + 0.012
    rows = []
    for j, yy in enumerate(np.linspace(ymin, ymax, 14)):
        S = F[np.abs(F[:, 1] - yy) < 0.012]
        if len(S) < 3:
            S = F[np.argsort(np.abs(F[:, 1] - yy))[:6]]
        x0, x1 = S[:, 0].min() - 0.012, S[:, 0].max() + 0.012
        rows.append([Vector((x0 + (x1 - x0) * i / 7, yy, -0.012 + 0.002 * math.sin(i * 2.3 + j))) for i in range(8)])
    grid(bm, rows, uvl=uvl, uv=(2, 6))
    # straps: toe thong to ankle loops
    toe = Vector((cxy[0] - sx * 0.01, ymin + 0.035, 0.012))
    TABI = 0.007 + 0.003 + 0.0045  # sock offset + its thickness + strap radius

    def on_foot(q, lift, side=False):
        # straps lie on the tabi: nearest foot vertex, pushed out past the sock by the strap radius;
        # side=True skips the sole and the top of the foot (a heel strap must lie on the heel's flank)
        for _, i, _ in bd.kd.find_n(q, 40):
            if not side or abs(bd.N[i][2]) < 0.5:
                return Vector(bd.V[i]) + Vector(bd.N[i]) * lift
        return q

    for side in (-1, 1):
        a = Vector((cxy[0] + side * 0.045, ymax - 0.05, 0.004))
        ank = on_foot(Vector((cxy[0] + side * 0.04, ymax - 0.06, 0.075)), TABI)
        guide = [toe.lerp(ank, 0.35) + Vector((0, 0, 0.035)), toe.lerp(ank, 0.7) + Vector((side * 0.01, 0, 0.03))]
        add_tube(bm, [toe] + [on_foot(q, TABI) for q in guide] + [ank], 0.0045, seg=5, uvl=uvl)
        heel = on_foot(a + Vector((0, 0, 0.025)), TABI, side=True)
        add_tube(bm, [Vector((heel.x, heel.y, 0.004)), heel, on_foot(heel.lerp(ank, 0.5), TABI, side=True), ank], 0.004, seg=5, uvl=uvl)
    c, r = bd.ring(0.085, sel=X * sx > 0, nb=32, margin=0.012)
    add_tube(bm, [Vector((c.x + math.cos(k / 24 * TAU) * interp_ring(r, k / 24), c.y + math.sin(k / 24 * TAU) * interp_ring(r, k / 24), 0.085)) for k in range(25)], 0.004, seg=5, uvl=uvl)
waraji = mesh_obj('Waraji', bm)
solidify(waraji, 0.012, offset=1.0)
done(waraji, 'M_Straw', 'transfer', k=6, allowed=['LeftFoot', 'RightFoot', 'LeftToeBase', 'RightToeBase'])

# --- menpo cloth: lower face and neck wrapped, eyes left in the kasa's shadow
mask_sel = (Z > 1.43) & (Z < 1.556) & ((Z < 1.505) | (Y < 0.0)) & (AX < 0.12)
mask = shell(bd, mask_sel, lambda p, n: 0.011 + fold(p, 40, 0.004) + 0.003 * math.sin(p.z * 210), 'Mask', relax=6)
solidify(mask, 0.004)
done(mask, 'M_ClothDark')

# --- hair: tied back under the kasa, loose strands at the nape
hair = shell(bd, (Z > 1.52) & (Y > -0.02) & (AX < 0.1) | (Z > 1.62) & (AX < 0.1), lambda p, n: 0.008 + 0.004 * abs(math.sin(p.x * 300 + p.z * 40)), 'Hair', relax=4)
solidify(hair, 0.004)
bm, uvl = new_bm()
for k in range(9):
    x0 = (k - 4) * 0.012
    base = Vector((x0, 0.085, 1.60))
    pts = [base + Vector((x0 * 0.3 * t + 0.01 * math.sin(k + t * 5), 0.02 * t + 0.01 * t * t, -0.13 * t)) for t in np.linspace(0, 1, 7)]
    add_tube(bm, pts, lambda t: 0.009 * (1 - t) + 0.002, seg=5, uvl=uvl)
add_tube(bm, [Vector((0, 0.07, 1.63)), Vector((0, 0.09, 1.61)), Vector((0, 0.095, 1.585))], 0.016, seg=8, uvl=uvl)  # tie
strands = mesh_obj('HairTail', bm)
bpy.ops.object.select_all(action='DESELECT')
for o in (hair, strands):
    o.select_set(True)
bpy.context.view_layer.objects.active = hair
bpy.ops.object.join()
done(hair, 'M_Hair', 'transfer', k=6, allowed=['Head', 'Neck'])


# ======================================================================= ARMOUR
def ring_pts(c, r, z, n, scale=1.0, add=0.0, a0=0.0, a1=1.0, closed=True):
    out = []
    cnt = n if closed else n + 1
    for i in range(cnt):
        a = a0 + (a1 - a0) * i / n
        rr = interp_ring(r, a) * scale + add
        out.append(Vector((c.x + math.cos(a * TAU) * rr, c.y + math.sin(a * TAU) * rr, z)))
    return out


def chip_edges(o, amount=0.012, count=6, seed=1):
    """Battle damage: notch a few boundary spans and dent the plate."""
    rnd = random.Random(seed)
    me = o.data
    bm = bmesh.new(); bm.from_mesh(me)
    edge = [v for v in bm.verts if v.is_boundary]
    for _ in range(count):
        if not edge:
            break
        c = rnd.choice(edge).co.copy()
        rad = rnd.uniform(0.012, 0.03)
        push = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 0.3))).normalized() * amount
        for v in bm.verts:
            d = (v.co - c).length
            if d < rad:  # one coherent dent / bent corner per hit
                v.co += push * (1 - d / rad) ** 2
    bm.to_mesh(me); bm.free()


TORSO = AX < 0.25
# --- dō: seven overlapping horizontal lames, chest plate, back plate, shoulder straps
bm, uvl = new_bm()
NB = 96
tiers = 7
for j in range(tiers):
    z0 = 0.985 + j * 0.05
    zc = min(z0 + 0.03, 1.29)
    c, r = bd.ring(zc, sel=TORSO & (Z < 1.31), nb=64, smooth=6)
    base = 0.058 + 0.004 * (tiers - j)
    rows = [ring_pts(c, r, z0, NB, add=base + 0.007),           # lower edge flares out over the next lame
            ring_pts(c, r, z0 + 0.012, NB, add=base + 0.004),
            ring_pts(c, r, z0 + 0.045, NB, add=base),
            ring_pts(c, r, z0 + 0.06, NB, add=base - 0.003)]
    grid(bm, rows, closed_u=True, uvl=uvl, uv=(12, 1))
# munaita (chest) and oshitsuke (back) plates
c, r = bd.ring(1.30, sel=TORSO & (Z < 1.32), nb=64, smooth=6)
front = [ring_pts(c, r, z, 24, add=0.06 - 0.03 * (z - 1.33) / 0.08, a0=0.62, a1=0.88, closed=False) for z in (1.33, 1.36, 1.39, 1.40)]
grid(bm, front, uvl=uvl, uv=(3, 1))
back = [ring_pts(c, r, z, 24, add=0.06 - 0.02 * (z - 1.33) / 0.12, a0=0.10, a1=0.40, closed=False) for z in (1.33, 1.37, 1.41, 1.44, 1.45)]
grid(bm, back, uvl=uvl, uv=(3, 1))
do = mesh_obj('Do', bm)
solidify(do, 0.007)
jitter(do, 0.003, scale=14, seed=3)
chip_edges(do, 0.02, 10, seed=4)


def do_blend(p, w, bd):
    return w


done(do, 'M_Lacquer', 'transfer', k=40, power=1.0, allowed=['Spine', 'Spine1', 'Spine2', 'Hips'])

# watagami: shoulder straps from the back plate over the trapezius to the chest plate
bm, uvl = new_bm()
for sx in (1, -1):
    pts = [Vector((sx * 0.11, 0.16, 1.43)), Vector((sx * 0.125, 0.10, 1.49)), Vector((sx * 0.13, 0.0, 1.505)),
           Vector((sx * 0.13, -0.09, 1.47)), Vector((sx * 0.12, -0.15, 1.40))]
    rows = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, 4)] - pts[max(i - 1, 0)]).normalized()
        side = Vector((1, 0, 0))
        up = side.cross(t).normalized() * -1
        rows.append([p + side * 0.035 + up * 0.0, p + side * 0.035 + up * 0.012, p - side * 0.035 + up * 0.012, p - side * 0.035])
    grid(bm, rows, closed_u=True, uvl=uvl)
    # kobire: small flared guard on the shoulder
    o = Vector((sx * 0.17, 0.0, 1.49))
    rows = [[o + Vector((sx * 0.0, y, 0.01)), o + Vector((sx * 0.05, y * 1.1, -0.01)), o + Vector((sx * 0.09, y * 1.2, -0.045))] for y in np.linspace(-0.08, 0.08, 6)]
    grid(bm, list(map(list, zip(*rows))), uvl=uvl)
wata = mesh_obj('Watagami', bm)
solidify(wata, 0.008)
done(wata, 'M_LacquerWorn', 'transfer', k=24, power=1.0, allowed=['Spine2', 'LeftShoulder', 'RightShoulder', 'Neck'])

# lacing (odoshi): vertical cords binding the dō lames + a horizontal top cord
bm, uvl = new_bm()
for j in range(tiers - 1):
    z0 = 0.985 + j * 0.05
    c, r = bd.ring(min(z0 + 0.05, 1.29), sel=TORSO & (Z < 1.31), nb=64, smooth=6)
    for i in range(0, 40):
        a = i / 40
        if random.random() < 0.12:  # missing laces
            continue
        p0 = ring_pts(c, r, z0 + 0.035, 1, add=0.066, a0=a, a1=a, closed=False)[0]
        p1 = ring_pts(c, r, z0 + 0.075, 1, add=0.062, a0=a, a1=a, closed=False)[0]
        d = (p1 - p0)
        m = Matrix.Translation((p0 + p1) / 2) @ Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4() @ Matrix.Rotation(math.atan2(p0.y - c.y, p0.x - c.x), 4, 'Z')
        add_box(bm, m, (0.004, 0.008, d.length), uvl)
lace = mesh_obj('DoLacing', bm)
done(lace, 'M_Lacing', 'transfer', k=40, power=1.0, allowed=['Spine', 'Spine1', 'Spine2', 'Hips'])

# --- kusazuri: seven tassets of five lames hanging from the dō
bm, uvl = new_bm()
lace_bm, luvl = new_bm()
c, r = bd.ring(0.86, sel=AX < 0.25, nb=64, smooth=6)  # centre for the weights below


HAK = types.SimpleNamespace(V=np.array([v.co[:] for v in hakama.data.vertices]))


def kz_pts(z, n, extra, a0, a1):
    """Row of a lame at height z, just outside the hakama itself there (measured on its mesh, pleats and
    the bulge between the legs included), so the tassets hang close at the waist and nothing pokes through."""
    cz, rz = BodyData.ring(HAK, min(z, 1.02), nb=64, half=0.012, smooth=6)
    rz = np.max([np.roll(rz, s) for s in range(-6, 7)], axis=0)  # bridge the dip between the legs
    # snug under the dō, more room lower down where the legs swing forward under the lames
    room = 0.02 + 0.07 * max(0.0, min(1.0, (0.975 - z) / 0.35))
    return ring_pts(cz, rz, z, n, add=room + extra, a0=a0, a1=a1, closed=False)


PANELS = 7
panel_verts = []
for k in range(PANELS):
    ac = 0.75 + k / PANELS  # 0.75 turns = front (-Y)
    span = 1.0 / PANELS * 0.62
    for i in range(5):
        zt = 0.975 - i * 0.068
        rows = [kz_pts(zt - 0.082, 10, 0.012, ac - span * (1 + i * 0.06), ac + span * (1 + i * 0.06)),
                kz_pts(zt - 0.07, 10, 0.009, ac - span * (1 + i * 0.06), ac + span * (1 + i * 0.06)),
                kz_pts(zt, 10, 0.0, ac - span * (1 + i * 0.05), ac + span * (1 + i * 0.05))]
        if random.random() < 0.15:  # a bent lame
            for row in rows:
                for q in row:
                    q.z -= 0.01 * random.random()
        vs, f = grid(bm, rows, uvl=uvl, uv=(2, 1))
        panel_verts.append((k, i, vs))
    for col in np.linspace(-0.7, 0.7, 4):
        a = ac + span * col
        pts = [kz_pts(0.975 - i * 0.068 + dz, 1, 0.006 + (0.006 if dz else 0), a, a)[0] for i in range(5) for dz in (0.0, -0.05)]
        add_tube(lace_bm, pts, 0.0035, seg=4, uvl=luvl)
kusa = mesh_obj('Kusazuri', bm)
solidify(kusa, 0.006)
jitter(kusa, 0.003, scale=12, seed=5)
chip_edges(kusa, 0.02, 14, seed=6)
klace = mesh_obj('KusazuriLacing', lace_bm)


def kusa_weights(p):
    """Upper lames ride the pelvis; lower lames follow the thigh on their side."""
    b = max(0.0, min(1.0, (0.92 - p.z) / 0.30)) * 0.85
    side = math.atan2(p.y - c.y, p.x - c.x)
    sx = math.cos(side)
    w = {'Hips': 1 - b}
    if abs(sx) < 0.25:
        w['LeftUpLeg'] = b / 2; w['RightUpLeg'] = b / 2
    else:
        w['LeftUpLeg' if sx > 0 else 'RightUpLeg'] = b
    return w


done(kusa, 'M_Lacquer', kusa_weights)
done(klace, 'M_Lacing', kusa_weights)

# --- sode: large lamellar shoulder guards on the outer upper arm (top of the arm in T pose)
SODE_AXIS = Vector((0, 0.03, 1.39))
bm, uvl = new_bm()
lace_bm, luvl = new_bm()
for sx in (1, -1):
    for i in range(7):
        x0 = 0.175 + i * 0.042
        rows = []
        for dx in (0.0, 0.012, 0.045, 0.054):
            x = x0 + dx
            ca, ra = SODE_AXIS, 0.07
            Rc = 0.17
            lift = ra + 0.055 + i * 0.006 + (0.006 if dx == 0.0 else 0.0)
            cen = Vector((0, ca.y, ca.z + lift - Rc))
            row = []
            for k in range(11):
                ang = (k / 10 - 0.5) * 1.25 + (0.08 if sx > 0 else -0.08) * 0
                row.append(Vector((sx * x, cen.y + math.sin(ang) * Rc, cen.z + math.cos(ang) * Rc)))
            rows.append(row)
        grid(bm, rows, uvl=uvl, uv=(2, 1))
    for k in (-0.45, -0.15, 0.15, 0.45):
        ang = k * 1.25
        pts = []
        for i in range(7):
            x = 0.175 + i * 0.042 + 0.03
            ca, ra = SODE_AXIS, 0.07
            lift = ra + 0.06 + i * 0.006
            cen = Vector((0, ca.y, ca.z + lift - 0.17))
            pts.append(Vector((sx * x, cen.y + math.sin(ang) * 0.173, cen.z + math.cos(ang) * 0.173)))
        add_tube(lace_bm, pts, 0.0035, seg=4, uvl=luvl)
sode = mesh_obj('Sode', bm)
solidify(sode, 0.006)
jitter(sode, 0.004, scale=10, seed=8)
chip_edges(sode, 0.025, 12, seed=9)
slace = mesh_obj('SodeLacing', lace_bm)


def sode_w(p):
    s = 'Left' if p.x > 0 else 'Right'
    t = max(0.0, min(1.0, (abs(p.x) - 0.17) / 0.1))
    return {s + 'Shoulder': 0.5 * (1 - t), s + 'Arm': 0.5 + 0.5 * t}


done(sode, 'M_Lacquer', sode_w)
done(slace, 'M_Lacing', sode_w)

# --- kote: fitted cloth sleeve, splints along the back of the forearm, tekko over the hand
kote = shell(bd, (AX > 0.47) & (AX < 0.765) & (Z > 1.2), lambda p, n: 0.02 + 0.004 * math.sin(abs(p.x) * 120), 'Kote', relax=6)
solidify(kote, 0.004)
done(kote, 'M_ClothDark')
bm, uvl = new_bm()
for sx in (1, -1):
    for ang in (-0.42, 0.0, 0.42):
        rows = []
        for x in np.linspace(0.5, 0.74, 7):
            ca, ra = bd.arm_axis(sx * x, sx)
            rr = ra + 0.03
            row = []
            for w in (-0.016, 0.0, 0.016):
                a = math.pi / 2 + ang + w / rr
                row.append(Vector((sx * x, ca.y + math.cos(a) * rr * 1.05, ca.z + math.sin(a) * rr + 0.004 * (w == 0.0))))
            rows.append(row)
        grid(bm, rows, uvl=uvl)
    # tekko: hand plate
    ca, ra = bd.arm_axis(sx * 0.79, sx)
    rows = []
    for x in np.linspace(0.765, 0.835, 4):
        rows.append([Vector((sx * x, ca.y + math.sin(a) * 0.045, ca.z + 0.012 + math.cos(a) * 0.03)) for a in np.linspace(-1.0, 1.0, 7)])
    grid(bm, rows, uvl=uvl)
splint = mesh_obj('KoteSplints', bm)
solidify(splint, 0.004)
jitter(splint, 0.002, scale=20, seed=10)
done(splint, 'M_Metal', 'transfer', k=10, allowed=['LeftForeArm', 'RightForeArm', 'LeftHand', 'RightHand'])

# --- suneate: shin splints over the kyahan
bm, uvl = new_bm()
for sx in (1, -1):
    for ang in (-0.42, -0.25, -0.08):
        rows = []
        for z in np.linspace(0.12, 0.33, 6):
            c2, r2 = bd.ring(z, sel=X * sx > 0, nb=48, margin=0.022)
            row = []
            for w in (-0.017, 0.0, 0.017):
                a = (ang if sx > 0 else -0.5 - ang) + w / 0.07 / TAU
                row.append(ring_pts(c2, r2, z, 1, add=0.004 * (w == 0.0), a0=a, a1=a, closed=False)[0])
            rows.append(row)
        grid(bm, rows, uvl=uvl)
sune = mesh_obj('Suneate', bm)
solidify(sune, 0.005)
jitter(sune, 0.002, scale=20, seed=11)
done(sune, 'M_Metal', 'transfer', k=10, allowed=['LeftLeg', 'RightLeg'])

# ======================================================================= KASA
HEAD_C = Vector((0.0, -0.005, 1.655))
bm, uvl = new_bm()
prof = []
R = 0.34
for i in range(48):
    rr = R * i / 47
    z = 1.81 - 0.60 * rr + 0.32 * rr * rr
    z += 0.0035 * (1 - abs(math.sin(rr * math.pi / 0.021)))  # bound straw rings
    prof.append((rr, z))
rows = []
NK = 128
for (rr, z) in prof:
    row = []
    for k in range(NK):
        a = k / NK * TAU
        dmg = 0.0
        if rr > R * 0.92:  # frayed, broken rim
            dmg = 0.02 * max(0.0, noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, 1.3)))) + 0.006 * random.random()
        q = rr - dmg * (rr - R * 0.92) / (R * 0.08)
        row.append(Vector((HEAD_C.x + math.cos(a) * q, HEAD_C.y + math.sin(a) * q, z)))
    rows.append(row)
grid(bm, rows, closed_u=True, uvl=uvl, uv=(24, 6))
# knob at the apex
add_tube(bm, [Vector((HEAD_C.x, HEAD_C.y, 1.80)), Vector((HEAD_C.x, HEAD_C.y, 1.83))], lambda t: 0.018 * (1 - 0.6 * t), seg=12, uvl=uvl)
kasa = mesh_obj('Kasa', bm)
solidify(kasa, 0.008)
# inner head ring + struts + chin cord
bm, uvl = new_bm()
ring = [HEAD_C + Vector((math.cos(a) * 0.088, math.sin(a) * 0.105 - 0.005, 0.0)) for a in np.linspace(0, TAU, 33)]
add_tube(bm, ring, 0.008, seg=6, uvl=uvl)
for a in np.linspace(0, TAU, 7)[:-1]:
    p0 = HEAD_C + Vector((math.cos(a) * 0.088, math.sin(a) * 0.105, 0.0))
    rr = 0.13
    p1 = Vector((HEAD_C.x + math.cos(a) * rr, HEAD_C.y + math.sin(a) * rr, 1.81 - 0.6 * rr + 0.32 * rr * rr - 0.008))
    add_tube(bm, [p0, p1], 0.004, seg=5, uvl=uvl)
for sx in (1, -1):
    pts = [Vector((sx * 0.088, 0.0, 1.655)), Vector((sx * 0.092, -0.02, 1.60)), Vector((sx * 0.08, -0.045, 1.54)),
           Vector((sx * 0.055, -0.06, 1.49)), Vector((sx * 0.02, -0.07, 1.465)), Vector((0.0, -0.072, 1.462))]
    add_tube(bm, pts, 0.0045, seg=5, uvl=uvl)
kasa_in = mesh_obj('KasaCord', bm)
tilt = Matrix.Translation(HEAD_C) @ Matrix.Rotation(math.radians(9), 4, 'X') @ Matrix.Translation(-HEAD_C)
kasa.data.transform(tilt)
for v in kasa_in.data.vertices:
    if v.co.z > 1.62:
        v.co = tilt @ v.co
done(kasa, 'M_Straw', {'Head': 1.0})
done(kasa_in, 'M_Rope', {'Head': 1.0})

# ======================================================================= SWORDS
def sword(bm, uvl, L, T, sori, scale=1.0, saya=True, blade=True, hilt=True):
    """Built along +X from the tsuba (x=0); edge on +Z (worn edge-up), spine curving to -Z."""
    cz = lambda x: -sori * (x / L) ** 2
    parts = {}
    if blade:
        rows = []
        for i in range(40):
            x = 0.03 + (L - 0.03) * i / 39
            u = i / 39
            w = (0.031 - 0.008 * u) * scale
            t = (0.0072 - 0.003 * u) * scale
            if x > L - 0.05:  # kissaki: edge sweeps up to the point
                k = (x - (L - 0.05)) / 0.05
                w *= (1 - k ** 1.6) + 0.02
                t *= (1 - k) + 0.05
            z = cz(x)
            sec = [(0, w / 2), (t / 2, w * 0.15), (t * 0.42, -w / 2), (0, -w / 2 - 0.0015), (-t * 0.42, -w / 2), (-t / 2, w * 0.15)]
            rows.append([Vector((x, a, z + b)) for a, b in sec])
        vs, f = grid(bm['blade'], rows, closed_u=True, uvl=uvl['blade'], uv=(1, 8))
        bm['blade'].faces.new(vs[-1])
        # habaki
        add_box(bm['blade'], Matrix.Translation((0.016, 0, 0)), (0.03, 0.011 * scale, 0.036 * scale), uvl['blade'])
    if hilt:
        H = bm['hilt']; hu = uvl['hilt']
        # tsuba: thick oval guard with a raised rim
        rows = []
        for (rr, xx) in ((0.0, 0.0), (0.040, 0.0), (0.042, -0.002), (0.042, -0.006), (0.040, -0.008), (0.0, -0.008)):
            rows.append([Vector((xx, math.cos(a) * rr * scale * 0.92, math.sin(a) * rr * scale)) for a in np.linspace(0, TAU, 33)[:-1]])
        grid(H, rows, closed_u=True, uvl=hu)
        for xx in (0.002, -0.0105):
            add_box(H, Matrix.Translation((xx, 0, 0)), (0.003, 0.02 * scale, 0.034 * scale), hu)  # seppa
        # tsuka core
        TL = T
        core = lambda u: (0.0125 + 0.0012 * math.sin(u * math.pi)) * scale
        rows = []
        for u in np.linspace(0, 1, 14):
            x = -0.012 - TL * u
            rows.append([Vector((x, math.cos(a) * core(u) * 0.85, math.sin(a) * core(u) * 1.15 + cz(-x) * 0.3)) for a in np.linspace(0, TAU, 17)[:-1]])
        vs, f = grid(H, rows, closed_u=True, uvl=hu)
        H.faces.new(vs[-1])
        # fuchi + kashira
        for (x0, ln) in ((-0.012, 0.012), (-0.012 - TL, 0.014)):
            add_tube(H, [Vector((x0, 0, 0)), Vector((x0 - ln, 0, 0))], lambda t: core(0) * 1.18, seg=16, uvl=hu)
        # ito: crossing wraps forming the diamond pattern
        W = bm['wrap']; wu = uvl['wrap']
        turns = int(TL / 0.026)
        for sgn in (1, -1):
            for s0 in (0.0, 0.5):
                pts = []
                for i in range(turns * 16 + 1):
                    u = i / (turns * 16)
                    ph = (s0 + sgn * u * turns) * TAU
                    rr = core(u) * 1.12
                    pts.append(Vector((-0.024 - (TL - 0.028) * u, math.cos(ph) * rr * 0.85, math.sin(ph) * rr * 1.15)))
                add_tube(W, pts, 0.0028 * scale, seg=4, uvl=wu, cap=False)
    if saya:
        S = bm['saya']; su = uvl['saya']
        rows = []
        for i in range(30):
            x = 0.004 + (L + 0.035) * i / 29
            u = i / 29
            ry, rz = (0.0135 - 0.002 * u) * scale, (0.021 - 0.004 * u) * scale
            rows.append([Vector((x, math.cos(a) * ry, cz(x) + math.sin(a) * rz)) for a in np.linspace(0, TAU, 17)[:-1]])
        vs, f = grid(S, rows, closed_u=True, uvl=su, uv=(1, 6))
        S.faces.new(vs[-1])
        add_tube(S, [Vector((0.004, 0, 0)), Vector((0.03, 0, 0))], lambda t: 0.0235 * scale, seg=16, uvl=su)  # koiguchi
        add_tube(S, [Vector((L + 0.01, 0, cz(L))), Vector((L + 0.04, 0, cz(L + 0.04)))], lambda t: 0.019 * scale, seg=16, uvl=su)  # kojiri
        add_box(S, Matrix.Translation((0.11, -0.016 * scale, -0.008)), (0.025, 0.012, 0.012), su)  # kurikata


def place(pos, direction, roll=0.0):
    d = Vector(direction).normalized()
    m = Vector((1, 0, 0)).rotation_difference(d).to_matrix().to_4x4()
    # keep the edge pointing up
    zc = m @ Vector((0, 0, 1))
    fix = Matrix.Rotation(math.atan2(-(m @ Vector((0, 1, 0))).z, zc.z) + roll, 4, 'X')
    return Matrix.Translation(pos) @ m @ fix


def build_sword(prefix, L, T, sori, scale, M):
    out = {}
    bms = {k: new_bm() for k in ('blade', 'hilt', 'wrap', 'saya')}
    sword({k: v[0] for k, v in bms.items()}, {k: v[1] for k, v in bms.items()}, L, T, sori, scale)
    for k, (b, u) in bms.items():
        o = mesh_obj(prefix + '_' + k.capitalize(), b)
        o.data.transform(M)
        out[k] = o
    return out


KAT_POS = Vector((0.245, -0.135, 1.005))
KAT_DIR = Vector((0.13, 0.88, -0.46))
M_kat = place(KAT_POS, KAT_DIR)
WAK_POS = Vector((0.205, -0.165, 1.015))
WAK_DIR = Vector((0.06, 0.93, -0.30))
M_wak = place(WAK_POS, WAK_DIR)
kat = build_sword('Katana', 0.71, 0.26, 0.019, 1.0, M_kat)
wak = build_sword('Wakizashi', 0.50, 0.18, 0.013, 0.92, M_wak)

# sword bones: the drawn katana and its saya get their own bones so they can leave the hip
set_active(rig)
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones
hips = eb[P + 'Hips']
b = eb.new('Katana'); b.head = KAT_POS; b.tail = KAT_POS - KAT_DIR.normalized() * 0.2; b.parent = hips
b.align_roll(M_kat.to_3x3() @ Vector((0, 0, 1)))
b = eb.new('Saya'); b.head = KAT_POS; b.tail = KAT_POS + KAT_DIR.normalized() * 0.3; b.parent = hips
b.align_roll(M_kat.to_3x3() @ Vector((0, 0, 1)))
bpy.ops.object.mode_set(mode='OBJECT')
for k in ('blade', 'hilt', 'wrap'):
    done(kat[k], {'blade': 'M_Steel', 'hilt': 'M_Metal', 'wrap': 'M_Wrap'}[k], {'Katana': 1.0})
done(kat['saya'], 'M_Lacquer', {'Saya': 1.0})
wak['blade'].name = 'Wakizashi_Blade_hidden'
bpy.data.objects.remove(wak['blade'])  # sheathed: never seen
for k in ('hilt', 'wrap', 'saya'):
    done(wak[k], {'hilt': 'M_Metal', 'wrap': 'M_Wrap', 'saya': 'M_LacquerWorn'}[k], {'Hips': 1.0})

# sageo cords tying the saya to the obi
bm, uvl = new_bm()
for M, L in ((M_kat, 0.11), (M_wak, 0.09)):
    p0 = M @ Vector((L, -0.01, -0.012))
    pts = [p0, p0 + Vector((-0.02, -0.03, -0.04)), p0 + Vector((-0.05, -0.06, -0.03)), Vector((0.12, -0.20, 0.95)), Vector((0.05, -0.215, 0.94))]
    add_tube(bm, pts, 0.004, seg=5, uvl=uvl)
sageo = mesh_obj('Sageo', bm)
done(sageo, 'M_Rope', {'Hips': 1.0})


# ======================================================================= CLOTH STRIPS (bone chains)
def strip_chain(name, pts, parent, width, seed, ragged=0.04):
    """Ribbon along pts with a torn lower edge, on its own 4-bone chain."""
    rnd = random.Random(seed)
    set_active(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    nb = 4
    seg = [pts[0].lerp(pts[-1], 0)]
    # resample the path evenly
    import itertools
    L = [0.0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + (b - a).length)
    def at(s):
        s *= L[-1]
        for i in range(len(pts) - 1):
            if L[i + 1] >= s:
                return pts[i].lerp(pts[i + 1], (s - L[i]) / max(L[i + 1] - L[i], 1e-6))
        return pts[-1]
    par = eb[parent]
    names = []
    for i in range(nb):
        b = eb.new(f'{name}_{i}')
        b.head = at(i / nb); b.tail = at((i + 1) / nb); b.parent = par; b.use_connect = i > 0
        b.align_roll(Vector((0, 0, 1)).cross(b.tail - b.head) if abs((b.tail - b.head).normalized().z) < 0.9 else Vector((1, 0, 0)))
        par = b; names.append(b.name)
    bpy.ops.object.mode_set(mode='OBJECT')
    bm, uvl = new_bm()
    rows = []
    NS = 18
    for j in range(NS + 1):
        s = j / NS
        p = at(s)
        tng = (at(min(s + 0.02, 1)) - at(max(s - 0.02, 0))).normalized()
        out = Vector((p.x, p.y, 0)).normalized() if Vector((p.x, p.y, 0)).length > 1e-3 else Vector((0, 1, 0))
        side = tng.cross(out).normalized()
        w = width * (1 - 0.25 * s)
        row = []
        for i in range(5):
            u = i / 4 - 0.5
            q = p + side * (u * w) + out * (0.006 * math.sin(u * 6 + s * 9 + seed))
            if j == NS:
                q -= tng * (ragged * rnd.random())
            row.append(q)
        rows.append(row)
    grid(bm, rows, uvl=uvl, uv=(1, 3))
    o = mesh_obj(name, bm)
    solidify(o, 0.003, offset=0)
    # weights: smooth blend along the chain
    o.vertex_groups.clear()
    gs = [o.vertex_groups.new(name=n) for n in names]
    gp = o.vertex_groups.new(name=parent)
    for v in o.data.vertices:
        # closest path parameter
        best, bs = 1e9, 0
        for k in range(41):
            d = (at(k / 40) - v.co).length
            if d < best:
                best, bs = d, k / 40
        f = bs * nb - 0.5
        if f < 0:
            gp.add([v.index], -f * 0.8, 'REPLACE'); gs[0].add([v.index], 1 + f * 0.8, 'REPLACE')
        else:
            i0 = min(int(f), nb - 1); i1 = min(i0 + 1, nb - 1); t = f - int(f)
            gs[i0].add([v.index], 1 - t if i1 != i0 else 1.0, 'REPLACE')
            if i1 != i0:
                gs[i1].add([v.index], t, 'ADD')
    return o


for k, xo in enumerate((-0.10, 0.0, 0.095)):
    pts = [Vector((xo, 0.185, 1.40)), Vector((xo * 1.05, 0.205, 1.15)), Vector((xo * 1.1, 0.24, 0.95)),
           Vector((xo * 1.15, 0.30, 0.70)), Vector((xo * 1.2, 0.33, 0.48 + 0.05 * k))]
    o = strip_chain(f'Strip{k}', pts, P + 'Spine2', 0.11 - 0.015 * k, seed=k + 1)
    attach(o, rig, MAT['M_ClothDark']); parts.append(o.name)
for k, xo in enumerate((-0.10, -0.06)):
    pts = [Vector((xo, -0.215, 0.975)), Vector((xo - 0.01, -0.24, 0.85)), Vector((xo - 0.02, -0.29, 0.70)), Vector((xo - 0.03, -0.31, 0.55 + 0.06 * k))]
    o = strip_chain(f'Sash{k}', pts, P + 'Hips', 0.06, seed=10 + k, ragged=0.02)
    attach(o, rig, MAT['M_Wrap']); parts.append(o.name)

# ======================================================================= hide what clothing covers
covered = (Z < 1.43) & ~((AX > 0.76) & (Z > 1.25))  # everything below the neck except the hands
bm = bmesh.new(); bm.from_mesh(body.data)
bm.verts.ensure_lookup_table()
keepmask = ~covered
for v in bm.verts:
    pass
inner = covered & ~((AX > 0.72) & (Z > 1.25)) & (Z > 0.0)
dead = [f for f in bm.faces if all(inner[v.index] for v in f.verts)]
# keep a margin under the clothes edges: drop only faces fully inside a 2 cm eroded region
bmesh.ops.delete(bm, geom=dead, context='FACES')
bm.to_mesh(body.data); bm.free()
smooth(body)

# ======================================================================= slimmer, outfit included
# body and everything skinned to it thin out together around the bone axes, so the armour, clothes and
# sandals shrink in proportion and stay where they sat. Rigid parts (swords, cords) and the cloth strips
# on their own bone chains are not squeezed: they move with the surface they hang from, bones included.
def own_bones(o):
    return [g.name for g in o.vertex_groups if not g.name.startswith(P) and g.name in rig.data.bones]

RIGID = ('Katana', 'Wakizashi', 'Sageo', 'Strip', 'Sash')
meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.vertex_groups]
soft = [o for o in meshes if not o.name.startswith(RIGID)]
olds, news = [], []
for o in soft:
    v0, v1 = slim_mesh(o, rig, OUTFIT_SLIM, feet=True, prefix=P)
    mw = o.matrix_world
    olds += [mw @ Vector(p) for p in v0]; news += [mw @ Vector(p) for p in v1]
kd = kdtree.KDTree(len(olds))
for i, p in enumerate(olds):
    kd.insert(p, i)
kd.balance()


def surface_shift(p):
    return news[kd.find(p)[1]] - olds[kd.find(p)[1]]


def anchor(o):
    if o.name.startswith(('Katana', 'Sageo')):
        return rig.data.bones['Katana'].head_local.copy()
    if o.name.startswith('Wakizashi'):
        return WAK_POS.copy()
    roots = [rig.data.bones[n] for n in own_bones(o) if rig.data.bones[n].parent and rig.data.bones[n].parent.name.startswith(P)]
    if roots:
        return roots[0].head_local.copy()
    return sum((o.matrix_world @ v.co for v in o.data.vertices), Vector()) / len(o.data.vertices)


moved = {}
for o in [o for o in meshes if o.name.startswith(RIGID)]:
    d = surface_shift(anchor(o))
    o.data.transform(Matrix.Translation(o.matrix_world.inverted().to_3x3() @ d))
    o.data.update()
    for n in own_bones(o):
        moved.setdefault(n, d)
set_active(rig)
bpy.ops.object.mode_set(mode='EDIT')
for n, d in moved.items():
    eb = rig.data.edit_bones[n]
    eb.head += d; eb.tail += d
bpy.ops.object.mode_set(mode='OBJECT')
print('SLIM2 moved', {n: round(d.length, 3) for n, d in moved.items()}, flush=True)

# tidy: limit to 4 weights everywhere and normalise (three.js skins with 4 influences)
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    set_active(o)
    bpy.ops.object.vertex_group_limit_total(limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
save_blend(stage('02_outfit'))
report(stage='02', parts=parts, meshes=len([o for o in bpy.data.objects if o.type == 'MESH']),
       verts=sum(len(o.data.vertices) for o in bpy.data.objects if o.type == 'MESH'))
