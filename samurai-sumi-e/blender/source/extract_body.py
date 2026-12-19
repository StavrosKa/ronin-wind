# One-off: pull the realistic male body out of Blender Studio's CC0 Human Base Meshes bundle (v1.4.1).
# blender -b --factory-startup -P extract_body.py -- <human_base_meshes_bundle.blend> <out.blend>
import bpy, sys
src, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
with bpy.data.libraries.load(src) as (fr, to):
    to.objects = ['GEO-body_male_realistic']
o = to.objects[0]
bpy.context.scene.collection.objects.link(o)
o.location = (0, 0, 0)
mr = o.modifiers[0]
mr.levels = 1  # one level of the sculpt: ~42k verts, keeps muscle/face detail
dg = bpy.context.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
o.modifiers.clear(); o.data = me; o.name = me.name = 'Body'
bpy.data.libraries.write(out, {o}, fake_user=True)
print('VERTS', len(me.vertices))
