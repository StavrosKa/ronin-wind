# ronin-wind

A painterly 3D ronin in profile, katana at the hip, wind and storm light behind him. Private project, not published. See PROMPT.md for the original brief; the style was later changed to a monochrome painted look (reference image supplied by the owner), so the brief's fixed palette no longer applies.

## Setup
- Blender 5.3 (`C:\Program Files\Blender Foundation\Blender 5.3`)
- Node 24+ and npm 11+

## Commands
```powershell
blender -b -P blender/build_ronin.py   # builds the figure, exports web/public/models/ronin.glb, workbench previews in renders/
cd web; npm install; npm run dev       # Three.js viewer
npm run build                          # production build to web/dist (git-ignored)
```

## Viewer
Left panel (H hides it): pose (keys 1-4: idle, draw, guard, slash), camera presets and auto-rotate, wind (calm, breeze, storm), grade (charcoal, sepia, dusk, night), toggles for rays, dust and shadows, and a brush-strength slider. Drag to orbit, wheel to zoom.

Rendering: PBR figure lit by a hidden sun, shader sky with clouds and rays, then a post pass (Kuwahara brush filter, tone map, luminance-to-colour ramp, paper grain, vignette). The right arm follows the katana through two-bone IK in `web/src/motion.js`.

Debug: `window.__seek(seconds, {pose, view, grade, wind})` freezes the loop and steps the simulation, for screenshots.

`mockup/` holds the first visual reference. Do not edit it.
