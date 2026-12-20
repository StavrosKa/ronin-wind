"""Stage 1: realistic body + Mixamo skeleton fitted to it, body re-posed into the skeleton's T rest.

Body: Blender Studio "Human Base Meshes" realistic male (CC0), extracted to source/base_body.blend.
Skeleton + Idle/Walk clips: Mixamo rig from three.js's Soldier.glb, fetched to source/mixamo_soldier_anims.glb on first run.
Fit: joints are measured on the A-posed body, bones keep the Mixamo rest orientation (so the
Mixamo clips transfer unchanged), the body is skinned in A pose, posed into T and frozen there.

blender -b --factory-startup -P blender/01_rig.py
"""
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix
import numpy as np

P = 'mixamorig:'
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------------------------------------------------------- body
with bpy.data.libraries.load(os.path.join(HERE, 'source', 'base_body.blend')) as (fr, to):
    to.objects = ['Body']
body = link(to.objects[0])
V = np.array([v.co[:] for v in body.data.vertices])

# ---------------------------------------------------------------- Mixamo skeleton + clips
# Mixamo terms forbid redistributing the raw file, so it is fetched (pinned + hash-checked), not committed.
SOLDIER = os.path.join(HERE, 'source', 'mixamo_soldier_anims.glb')
SOLDIER_URL = 'https://raw.githubusercontent.com/mrdoob/three.js/r187/examples/models/gltf/Soldier.glb'
SOLDIER_SHA256 = 'dfb230fc1f942f259dd00281a1186953ad602fc5d69067ce63e24b2aa439736b'
if not os.path.exists(SOLDIER):
    import urllib.request
    print('fetching', SOLDIER_URL, flush=True)
    urllib.request.urlretrieve(SOLDIER_URL, SOLDIER + '.part')
    os.replace(SOLDIER + '.part', SOLDIER)
import hashlib
with open(SOLDIER, 'rb') as f:
    if hashlib.sha256(f.read()).hexdigest() != SOLDIER_SHA256:
        raise SystemExit(f'{SOLDIER}: unexpected contents (sha256 mismatch); delete it to re-fetch')
bpy.ops.import_scene.gltf(filepath=SOLDIER)
arm = bpy.data.objects['Character']
for o in list(bpy.data.objects):
    if o is not arm and o is not body:
        bpy.data.objects.remove(o)
arm.animation_data.action = None
for t in list(arm.animation_data.nla_tracks):  # importer stashes every clip on the NLA; it would leak into the fit
    arm.animation_data.nla_tracks.remove(t)
arm.matrix_world = Matrix.Rotation(math.pi, 4, 'Z') @ arm.matrix_world  # Soldier faces +Y; Blender front is -Y
for pb in arm.pose.bones:  # importer leaves the first clip frame in the pose
    pb.matrix_basis.identity()
set_active(arm)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for a in bpy.data.actions:  # pose locations were in centimetres under the 0.01 object scale
    for fc in fcurves(a):
        if fc.data_path.endswith('location'):
            for k in fc.keyframe_points:
                k.co[1] *= 0.01; k.handle_left[1] *= 0.01; k.handle_right[1] *= 0.01
arm.name = arm.data.name = 'Rig'

R_T = {b.name: b.matrix_local.to_3x3().normalized() for b in arm.data.bones}
H_T = {b.name: b.head_local.copy() for b in arm.data.bones}


# ---------------------------------------------------------------- landmark measurement on the body (A pose)
def slab(p, d, half=0.008, rad=0.07, sel=None):
    p = np.array(p); d = np.array(d) / np.linalg.norm(d)
    W = V if sel is None else V[sel]
    rel = W - p
    t = rel @ d
    perp = np.linalg.norm(rel - np.outer(t, d), axis=1)
    m = (np.abs(t) < half) & (perp < rad)
    return Vector(W[m].mean(0)) if m.sum() > 8 else Vector(p)


def zslice(z, xmin, xmax, half=0.006):
    m = (np.abs(V[:, 2] - z) < half) & (V[:, 0] > xmin) & (V[:, 0] < xmax)
    return Vector(V[m].mean(0))


J = {}
torso = lambda z: zslice(z, -0.15, 0.15)
for name, z, y in [('Hips', 0.95, 0.0), ('Spine', 1.045, 0.01), ('Spine1', 1.155, 0.015), ('Spine2', 1.28, 0.01)]:
    J[name] = Vector((0, y, z))  # spine sits behind the slice centroid
