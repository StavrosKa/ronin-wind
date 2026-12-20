"""Stage 4: actions for the GLB.
  Idle  - Mixamo idle (breathing, weight shift) + cloth sway on the strip/sash chains
  Walk  - Mixamo walk + trailing, bouncing cloth
  Draw  - katana draw, chudan-no-kamae, noto (resheath); arms solved with IK and baked to plain keys,
          katana bone follows the right hand rigidly between grab and release
  Wind  - idle body, strong gusting cloth
All actions are ordinary bone keys (rotation/location); constraints are removed before export.

blender -b --factory-startup -P blender/04_animate.py
"""
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix, Quaternion, Euler

open_blend(stage('03_materials'))
P = 'mixamorig:'
sc = bpy.context.scene
sc.render.fps = 30
rig = bpy.data.objects['Rig']
ad = rig.animation_data_create()
for t in list(ad.nla_tracks):
    ad.nla_tracks.remove(t)
for o in bpy.data.objects:  # skip mesh evaluation while baking
    if o.type == 'MESH':
        o.hide_viewport = True
for a in list(bpy.data.actions):
    if a.name not in ('Idle', 'Walk'):
        bpy.data.actions.remove(a)
IDLE, WALK = bpy.data.actions['Idle'], bpy.data.actions['Walk']
REST = {b.name: b.matrix_local.copy() for b in rig.data.bones}
ORDER = []
def _walk(b):
    ORDER.append(b.name)
    for c in b.children:
        _walk(c)
for b in rig.data.bones:
    if b.parent is None:
        _walk(b)
CLOTH = [b.name for b in rig.data.bones if b.name.startswith(('Strip', 'Sash'))]


def assign(action):
    ad.action = action
    if action.slots:
        ad.action_slot = action.slots[0]


def basis_from_pose(M):
    """Armature-space pose matrices -> local basis matrices (pure math, no depsgraph)."""
    out = {}
    for n in ORDER:
        b = rig.data.bones[n]
        if b.parent:
            p = b.parent.name
            out[n] = (REST[n].inverted() @ REST[p]) @ M[p].inverted() @ M[n]
        else:
            out[n] = REST[n].inverted() @ M[n]
    return out


def key_basis(pb, m, f):
    loc, rot, _ = m.decompose()
    pb.rotation_mode = 'QUATERNION'
    pb.location = loc
    pb.rotation_quaternion = rot
    pb.keyframe_insert('location', frame=f, group=pb.name)
    pb.keyframe_insert('rotation_quaternion', frame=f, group=pb.name)


def frame_range(a):
    return int(a.frame_range[0]), int(a.frame_range[1])


# ------------------------------------------------------------------ cloth: sway keys on the chains
def cloth_keys(action, length, amp, freq_cycles, trail=0.0, gust=0.0, seed=0.0):
    assign(action)
    for n in CLOTH:
        pb = rig.pose.bones[n]
        i = int(n.split('_')[1])
        k = hash(n.split('_')[0]) % 7 * 0.9 + seed
        for f in range(0, length + 1, 2):
            t = f / length * TAU
            g = 1.0 + gust * (0.5 + 0.5 * math.sin(t * 1 + k))
            ph = t * freq_cycles - i * 0.9 + k
            # swing out/back (local X) and side to side (local Z); grows down the chain
            ax = (amp * math.sin(ph) * g + trail) * (0.6 + 0.4 * i)
            az = amp * 0.6 * math.sin(ph * 0.5 + k * 2 + i * 0.4) * g * (0.5 + 0.5 * i)
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = Euler((ax, 0.0, az)).to_quaternion()
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)


TAU = 2 * math.pi
il = frame_range(IDLE)[1]
wl = frame_range(WALK)[1]
cloth_keys(IDLE, il, 0.05, 1)
cloth_keys(WALK, wl, 0.11, 2, trail=-0.10)

# ------------------------------------------------------------------ Wind: idle body, gusting cloth
WIND = IDLE.copy(); WIND.name = 'Wind'
bags = [cb for l in WIND.layers for s in l.strips for cb in s.channelbags]
for cb in bags:
    for fc in list(cb.fcurves):
        if any(f'"{n}"' in fc.data_path for n in CLOTH):
            cb.fcurves.remove(fc)
cloth_keys(WIND, il * 3, 0.22, 7, trail=-0.35, gust=0.8, seed=1.3)
# the body clip is 3x shorter than the cloth loop: repeat it so the action loops seamlessly
for cb in bags:
    for fc in cb.fcurves:
        if any(f'"{n}"' in fc.data_path for n in CLOTH):
            continue
        keys = [(k.co[0], k.co[1]) for k in fc.keyframe_points]
        for rep in (1, 2):
            for x, y in keys:
                if x > 0:
                    fc.keyframe_points.insert(x + rep * il, y, options={'FAST'})
        fc.update()

