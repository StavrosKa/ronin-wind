"""Workbench preview sheet of a stage blend.
blender -b <stage.blend> -P blender/preview.py -- <out_prefix> [action:frame ...] [--views front,side,back,q3] [--zoom x,y,z,scale]
Each pose renders the listed views; one PNG per pose: <out_prefix>_<action>_<frame>.png (views side by side).
"""
import bpy, sys, math, os
argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]
poses, views, zoom = [], ['front', 'side', 'back', 'q3'], None
i = 1
while i < len(argv):
    if argv[i] == '--views':
        views = argv[i + 1].split(','); i += 2
    elif argv[i] == '--zoom':
        zoom = [float(x) for x in argv[i + 1].split(',')]; i += 2
    else:
        poses.append(argv[i]); i += 1
poses = poses or ['rest:0']
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'
sc.display.shading.color_type = 'MATERIAL'
sc.display.shading.show_cavity = True
sc.display.shading.cavity_type = 'BOTH'
sc.render.film_transparent = False
sc.world = sc.world or bpy.data.worlds.new('w')
sc.render.resolution_x, sc.render.resolution_y = 520, 760
cam = bpy.data.objects.new('_cam', bpy.data.cameras.new('_cam'))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = 'ORTHO'
cx, cy, cz, osc = zoom if zoom else (0, 0, 0.92, 2.0)
cam.data.ortho_scale = osc
TONE = {'M_Skin': .75, 'M_ClothDark': .18, 'M_ClothMid': .35, 'M_ClothLight': .85, 'M_Lacquer': .1, 'M_LacquerWorn': .25,
        'M_Lacing': .55, 'M_Metal': .5, 'M_Steel': .9, 'M_Straw': .65, 'M_Wrap': .3, 'M_Hair': .05, 'M_Rope': .7}
for m in bpy.data.materials:
    t = TONE.get(m.name, .6)
    m.diffuse_color = (t, t * .97, t * .9, 1)
arm = next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None)
ANG = {'front': 0, 'side': 90, 'back': 180, 'q3': -35, 'left': -90}
files = []
for pose in poses:
    act, fr = pose.split(':')
    if arm:
        arm.animation_data_create()
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
        if act == 'rest':
            arm.animation_data.action = None
            for pb in arm.pose.bones:
                pb.matrix_basis.identity()
        else:
            arm.animation_data.action = bpy.data.actions[act]
            if arm.animation_data.action_slot is None and bpy.data.actions[act].slots:
                arm.animation_data.action_slot = bpy.data.actions[act].slots[0]
    sc.frame_set(int(float(fr)))
    paths = []
    for v in views:
        a = math.radians(ANG[v])
        cam.location = (cx + 6 * math.sin(a), cy - 6 * math.cos(a), cz)
        cam.rotation_euler = (math.radians(90), 0, a)
        p = f'{out}_{act}_{fr}_{v}.png'
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    files.append(paths)
print('PREVIEW', files)
