"""Shared helpers for the samurai build scripts (run inside Blender)."""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
STAGES = os.path.join(HERE, '_stages')
os.makedirs(STAGES, exist_ok=True)


def stage(name):
    return os.path.join(STAGES, name + '.blend')


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=path)


def save_blend(path):
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_obj(name, bm, coll=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(bpy.data.objects.new(name, me), coll)


def set_active(o):
    for s in bpy.context.scene.objects:
        if s: s.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def bake_modifiers(o):
    """Apply every modifier of o (no operator context needed)."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    old = o.data
    o.modifiers.clear()
    o.data = me
    me.name = o.name
    if old.users == 0:
        bpy.data.meshes.remove(old)


def smooth(o, angle=None):
    for p in o.data.polygons:
        p.use_smooth = True
    if angle is not None:
        o.data.set_sharp_from_angle(angle=angle)


def fcurves(action):
    """All fcurves of an action (Blender 5 layered actions)."""
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                out += list(cb.fcurves)
    return out


def report(**kw):
    import json
    print('REPORT ' + json.dumps(kw, default=str))

SLIM = 0.80        # body thickness around the bone axes, applied to the bare body (01_rig)
OUTFIT_SLIM = 0.88 # then body and outfit together (end of 02_outfit), so armour, clothes and sandals scale with it


def slim_mesh(obj, arm, k, feet=False, prefix=''):
    """Move each vertex toward the axis of the bones it is skinned to (weighted), keeping bone lengths and
    joints: limbs and torso thin out by k. Head and hands keep their size; feet only narrow (soles stay put)
    when feet=True. Only bones whose name starts with prefix count. Returns (old, new) vertex arrays."""
    import numpy as np
    inv = obj.matrix_world.inverted() @ arm.matrix_world
    bones = {i: arm.data.bones.get(g.name) for i, g in enumerate(obj.vertex_groups)}
    V0 = np.array([v.co[:] for v in obj.data.vertices]).reshape(-1, 3)
    acc = np.zeros_like(V0); wsum = np.zeros(len(V0))
    for v in obj.data.vertices:
        for g in v.groups:
            b = bones.get(g.group)
            if b is None or g.weight <= 0 or not b.name.startswith(prefix):
                continue
            nm = b.name
            f = 1.0 if ('Head' in nm or 'Hand' in nm) else (1 + k) / 2 if 'Neck' in nm else k
            flat = 'Foot' in nm or 'Toe' in nm
            if flat and not feet:
                f = 1.0
            h = np.array((inv @ b.head_local)[:]); tl = np.array((inv @ b.tail_local)[:])
            d = tl - h; x = V0[v.index]
            q = h + d * np.clip(np.dot(x - h, d) / max(np.dot(d, d), 1e-9), 0.0, 1.0)
            y = q + f * (x - q)
            if flat:
                y[2] = x[2]
            acc[v.index] += g.weight * y; wsum[v.index] += g.weight
    V1 = V0.copy()
    has = wsum > 0
    V1[has] = acc[has] / wsum[has, None]
    obj.data.vertices.foreach_set('co', V1.ravel())
    obj.data.update()
    return V0, V1
