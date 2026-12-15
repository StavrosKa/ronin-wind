# ronin-wind

A hand-painted-look 3D scene of a ronin with a katana in the wind. Private project, not published. See PROMPT.md for the brief.

## Setup
- Blender 5.3 (`C:\Program Files\Blender Foundation\Blender 5.3`)
- Node 24+ and npm 11+

## Commands
```powershell
blender -b -P blender/build_ronin.py   # builds the figure, exports GLB to web/public/models/, renders to renders/
cd web; npm install; npm run dev       # Three.js viewer
```

`mockup/` holds the visual reference. Do not edit it.