# ------------------------------------------------------------------ Draw
def smooth01(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def span(f, a, b):
    return smooth01((f - a) / (b - a))


def frame_from(x, z, origin):
    """Orthonormal frame with X along x and Z as close to z as possible."""
    x = x.normalized()
    y = z.cross(x).normalized()
    z = x.cross(y)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = origin
    return m


def lerp_frame(a, b, t):
    la, ra, _ = a.decompose(); lb, rb, _ = b.decompose()
    return Matrix.LocRotScale(la.lerp(lb, t), ra.slerp(rb, t), None)


KB0 = REST['Katana']            # katana bone rest (armature space)
SB0 = REST['Saya']
blade_dir = -(KB0.to_3x3().col[1]).normalized()  # bone points to the hilt; the blade runs the other way
edge0 = KB0.to_3x3().col[2]
K0 = frame_from(blade_dir, edge0, KB0.translation)  # katana frame: X blade, Z edge (up when sheathed)
C = K0.inverted() @ KB0           # katana frame -> bone matrix
CS = K0.inverted() @ SB0
BLADE = 0.72
# chudan-no-kamae: tsuba in front of the navel, blade rising to throat height, edge down
# mid-swing: blade sweeping out to the left side, level, edge leading forward
K_MID = frame_from(Vector((0.85, -0.45, 0.12)), Vector((-0.35, -0.9, -0.2)), Vector((0.22, -0.42, 1.18)))
K_KAMAE = frame_from(Vector((0.0, -0.86, 0.50)), Vector((0, -0.5, -0.86)), Vector((-0.02, -0.40, 1.10)))
# release point after the draw (tip just leaving the koiguchi) and the resheath entry (mirror)
K_OUT = K0 @ Matrix.Translation((-0.50, 0, 0))
GRIP_R = Matrix.Translation((-0.06, 0, 0))   # right hand on the tsuka, by the tsuba
GRIP_L = Matrix.Translation((-0.205, 0, 0))  # left hand at the kashira end
SAYA_L = Matrix.Translation((0.07, 0, 0))    # left hand on the saya behind the koiguchi
LEN = 182
KEYS = dict(reach=(8, 30), grip=30, draw=(40, 64), kamae=(64, 84), hold=(84, 118), noto=(118, 140), sheathe=(140, 162), back=(162, 180))


def katana_frame(f, H):
    """Katana frame and saya slide for frame f; H = pelvis motion (sheathed poses ride the hips)."""
    K0h = H @ K0
    K_OUT = K0h @ Matrix.Translation((-0.50, 0, 0))
    d0, d1 = KEYS['draw']; k0, k1 = KEYS['kamae']; n0, n1 = KEYS['noto']; s0, s1 = KEYS['sheathe']
    slide = 0.0
    if f < d0 or f >= s1:
        return K0h, 0.0
    if f < d1:
        t = span(f, d0, d1)
        return K0h @ Matrix.Translation((-0.50 * t, 0, 0)), 0.20 * t
    if f < k1:
        t = span(f, k0, k1)
        a = lerp_frame(K_OUT, K_MID, min(t * 2, 1)) if t < 0.5 else lerp_frame(K_MID, K_KAMAE, (t - 0.5) * 2)
        return a, 0.20 * (1 - t)
    if f < n0:
        breath = 0.012 * math.sin((f - k1) / 30 * TAU * 0.5)
        m = K_KAMAE.copy(); m.translation.z += breath
        return m, 0.0
    if f < n1:
        t = span(f, n0, n1)
        a = lerp_frame(K_KAMAE, K_MID, min(t * 2, 1)) if t < 0.5 else lerp_frame(K_MID, K_OUT, (t - 0.5) * 2)
        return a, 0.20 * t
    t = span(f, s0, s1)
    return K0h @ Matrix.Translation((-0.50 * (1 - t), 0, 0)), 0.20 * (1 - t)


def hand_frame(grip, side):
    """Wrist frame for a hand gripping at 'grip' (armature space): fingers wrap across the handle,
    thumb toward the blade, palm against it. Built from the T-rest hand frame of that side."""
    g = grip.to_3x3()
    X, Yk, Zk = g.col[0], g.col[1], g.col[2]
    th = X
    pn = (-Zk * 0.6 + (Yk if side == 'Left' else -Yk) * 0.8).normalized()
    if side == 'Right':
        F = pn.cross(th).normalized()
        rest_F, rest_T, rest_P = Vector((-1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, -1))
    else:
        F = th.cross(pn).normalized()
        rest_F, rest_T, rest_P = Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, -1))
    th = pn.cross(F) if side == 'Right' else F.cross(pn)
    A = Matrix((rest_F, rest_T, rest_P)).transposed()
    Bm = Matrix((F, th.normalized(), pn)).transposed()
    G = Bm @ A.inverted()
    R = G @ REST[P + side + 'Hand'].to_3x3()
    wrist = grip.translation - F * 0.075 - pn * 0.03
    m = R.to_4x4(); m.translation = wrist
    return m


