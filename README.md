# ronin-wind

**[▶ Live viewer](https://stavroska.github.io/ronin-wind/)**

THE RONIN: a rigged, animated 3D samurai rendered live as a monochrome sumi-e ink painting in Three.js. `mockup/` holds the first visual reference; do not edit it.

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
| `01_rig.py` | Imports the CC0 base body and the Mixamo skeleton + clips, measures joints on the body, fits the 49-bone rig, auto-weights, poses to T and freezes it as the rest pose, then slims torso and limbs toward their bone axes (`SLIM` in `common.py`). |
| `02_outfit.py` | Builds the outfit on the body: kosode, juban, hakama, obi, kyahan, tabi, waraji, mask, hair; dō, kusazuri, sode, kote, suneate with lacing; kasa; katana and wakizashi with saya; cloth strips with their own bone chains. Skin weights are transferred from the body. At the end body and outfit are slimmed together (`OUTFIT_SLIM`), so armour and sandals keep their proportions. |
| `03_materials.py` | Principled BSDF materials with procedural albedo and normal textures (written to `public/textures/`). |
| `04_animate.py` | Bakes the clips: Idle, Walk, Wind (cloth secondary motion) and Draw (IK-driven draw, kamae, sheathe; the katana bone follows the hand). |
| `export.py` | Saves `blender/samurai.blend`, exports the raw GLB, then re-imports it to validate. |
| `build_all.py` | Runs the five stages in order, one Blender process each. |
| `preview.py` | Workbench preview sheets of any stage, pose and view, for checking geometry. |

`blender/source/` holds the inputs: `base_body.blend` (body from Blender Studio's *Human Base Meshes* v1.4.1, CC0; `extract_body.py` re-extracts it from the bundle). The Mixamo skeleton and Idle/Walk clips come from three.js's `Soldier.glb` example; `01_rig.py` downloads it to `source/mixamo_soldier_anims.glb` on first run (pinned to three.js r187, hash-checked), because Mixamo's terms do not allow redistributing the raw file. For the same reason `blender/samurai.blend` is not in the repo: `npm run model` creates it.

## Viewer (`src/`)
- `ink-shader.js`: patches the GLTF materials. Lit tone is quantised into three ink washes with ragged noise edges, plus screen-space dry-brush hatching in the half-tones, a fresnel rim and an inverted-hull outline whose width varies.
- `effects.js`: post pass. Procedural paper (fibres, stains, dry-brush ensō, ground wash), ink bleed at the silhouette, grain, vignette.
- `garments.js`: hover labels. A one-pixel GPU pick under the mouse names the piece of the outfit (kasa, hakama, sode...) with a line on what it is.
- `scene.js`: lights (key, fill, rim), shadow ground, ink pool, mist sprites that fade when they come between camera and figure.
- `camera.js` and `controls.js`: home framing, eased reset, orbit with zoom limits and vertical-only pan.
- `animation.js`: AnimationMixer clips with crossfades.

Keys: 1–4 change clip, R resets the view, F toggles fullscreen, I opens the note, Esc closes it. Drag to orbit, scroll or pinch to zoom, right-drag to raise or lower the view. Portrait screens get a wider field of view so the figure still fits.

Debug: open `?debug`. `window.__seek(clip, seconds, {position, target})` freezes the loop, poses the mixer and renders one frame (for screenshots). `window.__ronin` exposes the scene, camera, controls and mixer.

## Credits
- Body: [Human Base Meshes](https://www.blender.org/download/demo-files/) by Blender Studio, CC0.
- Skeleton and Idle/Walk motion: [Mixamo](https://www.mixamo.com) (Adobe), via three.js's `Soldier.glb` example, used under Mixamo's royalty-free terms. Only the baked result inside `public/models/samurai.glb` is distributed here.
- [three.js](https://threejs.org) (MIT), [glTF Transform](https://gltf-transform.dev) (MIT), [Vite](https://vite.dev) (MIT).

## License
Code, Blender scripts, shaders and textures: [MIT](LICENSE). Third-party assets listed under Credits keep their own terms: the MIT license does not cover the Mixamo skeleton and Idle/Walk motion baked into `public/models/samurai.glb`.
