import * as THREE from 'three';
import { U } from './sky.js';

// Dark, weathered painted materials. All greys: the grade pass tints the final image.
const DEFS = {
  cloth: { color: 0x3b3a37, roughness: 0.95, metalness: 0.0, bump: 2.0 },
  armor: { color: 0x5a5853, roughness: 0.42, metalness: 0.6, bump: 2.2 },
  straw: { color: 0x6c675c, roughness: 0.9, metalness: 0.0, bump: 2.5 },
  skin: { color: 0x6d6862, roughness: 0.8, metalness: 0.0, bump: 0.4 },
  lacquer: { color: 0x1f1f1e, roughness: 0.2, metalness: 0.25, bump: 0.2 },
  steel: { color: 0xc4c8cc, roughness: 0.2, metalness: 1.0, bump: 0.1 },
  cord: { color: 0x3a3935, roughness: 0.9, metalness: 0.0, bump: 1.4 },
};

// Bump patterns tile every 10 cm (the model's UVs are in metres).
function patTexture(kind) {
  const S = 256, c = document.createElement('canvas');
  c.width = c.height = S;
  const g = c.getContext('2d');
  g.fillStyle = '#808080'; g.fillRect(0, 0, S, S);
  const hairs = (n, a0) => {                  // brush hairs
    for (let i = 0; i < n; i++) {
      const v = 60 + Math.random() * 140;
      g.strokeStyle = `rgba(${v},${v},${v},0.3)`;
      g.lineWidth = 0.5 + Math.random() * 1.2;
      const x = Math.random() * S, y = Math.random() * S, l = 10 + Math.random() * 40, a = a0 + (Math.random() - 0.5) * 0.4;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); g.stroke();
    }
  };
  if (kind === 'weave') {                     // cloth: over-under threads
    const n = 32, s = S / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const up = (i + j) % 2;
      g.fillStyle = up ? '#a8a8a8' : '#585858';
      g.fillRect(i * s + 1, j * s + (up ? 0 : 1), s - 1, s - 1);
    }
    hairs(600, 1.57);
  } else if (kind === 'straw') {              // long strands crossed by a coarse weave
    for (let i = 0; i < 90; i++) {
      const v = 70 + Math.random() * 120, x = i * S / 90;
      g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x, 0, S / 90 - 1, S);
    }
    g.fillStyle = 'rgba(0,0,0,.45)';
    for (let y = 0; y < S; y += 32) g.fillRect(0, y, S, 3);
    hairs(500, 1.57);
  } else if (kind === 'lamellae') {           // rows of small laced plates
    const cw = 16, ch = 32;
    for (let y = 0; y < S; y += ch) for (let x = 0; x < S; x += cw) {
      const o = (y / ch) % 2 ? cw / 2 : 0, v = 120 + Math.random() * 60;
      g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x + o + 1, y + 1, cw - 2, ch - 3);
      g.fillStyle = '#303030'; g.fillRect(x + o + cw / 2 - 1, y + 5, 2, ch - 12); // lacing
    }
    hairs(200, 0.3);
  } else hairs(1800, 1.2);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(10, 10);
  t.anisotropy = 4;
  return t;
}

// cloth sways in the wind: vertex displacement weighted by aFlex (0 = pinned, 1 = free end)
function addFlex(mat) {
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = U.uTime;
    sh.uniforms.uWind = U.uWind;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float aFlex; uniform float uTime; uniform float uWind;')
      .replace('#include <begin_vertex>', /* glsl */ `#include <begin_vertex>
        float ph = uTime * 2.6 + position.x * 7. + position.y * 4.;
        float amp = aFlex * (.03 + .13 * uWind);
        transformed.z -= amp * (.65 + .35 * sin(ph));
        transformed.x += amp * .35 * sin(ph * .8 + 1.3);
        transformed.y += amp * .15 * sin(ph * 1.3);`);
  };
  return mat;
}

const ANCHORS = { // three-space attach points of loose cloth
  ObiTailA: [0.03, 1.03, -0.15], ObiTailB: [-0.03, 1.0, -0.15], Sageo: [0.164, 0.966, 0.026],
};

export async function loadFigure(loader, url) {
  const gltf = await loader.loadAsync(url);
  const ronin = gltf.scene;
  const pats = { cloth: patTexture('weave'), cord: patTexture('weave'), straw: patTexture('straw'), armor: patTexture('lamellae') };
  const plain = patTexture('hair');
  const mats = {};
  for (const [k, d] of Object.entries(DEFS)) {
    const m = new THREE.MeshStandardMaterial({
      color: d.color, roughness: d.roughness, metalness: d.metalness, side: THREE.DoubleSide,
      bumpMap: pats[k] ?? plain, bumpScale: d.bump,
    });
    mats[k] = addFlex(m);
  }
  ronin.traverse((o) => {
    if (!o.isMesh) return;
    const mat = mats[o.material.name] ?? mats.cloth;
    o.material = mat;
    o.castShadow = o.receiveShadow = true;
    const uv = o.geometry.attributes.position;
    // brush-hair bump needs uvs; fall back to object-space projection if the mesh has none
    if (!o.geometry.attributes.uv) {
      const n = uv.count, a = new Float32Array(n * 2);
      for (let i = 0; i < n; i++) { a[i * 2] = uv.getX(i) * 3 + uv.getZ(i) * 2; a[i * 2 + 1] = uv.getY(i) * 6; }
      o.geometry.setAttribute('uv', new THREE.BufferAttribute(a, 2));
    }
    const pos = o.geometry.attributes.position, n = pos.count, f = new Float32Array(n);
    if (o.name === 'Hakama') {
      for (let i = 0; i < n; i++) f[i] = Math.pow(THREE.MathUtils.clamp(1 - pos.getY(i), 0, 1), 1.5);
    } else if (ANCHORS[o.name]) {
      const a = new THREE.Vector3(...ANCHORS[o.name]), p = new THREE.Vector3();
      for (let i = 0; i < n; i++) f[i] = Math.pow(THREE.MathUtils.clamp(p.fromBufferAttribute(pos, i).distanceTo(a) / 0.5, 0, 1), 1.3);
    }
    o.geometry.setAttribute('aFlex', new THREE.BufferAttribute(f, 1));
  });
  return ronin;
}
