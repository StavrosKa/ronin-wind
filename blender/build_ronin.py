"""Build the ronin, cape and katana with painted-ink Freestyle line art.

Run:  blender -b -P blender/build_ronin.py
Outputs: web/public/models/ronin.glb, renders/ronin_test.png (git-ignored)
Tested with Blender 5.3.
"""
import math
import os
import random

import bpy
import bmesh
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER_PATH = os.path.join(ROOT, "renders", "ronin_test.png")
GLB_PATH = os.path.join(ROOT, "web", "public", "models", "ronin.glb")
random.seed(7)

PAPER, CREAM, INK = "#EFE3C8", "#F7F0DC", "#2B2118"
RUST, MUSTARD, TEAL = "#B4532A", "#D89B32", "#2F5D5A"


def lin(hexstr):
    """sRGB hex -> linear RGBA (so Standard view transform shows the exact hex)."""
    c = [int(hexstr[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return (*c, 1.0)


# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 1600, 900
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = lin(MUSTARD)


# ------------------------------------------------------------------ materials
def painted_mat(name, hexcolor, streak=0.12):
    """Flat emission colour with a stretched-noise 'dry brush' variation."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (7, 7, 38)  # long strokes along Z
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 5
    nz.inputs["Detail"].default_value = 6
    nz.inputs["Roughness"].default_value = 0.75
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.46
    ramp.color_ramp.elements[1].position = 0.56  # hard-ish edge = brush bristle
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = lin(hexcolor)
    dark = [v * (1 - streak) for v in lin(hexcolor)[:3]]
    mix.inputs[7].default_value = (*dark, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


MAT = {
    "robe": painted_mat("robe", PAPER),
    "skin": painted_mat("skin", CREAM, 0.06),
    "hakama": painted_mat("hakama", TEAL, 0.14),
    "cape": painted_mat("cape", RUST, 0.16),
    "ink": painted_mat("ink", INK, 0.0),
    "blade": painted_mat("blade", CREAM, 0.05),
}


def finish(obj, mat, smooth=False):
    obj.data.materials.append(MAT[mat])
    for p in obj.data.polygons:
        p.use_smooth = smooth
    return obj


# -------------------------------------------------------------------- helpers
def limb(name, p0, p1, r0, r1, mat, seg=7):
    """Tapered faceted cylinder from p0 (radius r0) to p1 (radius r1)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cone_add(vertices=seg, radius1=r0, radius2=r1,
                                    depth=d.length, location=(p0 + p1) / 2)
    o = bpy.context.object
    o.name = name
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    return finish(o, mat)


def blob(name, loc, scale, mat, seg=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=6, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    return finish(o, mat)


# --------------------------------------------------------------------- figure
# Faces +X, Z up. Wind blows toward -X, so cape and sash stream behind.
hip, chest, neck, head = (0, 0, 0.95), (0.06, 0, 1.38), (0.1, 0, 1.55), (0.14, 0, 1.64)
limb("Hakama", (0, 0, 0.05), hip, 0.42, 0.2, "hakama", 10)
limb("LegFront", (0.38, 0, 0.0), (0.12, 0, 0.8), 0.1, 0.13, "hakama")
limb("LegBack", (-0.42, 0, 0.0), (-0.1, 0, 0.8), 0.1, 0.13, "hakama")
blob("FootFront", (0.5, 0, 0.04), (0.22, 0.09, 0.06), "ink")
blob("FootBack", (-0.52, 0, 0.04), (0.22, 0.09, 0.06), "ink")
limb("Torso", hip, chest, 0.2, 0.25, "robe", 8)
limb("Sash", (0, 0, 0.93), (0.02, 0, 1.04), 0.215, 0.215, "ink", 8)
limb("Neck", (0.1, 0, 1.45), (0.14, 0, 1.6), 0.06, 0.055, "skin", 6)
blob("Head", head, (0.12, 0.11, 0.13), "skin")
blob("Hair", (0.1, 0, 1.67), (0.12, 0.115, 0.12), "ink")                # hair behind the face
limb("Ponytail", (0.04, 0, 1.68), (-0.55, 0, 1.78), 0.045, 0.012, "ink", 5)  # blown back
limb("Collar", (0.08, 0, 1.4), (0.12, 0, 1.52), 0.2, 0.09, "robe", 8)
# kasa (conical straw hat): wide, flat cone
bpy.ops.mesh.primitive_cone_add(vertices=14, radius1=0.46, radius2=0.03, depth=0.2,
                                location=(0.16, 0, 1.86))
kasa = bpy.context.object
kasa.name = "Kasa"
kasa.rotation_euler = (0, math.radians(-8), 0)
finish(kasa, "robe")

# haori skirt flaps, angular, blown back
for n, (zt, zb, y0) in enumerate(((1.02, 0.52, 0.16), (1.0, 0.6, -0.16))):
    fb = bmesh.new()
    pts = [(0.0, y0, zt), (-0.1, y0, zb + 0.1), (-0.55, y0 * 1.6, zb + 0.12), (-0.38, y0 * 1.4, zb - 0.06),
           (-0.62, y0 * 1.7, zb - 0.2), (-0.25, y0 * 1.2, zb - 0.2), (0.02, y0, zb - 0.05)]
    vv = [fb.verts.new(p) for p in pts]
    fb.faces.new(vv)
    me = bpy.data.meshes.new("Flap%d" % n)
    fb.to_mesh(me)
    fb.free()
    fo = bpy.data.objects.new("Flap%d" % n, me)
    bpy.context.collection.objects.link(fo)
    me.materials.append(MAT["robe"])
    for p in me.polygons:
        p.use_smooth = False

# sword arm (near, raised) and trailing arm
sh_f, el_f, hand_f = (0.18, 0.12, 1.47), (0.46, 0.2, 1.52), (0.62, 0.14, 1.66)
limb("UpperArmFront", sh_f, el_f, 0.1, 0.075, "robe")
limb("ForearmFront", el_f, hand_f, 0.075, 0.06, "robe")
blob("HandFront", hand_f, (0.07, 0.07, 0.07), "skin", 6)
sh_b, el_b, hand_b = (-0.04, -0.1, 1.45), (-0.3, -0.12, 1.28), (-0.5, -0.1, 1.2)
limb("UpperArmBack", sh_b, el_b, 0.1, 0.075, "robe")
limb("ForearmBack", el_b, hand_b, 0.075, 0.06, "robe")
blob("HandBack", hand_b, (0.07, 0.07, 0.07), "skin", 6)

# -------------------------------------------------------------------- katana
# Origin sits at the grip so the blade can swing around it later.
bm = bmesh.new()


def box(bm, x0, x1, hy, hz, taper=1.0):
    """Box along +X with half-sizes hy, hz; far end scaled by taper."""
    v = []
    for x, s in ((x0, 1.0), (x1, taper)):
        for sy, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            v.append(bm.verts.new((x, sy * hy * s, sz * hz * s)))
    for i in range(4):
        bm.faces.new((v[i], v[(i + 1) % 4], v[4 + (i + 1) % 4], v[4 + i]))
    bm.faces.new(v[:4][::-1])
    bm.faces.new(v[4:])


box(bm, -0.22, 0.0, 0.018, 0.018)            # tsuka (handle)
box(bm, 0.0, 0.04, 0.05, 0.05)               # tsuba (guard)
# blade: 12 cross-sections along a gentle curve (sori), tapering to the tip
secs = []
for k in range(13):
    s = k / 12
    x, z0 = 0.04 + 1.0 * s, -0.09 * s * s
    h = 0.026 * (1 - 0.45 * s)
    secs.append([bm.verts.new((x, sy * 0.006 * (1 - 0.5 * s), z0 + sz * h))
                 for sy, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
for a, b in zip(secs, secs[1:]):
    for i in range(4):
        bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
bm.faces.new(secs[-1])
mesh = bpy.data.meshes.new("Katana")
bm.to_mesh(mesh)
bm.free()
kat = bpy.data.objects.new("Katana", mesh)
bpy.context.collection.objects.link(kat)
kat.data.materials.append(MAT["blade"])
kat.location = hand_f
kat.rotation_euler = (math.radians(8), math.radians(-60), 0)
for p in mesh.polygons:
    p.use_smooth = False

# ---------------------------------------------------------------------- cape
# Grid streaming behind the shoulders with sharp, snapped-brush folds.
NU, NV = 16, 11
bm = bmesh.new()
grid = [[None] * NV for _ in range(NU)]
for i in range(NU):
    u = i / (NU - 1)
    for j in range(NV):
        v = j / (NV - 1)
        top = 1.5 - 0.02 * i
        height = 0.85 * (1 - 0.35 * u) + 0.2 * math.sin(u * 5) * u  # shortens, flutters
        z = top - v * height + 0.55 * u ** 1.6 + 0.12 * u * math.sin(v * 3)
        x = 0.0 - 1.9 * u - 0.05 * v
        tri = abs(((v * 5 + u * 3) % 2) - 1) * 2 - 1           # triangle wave: angular folds
        y = -0.12 - (0.28 * u + 0.05) * tri + 0.16 * u * math.sin(u * 7)
        if u > 0.85:                                           # ragged, snapped hem
            x -= random.uniform(0, 0.22) * (1 if j % 2 else 0.3)
            z -= random.uniform(0, 0.12)
        grid[i][j] = bm.verts.new((x, y, z))
for i in range(NU - 1):
    for j in range(NV - 1):
        bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
mesh = bpy.data.meshes.new("Cape")
bm.to_mesh(mesh)
bm.free()
cape = bpy.data.objects.new("Cape", mesh)
bpy.context.collection.objects.link(cape)
cape.data.materials.append(MAT["cape"])
for p in mesh.polygons:
    p.use_smooth = False
cape.data.polygons  # flat shading keeps each fold facet hard

# whole figure turned slightly toward the camera
root = bpy.data.objects.new("Ronin", None)
bpy.context.collection.objects.link(root)
for o in list(bpy.context.collection.objects):
    if o is not root:
        o.parent = root
root.rotation_euler = (0, 0, math.radians(-18))

# -------------------------------------------------------------------- camera
cam_data = bpy.data.cameras.new("Cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 6.0
cam = bpy.data.objects.new("Cam", cam_data)
bpy.context.collection.objects.link(cam)
cam.location = (-0.75, -8, 1.15)
cam.rotation_euler = (math.radians(90), 0, 0)
scene.camera = cam

# ----------------------------------------------------------- freestyle ink
scene.render.use_freestyle = True
scene.render.line_thickness_mode = "ABSOLUTE"
vl = bpy.context.view_layer
vl.use_freestyle = True
fs = vl.freestyle_settings
fs.crease_angle = math.radians(110)
for ls in list(fs.linesets):
    fs.linesets.remove(ls)


def add_lineset(name, external, thickness):
    ls = fs.linesets.new(name)
    ls.select_silhouette = ls.select_border = ls.select_crease = True
    ls.select_contour = True
    ls.select_material_boundary = False
    ls.select_external_contour = external
    ls.exclude_external_contour = not external
    ls.select_by_visibility = True
    style = ls.linestyle
    style.color = lin(INK)[:3]
    style.thickness = thickness
    style.caps = "ROUND"
    style.use_chaining = True
    style.chaining = "PLAIN"
    # wobble of the hand
    g = style.geometry_modifiers.new("wobble", "SPATIAL_NOISE")
    g.amplitude = 2.2 if external else 1.4
    g.scale = 38
    g.octaves = 2
    g.smooth = True
    g.use_pure_random = False
    # pressure: tapered ends (thin-thick-thin), then per-stroke noise
    t = style.thickness_modifiers.new("taper", "ALONG_STROKE")
    t.mapping = "CURVE"  # absolute px: thin ends, full weight mid-stroke
    t.value_min, t.value_max = thickness * 0.3, thickness
    pts = t.curve.curves[0].points
    pts[0].location, pts[1].location = (0.0, 0.0), (1.0, 0.0)
    pts.new(0.5, 1.0)
    t.curve.update()
    n = style.thickness_modifiers.new("pressure", "NOISE")
    n.amplitude = 2.2 if external else 1.0
    n.period = 14
    n.use_asymmetric = True
    return ls


def add_redraw(thickness):
    """Thin second pass with its own wobble: the painter's re-drawn line."""
    ls = add_lineset("redraw", False, thickness)
    ls.select_external_contour = True
    ls.exclude_external_contour = False
    g = ls.linestyle.geometry_modifiers["wobble"]
    g.amplitude, g.scale = 4.0, 22
    ls.linestyle.alpha = 0.75


add_lineset("outer", True, 7.0)
add_lineset("inner", False, 2.6)
add_redraw(2.0)

# ------------------------------------------------------------------- outputs
os.makedirs(os.path.dirname(RENDER_PATH), exist_ok=True)
scene.render.filepath = RENDER_PATH
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
print("rendered", RENDER_PATH)

os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=GLB_PATH, export_format="GLB", use_visible=True)
print("exported", GLB_PATH, os.path.getsize(GLB_PATH), "bytes")





