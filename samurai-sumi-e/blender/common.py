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

SLIM = 0.83  # limb and torso thickness factor around the bone axes (01_rig)
