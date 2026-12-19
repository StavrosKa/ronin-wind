// Sumi-e treatment for the character: a patched MeshStandardMaterial (keeps skinning, normal maps,
// shadows and fog) whose lit result is re-drawn as quantised ink tones with brush noise and hatching,
// plus an inverted-hull outline per skinned mesh.
import * as THREE from 'three';

export const inkUniforms = {
  uTime: { value: 0 },
  uInk: { value: new THREE.Color(0x111113) },   // display-space ink black
  uPaper: { value: new THREE.Color(0xeee9de) }, // display-space paper
  uHatch: { value: 1.0 },
  uRim: { value: 1.0 },
  uPx: { value: 1.0 },                           // device pixel ratio, keeps hatch width stable
};

export const NOISE_GLSL = /* glsl */ `
float inkHash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float inkNoise(vec3 x) {
  vec3 i = floor(x); vec3 f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(inkHash(i), inkHash(i + vec3(1,0,0)), f.x), mix(inkHash(i + vec3(0,1,0)), inkHash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(inkHash(i + vec3(0,0,1)), inkHash(i + vec3(1,0,1)), f.x), mix(inkHash(i + vec3(0,1,1)), inkHash(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float inkFbm(vec3 p) { float a = 0.5, s = 0.0; for (int k = 0; k < 4; k++) { s += a * inkNoise(p); p = p * 2.03 + 11.7; a *= 0.5; } return s; }
`;

function patchInk(material, { tone = 1.0, hatch = 1.0, rim = 1.0 } = {}) {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, inkUniforms);
    shader.uniforms.uTone = { value: tone };
    shader.uniforms.uMatHatch = { value: hatch };
    shader.uniforms.uMatRim = { value: rim };
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vInkPos;')
      .replace('#include <skinning_vertex>', '#include <skinning_vertex>\nvInkPos = transformed;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
varying vec3 vInkPos;
uniform vec3 uInk; uniform vec3 uPaper; uniform float uTime; uniform float uHatch; uniform float uRim; uniform float uPx;
uniform float uTone; uniform float uMatHatch; uniform float uMatRim;
${NOISE_GLSL}`)
      .replace('#include <opaque_fragment>', /* glsl */ `
  float L = dot(totalDiffuse, vec3(0.2126, 0.7152, 0.0722));
  float Sp = dot(totalSpecular, vec3(0.2126, 0.7152, 0.0722));
  float A = max(dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722)), 0.004);
  float E = L / A * 3.14159;                        // irradiance (Lambert divides by pi), independent of albedo
  float nFine = inkFbm(vInkPos * 22.0);
  float nWide = inkFbm(vInkPos * 3.5 + 7.0);
  float e = E * 0.36 + (nFine - 0.5) * 0.26 + (nWide - 0.5) * 0.22;
  // four washes with ragged (noise-shifted) edges instead of a smooth gradient
  float t = smoothstep(0.10, 0.15, e) * 0.30 + smoothstep(0.34, 0.42, e) * 0.32 + smoothstep(0.78, 0.9, e) * 0.38;
  float albD = pow(A, 1.0 / 2.2) * uTone;
  float v = albD * 0.3 + t * (0.18 + 0.75 * albD);  // shadow side near black, lit side a mid wash
  // dry-brush hatching in the half tones, in screen space so strokes read as drawn
  vec2 sp = gl_FragCoord.xy / uPx;
  float stroke = sin(dot(sp, vec2(0.52, 0.85)) * 0.9 + nWide * 9.0 + nFine * 2.0);
  float hatchMask = (1.0 - t) * smoothstep(0.35, 0.95, stroke) * smoothstep(0.25, 0.6, nFine + 0.25);
  v *= 1.0 - 0.45 * hatchMask * uHatch * uMatHatch;
  // pale rim where the form turns away: separates the dark figure from the paper
  vec3 vd = normalize(vViewPosition);
  float fres = pow(1.0 - clamp(dot(normal, vd), 0.0, 1.0), 3.0);
  v += fres * 0.30 * smoothstep(0.35, 0.7, nFine) * uRim * uMatRim;
  // speculars (steel, lacquer) stay as silver flashes, judged on their own (not against a dark albedo)
  v = max(v, smoothstep(0.18, 0.9, Sp) * 0.9);
  vec3 inkCol = mix(uInk, uPaper, clamp(v, 0.0, 1.0));
  gl_FragColor = vec4(pow(inkCol, vec3(2.2)), diffuseColor.a);
`);
  };
  material.customProgramCacheKey = () => `ink-${tone}-${hatch}-${rim}`;
  return material;
}

// per-material tweaks (names come from the Blender materials)
const MAT = {
  M_Skin: { tone: 1.0, hatch: 0.6, rim: 0.6 },
  M_ClothLight: { tone: 0.95, hatch: 1.0 },
  M_Steel: { tone: 1.0, hatch: 0.2, rim: 1.4 },
  M_Lacquer: { tone: 1.6, hatch: 0.5, rim: 1.2 },
  M_LacquerWorn: { tone: 1.3 },
  M_Straw: { tone: 1.05, hatch: 1.2 },
};

function outlineMaterial(thickness) {
  const m = new THREE.MeshBasicMaterial({ color: 0x0b0b0c, side: THREE.BackSide });
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uThick = { value: thickness };
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\nuniform float uThick;\n${NOISE_GLSL}`)
      // push the hull out in bind space, then let skinning carry it: brush width varies along the line
      .replace('#include <begin_vertex>', 'vec3 transformed = position + normal * uThick * (0.35 + 1.3 * inkNoise(position * 18.0));');
  };
  m.customProgramCacheKey = () => `ink-outline-${thickness}`;
  return m;
}

export function applyInk(root) {
  const outlines = [];
  const cache = new Map();
  root.traverse((o) => {
    if (!o.isMesh) return;
    const src = o.material;
    const key = src.name;
    if (!cache.has(key)) {
      const m = new THREE.MeshStandardMaterial({
        name: src.name, map: src.map, normalMap: src.normalMap, normalScale: src.normalScale,
        roughness: src.roughness, metalness: src.metalness, color: src.color,
      });
      cache.set(key, patchInk(m, MAT[key]));
    }
    o.material = cache.get(key);
    o.castShadow = true;
    o.receiveShadow = true;
    o.frustumCulled = false; // skinned bounds come from the bind pose; the drawn sword leaves them
    if (o.isSkinnedMesh) outlines.push(o);
  });
  const thick = outlineMaterial(0.0055);
  const thin = outlineMaterial(0.0022);
  for (const o of outlines) {
    const small = o.geometry.attributes.position.count < 2500;
    const hull = new THREE.SkinnedMesh(o.geometry, small ? thin : thick);
    hull.name = o.name + '_ink';
    hull.bind(o.skeleton, o.bindMatrix);
    hull.position.copy(o.position); hull.quaternion.copy(o.quaternion); hull.scale.copy(o.scale);
    hull.frustumCulled = false;
    hull.castShadow = false;
    o.parent.add(hull);
  }
  return { materials: [...cache.values()], outlineCount: outlines.length };
}
