"""Run the whole model pipeline: rig -> outfit -> materials -> animate -> export.

    blender -b --factory-startup -P blender/build_all.py      (npm run model)
    npm run optimize                                          (raw GLB -> public/models/samurai.glb)

Each stage runs in a fresh Blender process (each opens the previous stage's .blend),
so a failure stops the chain at the stage that broke.
"""
import bpy, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ['01_rig.py', '02_outfit.py', '03_materials.py', '04_animate.py', 'export.py']

for step in STEPS:
    print(f'\n=== {step} ===', flush=True)
    r = subprocess.run([bpy.app.binary_path, '-b', '--factory-startup', '--python-exit-code', '1', '-P', os.path.join(HERE, step)])
    if r.returncode != 0:
        print(f'build_all: {step} failed ({r.returncode})', flush=True)
        sys.exit(r.returncode)
print('\nbuild_all: done -> public/models/samurai.raw.glb (run `npm run optimize` next)', flush=True)