J['Neck'] = Vector((0, zslice(1.445, -0.07, 0.07).y, 1.445))
J['Head'] = Vector((0, J['Neck'].y - 0.005, 1.53))
J['HeadTop'] = Vector((0, J['Head'].y, V[:, 2].max()))

for s, sx in (('Left', 1), ('Right', -1)):
    side = (V[:, 0] * sx) > 0.0
    J[s + 'Shoulder'] = Vector((0.035 * sx, J['Spine2'].y + 0.0, 1.405))
    sh = Vector((0.175 * sx, 0.005, 1.372))
    el0 = Vector((0.312 * sx, 0.02, 1.08))
    armsel = side & (np.abs(V[:, 0]) > 0.2) & (V[:, 2] > 0.55)
    el = slab(el0, el0 - sh, rad=0.06, sel=armsel)
    wr0 = Vector((0.388 * sx, el.y - 0.02, 0.845))
    wr = slab(wr0, wr0 - el, rad=0.045, sel=armsel)
    J[s + 'Arm'] = sh; J[s + 'ForeArm'] = el; J[s + 'Hand'] = wr
    # hand: tip = farthest hand vertex along the forearm direction
    fd = (wr - el).normalized()
    hand = armsel & (((V - np.array(wr)) @ np.array(fd)) > 0)
    HV = V[hand]
    tip = Vector(HV[np.argmax((HV - np.array(wr)) @ np.array(fd))])
    J[s + '_tip'] = tip
    # legs
    J[s + 'UpLeg'] = Vector((0.095 * sx, 0.0, 0.895))
    legsel = side & (V[:, 2] < 0.85)
    kn = zslice(0.48, *sorted((0.0, 0.25 * sx)))
    an = zslice(0.09, *sorted((0.0, 0.25 * sx)))
    J[s + 'Leg'] = kn
    J[s + 'Foot'] = Vector((an.x, an.y + 0.01, 0.085))
    footv = V[side & (V[:, 2] < 0.04)]
    ytip = footv[:, 1].min()
    J[s + 'ToeBase'] = Vector((an.x + 0.012 * sx, ytip + 0.075, 0.025))
    J[s + 'Toe_End'] = Vector((an.x + 0.015 * sx, ytip, 0.02))

    # fingers: carry the soldier's finger layout into the body's hand frame, then centre each joint
    ws = H_T[P + s + 'Hand']; ms = H_T[P + s + 'HandMiddle1']
    tip_s = H_T[P + s + 'HandMiddle3'] + (H_T[P + s + 'HandMiddle3'] - H_T[P + s + 'HandMiddle2']) * 0.9
    e1s = (ms - ws).normalized(); e2s = Vector((0, 0, -1)); e3s = e1s.cross(e2s).normalized(); e2s = e3s.cross(e1s)
    hd = (tip - wr).normalized()
    C = HV - HV.mean(0)
    w_, vecs = np.linalg.eigh(C.T @ C)
    n = Vector(vecs[:, 0]); n = n - hd * n.dot(hd); n.normalize()
    if n.x * sx > 0: n = -n  # palm faces the thigh
    e3b = hd.cross(n).normalized(); n = e3b.cross(hd)
    Ms = Matrix((e1s, e2s, e3s)).transposed(); Mb = Matrix((hd, n, e3b)).transposed()
    Rf = Mb @ Ms.inverted()
    scale = (tip - wr).length / (tip_s - ws).length
    J[s + '_Rf'] = Rf
    fingsel = hand & (((V - np.array(wr)) @ np.array(hd)) > 0.04)
    for b in arm.data.bones:
        nm = b.name[len(P):]
        if nm.startswith(s + 'Hand') and nm != s + 'Hand':
            p0 = wr + Rf @ ((H_T[b.name] - ws) * scale)
            J[nm] = p0
    for nm in list(J):
        if nm.startswith(s + 'Hand') and nm != s + 'Hand' and not nm.endswith('1'):
            par = nm[:-1] + str(int(nm[-1]) - 1)
            if par in J:
                J[nm] = slab(J[nm], J[nm] - J[par], half=0.004, rad=0.011, sel=fingsel)

# ---------------------------------------------------------------- build the A-pose skeleton
CHILD = {}  # main child per bone, for direction/length
for b in arm.data.bones:
    nm = b.name[len(P):]
    kids = [c.name[len(P):] for c in b.children]
    sided = nm.startswith(('Left', 'Right'))
    main = [k for k in kids if sided or not k.startswith(('Left', 'Right'))]
    CHILD[nm] = nm + 'Middle1' if nm.endswith('Hand') else (main[0] if main else None)