def palm_target(grip, side):
    """Where the palm centre should sit for that grip: against the handle, on the palm side."""
    g = grip.to_3x3()
    pn = (-g.col[2] * 0.6 + (g.col[1] if side == 'Left' else -g.col[1]) * 0.8).normalized()
    return grip.translation - pn * 0.025


def palm_point(M, side):
    return (M[P + side + 'Hand'].translation + M[P + side + 'HandMiddle1'].translation) / 2


# IK rig (temporary)
targets = {}
for side in ('Left', 'Right'):
    e = bpy.data.objects.new('IK_' + side, None); link(e); targets[side] = e
    pole = bpy.data.objects.new('Pole_' + side, None); link(pole)
    sx = 1 if side == 'Left' else -1
    pole.location = (sx * 0.55, 0.45, 0.85)
    c = rig.pose.bones[P + side + 'ForeArm'].constraints.new('IK')
    c.target = e; c.pole_target = pole; c.chain_count = 2; c.pole_angle = 0.0; c.use_stretch = False
for side in ('Left', 'Right'):
    rig.pose.bones[P + side + 'ForeArm'].constraints[0].influence = 0.0

assign(IDLE)
CURL = {'Index': (0.9, 1.1, 0.8), 'Middle': (1.0, 1.2, 0.8), 'Ring': (1.05, 1.2, 0.8), 'Pinky': (1.1, 1.2, 0.8), 'Thumb': (0.3, 0.5, 0.4)}
POSE = []
offset = None
for f in range(LEN + 1):
    sc.frame_set(f % il)
    # torso turns left and leans in while reaching across; settles square in kamae
    r0, r1 = KEYS['reach']
    turn = 0.32 * span(f, r0, r1) * (1 - span(f, KEYS['kamae'][0], KEYS['kamae'][1])) \
        + 0.32 * span(f, KEYS['noto'][1] - 6, KEYS['sheathe'][0]) * (1 - span(f, KEYS['back'][0], KEYS['back'][1]))
    crouch = 0.05 * (span(f, r0, r1) * (1 - span(f, KEYS['back'][0], KEYS['back'][1])))
    bpy.context.view_layer.update()
    for n in ('Spine', 'Spine1', 'Spine2'):
        pb = rig.pose.bones[P + n]
        R = pb.matrix.to_3x3()
        axis_z = R.inverted() @ Vector((0, 0, 1))
        axis_x = R.inverted() @ Vector((1, 0, 0))
        pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion(axis_z, turn / 3) @ Quaternion(axis_x, crouch)
    bpy.context.view_layer.update()
    # targets
    H = rig.pose.bones[P + 'Hips'].matrix @ REST[P + 'Hips'].inverted()
    K, slide = katana_frame(f, H)
    saya = H @ K0 @ Matrix.Translation((slide, 0, 0))
    wR = hand_frame(K @ GRIP_R, 'Right')
    lk0, lk1 = KEYS['kamae']; ln0, ln1 = KEYS['noto']
    on_tsuka = span(f, lk0 + 6, lk1) * (1 - span(f, ln0, ln0 + 10))
    wL_saya = hand_frame(saya @ SAYA_L @ Matrix.Rotation(math.pi, 4, 'X'), 'Left')
    wL = lerp_frame(wL_saya, hand_frame(K @ GRIP_L, 'Left'), on_tsuka)
    inflR = span(f, r0, r1) * (1 - span(f, *KEYS['back']))
    inflL = span(f, r0 + 2, r1 - 4) * (1 - span(f, KEYS['back'][0] - 4, KEYS['back'][1] - 2))
    # the wrist target is an estimate; measure where the palm really lands and re-aim the IK until it is on the handle
    pR = palm_target(K @ GRIP_R, 'Right')
    pL = palm_target(saya @ SAYA_L @ Matrix.Rotation(math.pi, 4, 'X'), 'Left').lerp(palm_target(K @ GRIP_L, 'Left'), on_tsuka)
    corr = {'Right': Vector(), 'Left': Vector()}
    for it in range(4):
        targets['Right'].location = rig.matrix_world @ (wR.translation + corr['Right'])
        targets['Left'].location = rig.matrix_world @ (wL.translation + corr['Left'])
        rig.pose.bones[P + 'RightForeArm'].constraints[0].influence = inflR
        rig.pose.bones[P + 'LeftForeArm'].constraints[0].influence = inflL
        bpy.context.view_layer.update()
        M = {pb.name: pb.matrix.copy() for pb in rig.pose.bones}
        M0 = dict(M)
        # hands: blend the idle orientation into the grip orientation, keep the IK wrist position
        for side, w, infl in (('Right', wR, inflR), ('Left', wL, inflL)):
            n = P + side + 'Hand'
            cur = M[n]
            l, r, _ = cur.decompose()
            M[n] = Matrix.LocRotScale(l, r.slerp(w.to_quaternion(), infl), None)
            # fingers curl around the grip: children follow the new hand frame
            for b in sorted(rig.data.bones[n].children_recursive, key=lambda b: len(b.parent_recursive)):
                par = b.parent.name
                local = M0[par].inverted() @ M0[b.name]
                nm = b.name[len(P + side + 'Hand'):]
                fam = ''.join(ch for ch in nm if ch.isalpha())
                j = int(nm[-1]) - 1 if nm[-1].isdigit() else 0
                curl = CURL.get(fam, (0, 0, 0))[min(j, 2)] * infl
                M[b.name] = M[par] @ local @ Matrix.Rotation(curl, 4, 'X')
        # only once the arm is mostly on IK: at low influence a moved target barely moves the hand and would run away
        for side, want, infl in (('Right', pR, inflR), ('Left', pL, inflL)):
            corr[side] += (want - palm_point(M, side)) * max(0.0, min(1.0, infl * 2 - 1))
    # katana follows the right hand rigidly from the grab to the release
    g = KEYS['grip']; rel = KEYS['sheathe'][1]
    if f == g:
        offset = M[P + 'RightHand'].inverted() @ (K @ C)
    if g <= f < rel and offset is not None:
        M['Katana'] = M[P + 'RightHand'] @ offset
    else:
        M['Katana'] = M[P + 'Hips'] @ REST[P + 'Hips'].inverted() @ (K0 @ C)
    M['Saya'] = saya @ CS
    POSE.append(M)

