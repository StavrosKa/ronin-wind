"""Stage 3: monochrome Principled BSDF materials with generated ink-wash textures (albedo + normal).
Textures are periodic (FFT-filtered noise), written to public/textures/ and packed into the GLB.

blender -b --factory-startup -P blender/03_materials.py
"""
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import numpy as np

open_blend(stage('02_outfit'))
TEX = os.path.join(HERE, '..', 'public', 'textures')
os.makedirs(TEX, exist_ok=True)
rng = np.random.default_rng(11)
S = 512


def fbm(beta=1.8, ax=1.0, ay=1.0, n=S):
    """Periodic 1/f^beta noise; ax/ay stretch the spectrum (anisotropic = brush streaks / fibres)."""
    w = rng.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None] * ay
    fx = np.fft.fftfreq(n)[None, :] * ax
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    out = np.real(np.fft.ifft2(np.fft.fft2(w) / f ** beta))
    out -= out.min(); out /= out.max()
    return out


def lines(count, length, width, angle_jitter, n=S, angle=0.0):
    img = np.zeros((n, n))
    for _ in range(count):
        x, y = rng.uniform(0, n, 2)
        a = angle + rng.normal(0, angle_jitter)
        L = rng.uniform(0.3, 1.0) * length
        for t in np.linspace(0, L, int(L)):
            px, py = int(x + math.cos(a) * t) % n, int(y + math.sin(a) * t) % n
            for dw in range(width):
                img[(py + dw) % n, px] = 1
    return img


def blur(img, r=1):
    out = img.copy()
    for _ in range(r):
        out = (out + np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) / 5
    return out


def normal_from_height(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    nz = np.ones_like(h)
    l = np.sqrt(dx * dx + dy * dy + nz * nz)
    return np.stack([(-dx / l + 1) / 2, (dy / l + 1) / 2, (nz / l + 1) / 2], -1)


def save(name, rgb):
    if rgb.ndim == 2:
        rgb = np.stack([rgb] * 3, -1)
    rgba = np.concatenate([np.clip(rgb, 0, 1), np.ones(rgb.shape[:2] + (1,))], -1)
    img = bpy.data.images.new(name, S, S, alpha=False)
    img.pixels.foreach_set(rgba[::-1].astype(np.float32).ravel())
    path = os.path.abspath(os.path.join(TEX, name + '.png'))
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.pack()
    return img


# ---- texture set: (albedo variation 0..1, height for normals)
k = 2 * math.pi * 64 / S
weave = (np.sin(np.arange(S)[None, :] * k) * 0.5 + 0.5) * (np.sin(np.arange(S)[:, None] * k) * 0.5 + 0.5)
cloth_h = 0.55 * weave + 0.45 * fbm(1.2, 1, 6)
cloth_a = 0.55 + 0.25 * fbm(1.9) + 0.2 * fbm(1.4, 1, 8) - 0.15 * blur(lines(40, 300, 1, 0.05), 2)
lac_scr = blur(lines(160, 70, 1, 1.2), 1)
lac_h = 0.6 * fbm(2.2) + 0.4 * lac_scr
lac_a = 0.45 + 0.35 * fbm(2.0) ** 2 + 0.6 * lac_scr
straw_h = 0.5 + 0.5 * np.sin(np.arange(S)[None, :] * 2 * math.pi * 48 / S + 3 * fbm(1.5, 6, 1))
straw_a = 0.5 + 0.3 * straw_h + 0.25 * fbm(1.6, 8, 1)
skin_a = 0.6 + 0.4 * fbm(2.2)
metal_h = 0.7 * fbm(2.4) + 0.3 * blur(lines(90, 50, 1, 1.0), 1)
metal_a = 0.5 + 0.5 * metal_h
wrap_h = np.abs(np.sin((np.arange(S)[None, :] + np.arange(S)[:, None]) * 2 * math.pi * 12 / S)) * np.abs(np.sin((np.arange(S)[None, :] - np.arange(S)[:, None]) * 2 * math.pi * 12 / S))
wrap_a = 0.4 + 0.6 * wrap_h

VAR = {'cloth': cloth_a / cloth_a.max(), 'lacquer': np.clip(lac_a, 0, 1), 'straw': straw_a / straw_a.max(),
       'skin': skin_a, 'metal': metal_a, 'wrap': wrap_a}
NOR = {'cloth': save('ink_cloth_normal', normal_from_height(cloth_h, 6)), 'lacquer': save('ink_lacquer_normal', normal_from_height(lac_h, 5)),
       'straw': save('ink_straw_normal', normal_from_height(straw_h, 4)), 'skin': None,
       'metal': save('ink_metal_normal', normal_from_height(metal_h, 4)), 'wrap': save('ink_wrap_normal', normal_from_height(wrap_h, 5))}

# name: (base value, texture set, roughness, metallic, uv scale)
SPEC = {
    'M_Skin': (0.42, 'skin', 0.7, 0.0, 2), 'M_ClothDark': (0.055, 'cloth', 0.95, 0.0, 6),
    'M_ClothMid': (0.11, 'cloth', 0.95, 0.0, 5), 'M_ClothLight': (0.5, 'cloth', 0.9, 0.0, 6),
    'M_Lacquer': (0.025, 'lacquer', 0.35, 0.0, 3), 'M_LacquerWorn': (0.07, 'lacquer', 0.55, 0.0, 3),
    'M_Lacing': (0.22, 'cloth', 0.9, 0.0, 10), 'M_Metal': (0.12, 'metal', 0.5, 0.85, 3),
    'M_Steel': (0.65, 'metal', 0.22, 1.0, 1), 'M_Straw': (0.32, 'straw', 0.9, 0.0, 1),
    'M_Wrap': (0.04, 'wrap', 0.85, 0.0, 4), 'M_Hair': (0.015, 'cloth', 0.6, 0.0, 12), 'M_Rope': (0.28, 'wrap', 0.9, 0.0, 6),
}
for name, (val, ts, rough, metal, sc) in SPEC.items():
    m = bpy.data.materials[name]
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    alb = save('albedo_' + name[2:].lower(), VAR[ts] * val)  # the material's value is baked into its albedo
    nor = NOR[ts]
    uv = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (sc, sc, sc)
    nt.links.new(uv.outputs['UV'], mp.inputs[0])
    ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = alb
    nt.links.new(mp.outputs[0], ti.inputs[0])
    nt.links.new(ti.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if nor:
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nor; tn.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(mp.outputs[0], tn.inputs[0])
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.8
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    m.diffuse_color = (val ** 0.45, val ** 0.45, val ** 0.45, 1)

save_blend(stage('03_materials'))
report(stage='03', textures=sorted(os.listdir(TEX)))