TAIL = {'Head': 'HeadTop', 'LeftToeBase': 'LeftToe_End', 'RightToeBase': 'RightToe_End'}


def target_dir(nm):
    if nm in TAIL:
        return (J[TAIL[nm]] - J[nm])
    c = CHILD.get(nm)
    if c and c in J:
        return J[c] - J[nm]
    return None


def min_rot(a, b):
    return a.normalized().rotation_difference(b.normalized()).to_matrix()


R_A, LEN = {}, {}
for b in arm.data.bones:
    nm = b.name[len(P):]
    dT = R_T[b.name].col[1]
    d = target_dir(nm)
    finger = 'Hand' in nm
    side = 'Left' if nm.startswith('Left') else 'Right'
    pre = J[side + '_Rf'] if finger else Matrix.Identity(3)
    if nm.endswith('Foot'):  # keep the Mixamo foot level: the clips assume a flat foot at rest
        R_A[nm] = R_T[b.name].copy(); LEN[nm] = d.length
    elif d is None or d.length < 1e-4:
        par = b.parent.name[len(P):]
        R_A[nm] = R_A[par] @ R_T[b.parent.name].inverted() @ R_T[b.name]
        LEN[nm] = LEN[par] * 0.8
    else:
        R_A[nm] = min_rot(pre @ dT, d) @ pre @ R_T[b.name]
        LEN[nm] = d.length

set_active(arm)
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
    eb.use_connect = False
for eb in arm.data.edit_bones:
    nm = eb.name[len(P):]
    m = R_A[nm].to_4x4(); m.translation = J[nm]
    eb.matrix = m
    eb.length = max(LEN[nm], 0.01)
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------- skin in A, pose to T, freeze
set_active(body)
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.parent_set(type='ARMATURE_AUTO')

bpy.ops.object.mode_set(mode='POSE')
order = []
def walk(b):
    order.append(b.name)
    for c in b.children:
        walk(c)
walk(arm.data.bones[P + 'Hips'])
for name in order:
    pb = arm.pose.bones[name]
    bpy.context.view_layer.update()
    head = pb.head.copy()
    m = R_T[name].to_4x4(); m.translation = head
    pb.matrix = m
bpy.context.view_layer.update()
POSED = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}
bpy.ops.object.mode_set(mode='OBJECT')

dg = bpy.context.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(body.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
old = body.data; body.data = me; me.name = 'Body'
bpy.data.meshes.remove(old)

set_active(arm)
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
    eb.matrix = POSED[eb.name]
    eb.length = max(LEN[eb.name[len(P):]], 0.01)
bpy.ops.object.mode_set(mode='POSE')
for pb in arm.pose.bones:
    pb.matrix_basis.identity()
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------- slimmer build
# each vertex moves toward the axis of the bones it is skinned to, so limbs and torso thin out
# while bone lengths and joint positions stay put; head, hands and feet keep their size
def slim_of(nm):
    if any(k in nm for k in ('Head', 'Hand', 'Foot', 'Toe')):
        return 1.0
    return (1.0 + SLIM) / 2 if 'Neck' in nm else SLIM
inv = body.matrix_world.inverted() @ arm.matrix_world
names = [g.name for g in body.vertex_groups]
bones = {i: arm.data.bones.get(n) for i, n in enumerate(names)}
Vb = np.array([v.co[:] for v in body.data.vertices])
acc = np.zeros_like(Vb); wsum = np.zeros(len(Vb))
for v in body.data.vertices:
    for g in v.groups:
        b = bones.get(g.group)
        if b is None or g.weight <= 0:
            continue
        h = np.array((inv @ b.head_local)[:]); tl = np.array((inv @ b.tail_local)[:])
        d = tl - h; x = Vb[v.index]
        q = h + d * np.clip(np.dot(x - h, d) / max(np.dot(d, d), 1e-9), 0.0, 1.0)
        acc[v.index] += g.weight * (q + slim_of(b.name) * (x - q)); wsum[v.index] += g.weight
has = wsum > 0
Vb[has] = acc[has] / wsum[has, None]
body.data.vertices.foreach_set('co', Vb.ravel())
body.data.update()

for a in bpy.data.actions:
    a.use_fake_user = True
save_blend(stage('01_rig'))
report(stage='01_rig', verts=len(body.data.vertices), groups=len(body.vertex_groups),
       joints={k: [round(x, 3) for x in v] for k, v in J.items() if isinstance(v, Vector)})