# release blend so the blade lands back in the saya without a pop
rel = KEYS['sheathe'][1]
for f in range(rel - 6, rel):
    t = (f - (rel - 6)) / 6
    home = POSE[f][P + 'Hips'] @ REST[P + 'Hips'].inverted() @ (K0 @ C)
    POSE[f]['Katana'] = lerp_frame(POSE[f]['Katana'], home, smooth01(t))

for side in ('Left', 'Right'):
    rig.pose.bones[P + side + 'ForeArm'].constraints.remove(rig.pose.bones[P + side + 'ForeArm'].constraints[0])
for o in [o for o in bpy.data.objects if o.name.startswith(('IK_', 'Pole_'))]:
    bpy.data.objects.remove(o)

DRAW = bpy.data.actions.new('Draw')
assign(DRAW)
for f, M in enumerate(POSE):
    B = basis_from_pose(M)
    for n in ORDER:
        if n in CLOTH:
            continue
        key_basis(rig.pose.bones[n], B[n], f)
cloth_keys(DRAW, LEN, 0.07, 3)

# the sword bones sit at rest in every other clip (explicit keys, so no clip inherits a drawn blade)
for a in (IDLE, WALK, WIND):
    assign(a)
    lo, hi = a.frame_range
    for n in ('Katana', 'Saya'):
        pb = rig.pose.bones[n]
        pb.matrix_basis.identity()
        for f in (0, int(round(hi))):
            pb.keyframe_insert('location', frame=f, group=n)
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)

# loop hygiene: the walk/idle keep their own ends; every action gets a fake user and a proper range
for a in (IDLE, WALK, WIND, DRAW):
    a.use_fake_user = True
    a.use_frame_range = True
    lo, hi = a.frame_range
    a.frame_start, a.frame_end = 0, hi

ad.action = None
for pb in rig.pose.bones:
    pb.matrix_basis.identity()
for o in bpy.data.objects:
    if o.type == 'MESH':
        o.hide_viewport = False
save_blend(stage('04_animate'))
report(stage='04', actions={a.name: list(a.frame_range) for a in bpy.data.actions})
