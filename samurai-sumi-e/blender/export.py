"""Stage 5: save the editable project and export the runtime GLB.
blender -b --factory-startup -P blender/export.py
Writes blender/samurai.blend and public/models/samurai.glb, then re-imports the GLB to validate it."""
import bpy, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

open_blend(stage('04_animate'))
rig = bpy.data.objects['Rig']
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.matrix_basis.identity()
# keep only the character in the file
for o in list(bpy.data.objects):
    if o.type not in ('MESH', 'ARMATURE'):
        bpy.data.objects.remove(o)
bpy.ops.outliner.orphans_purge(do_recursive=True)
blend = os.path.join(HERE, 'samurai.blend')
save_blend(blend)

glb = os.path.abspath(os.path.join(HERE, '..', 'public', 'models', 'samurai.raw.glb'))
bpy.ops.export_scene.gltf(
    filepath=glb, export_format='GLB', use_selection=False,
    export_yup=True, export_texcoords=True, export_normals=True, export_tangents=False,
    export_materials='EXPORT', export_image_format='AUTO',
    export_skins=True, export_all_influences=False, export_def_bones=False,
    export_animations=True, export_animation_mode='ACTIONS', export_force_sampling=True,
    export_frame_step=1, export_optimize_animation_size=True, export_anim_single_armature=True,
    export_morph=False, export_lights=False, export_cameras=False, export_apply=False)

# validate: re-import into an empty scene
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
report(stage='export', glb_mb=round(os.path.getsize(glb) / 1e6, 2), meshes=len(meshes), armatures=len(arms),
       bones=len(arms[0].data.bones) if arms else 0,
       actions={a.name: [round(x) for x in a.frame_range] for a in bpy.data.actions},
       images=len(bpy.data.images), materials=sorted(m.name for m in bpy.data.materials),
       height=round(max((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices), 3))
