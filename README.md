# ronin-wind

THE RONIN: a rigged, animated 3D samurai rendered live as a monochrome sumi-e ink painting in Three.js. Private project, not published. `PROMPT.md` is the first brief; the current build follows the later "Hybrid Sumi-e" brief. `mockup/` holds the first visual reference; do not edit it.

![THE RONIN, drawing the katana, in the live viewer](docs/ronin.jpg)

Everything lives in `samurai-sumi-e/`.

## Setup
- Blender 5.3 (`C:\Program Files\Blender Foundation\Blender 5.3`, `blender` on PATH for `npm run model`)
- Node 24+ and npm 11+

## Commands (in `samurai-sumi-e/`)
```powershell
npm install
npm run dev        # viewer at http://localhost:5173
npm run build      # production build to dist/ (git-ignored)
npm run model      # full Blender pipeline -> public/models/samurai.raw.glb + blender/samurai.blend
npm run optimize   # raw GLB -> public/models/samurai.glb (meshopt + webp, ~4 MB)
```

## Model pipeline (`blender/`)
Each stage is a headless script that opens the previous stage's `.blend` from `blender/_stages/` (git-ignored) and saves its own.

| Script | Does |
|---|---|
| `01_rig.py` | Imports the CC0 base body and the Mixamo skeleton + clips, measures joints on the body, fits the 49-bone rig, auto-weights, poses to T and freezes it as the rest pose. |
| `02_outfit.py` | Builds the outfit on the body: kosode, juban, hakama, obi, kyahan, tabi, waraji, mask, hair; dō, kusazuri, sode, kote, suneate with lacing; kasa; katana and wakizashi with saya; cloth strips with their own bone chains. Skin weights are transferred from the body. |
| `03_materials.py` | Principled BSDF materials with procedural albedo and normal textures (written to `public/textures/`). |
| `04_animate.py` | Bakes the clips: Idle, Walk, Wind (cloth secondary motion) and Draw (IK-driven draw, kamae, sheathe; the katana bone follows the hand). |
| `export.py` | Saves `blender/samurai.blend`, exports the raw GLB, then re-imports it to validate. |
| `build_all.py` | Runs the five stages in order, one Blender process each. |
| `preview.py` | Workbench preview sheets of any stage, pose and view, for checking geometry. |

`blender/source/` holds the inputs: `base_body.blend` (body from Blender Studio's *Human Base Meshes* v1.4.1, CC0; `extract_body.py` re-extracts it from the bundle) and `mixamo_soldier_anims.glb` (skeleton and Idle/Walk clips, from three.js's `Soldier.glb` example, Mixamo).

## Viewer (`src/`)
- `ink-shader.js`: patches the GLTF materials. Lit tone is quantised into three ink washes with ragged noise edges, plus screen-space dry-brush hatching in the half-tones, a fresnel rim and an inverted-hull outline whose width varies.
- `effects.js`: post pass. Procedural paper (fibres, stains, dry-brush ensō, ground wash), ink bleed at the silhouette, grain, vignette.
- `scene.js`: lights (key, fill, rim), shadow ground, ink pool, mist sprites that fade when they come between camera and figure.
- `camera.js` and `controls.js`: home framing, eased reset, orbit with zoom limits and vertical-only pan.
- `animation.js`: AnimationMixer clips with crossfades.

Keys: 1–4 change clip, R resets the view, F toggles fullscreen, I opens the note, Esc closes it. Drag to orbit, scroll or pinch to zoom, right-drag to raise or lower the view. Portrait screens get a wider field of view so the figure still fits.

Debug: open `?debug`. `window.__seek(clip, seconds, {position, target})` freezes the loop, poses the mixer and renders one frame (for screenshots). `window.__ronin` exposes the scene, camera, controls and mixer.
