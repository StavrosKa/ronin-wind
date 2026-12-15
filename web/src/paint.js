import * as THREE from 'three';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js';
import { HEX, glsl, NOISE } from './palette.js';

// Painted toon shading, no gradients: lit = flat colour, half-shadow = darker dry-brush strokes,
// deep shadow = ink cross-hatching. Everything stays inside the fixed palette.
export const LIGHT = new THREE.Vector3(-0.55, 0.75, 0.65).normalize();

const toonMat = (hex, isInk) => new THREE.ShaderMaterial({
  side: THREE.DoubleSide,
  uniforms: { uL: { value: LIGHT } },
  vertexShader: /* glsl */ `
    varying vec3 vN; varying vec3 vO; varying vec3 vW;
    void main(){
      vN = normalize(mat3(modelMatrix) * normal);
      vO = position;
      vec4 w = modelMatrix * vec4(position, 1.);
      vW = w.xyz;
      gl_Position = projectionMatrix * viewMatrix * w;
    }`,
  fragmentShader: /* glsl */ `
    varying vec3 vN; varying vec3 vO; varying vec3 vW; uniform vec3 uL;
    ${NOISE}
    void main(){
      vec3 base = ${glsl(hex)};
      vec3 n = normalize(vN);
      if (!gl_FrontFacing) n = -n;
      float d = dot(n, normalize(uL));
      // long dry-brush strokes in object space so they stay glued to the surface
      float st = fbm(vec2(vO.x * 9. + vO.z * 5., vO.y * 46.) );
      float bristle = smoothstep(.54, .60, st);
      vec3 col = base;
      ${isInk
        ? `col = mix(base, ${glsl(HEX.paper)}, step(.9, vnoise(vO.xy * 70. + vO.z * 40.)) * .55 * step(.0, d));`
        : `
        float shade = smoothstep(.22, .12, d);               // half shadow
        col = mix(col, ${glsl(HEX.ink)}, bristle * (.10 + .16 * shade));
        float deep = 1. - smoothstep(-.18, -.30, d);         // deep shadow -> hatching
        vec2 p = gl_FragCoord.xy / 5.;
        float hatch = step(.62, fract((p.x + p.y) * .5 + st * .8));
        col = mix(col, ${glsl(HEX.ink)}, hatch * step(d, -.18) * .9);
        `}
      gl_FragColor = vec4(col, 1.);
    }`,
});

// Inverted-hull ink contour: pressure-like width varying along the surface.
const hullMat = (w) => new THREE.ShaderMaterial({
  side: THREE.BackSide,
  uniforms: { uW: { value: w } },
  vertexShader: /* glsl */ `
    uniform float uW; ${NOISE}
    void main(){
      vec3 wp = (modelMatrix * vec4(position, 1.)).xyz;
      float k = .6 + .9 * fbm(wp.xy * 8. + wp.z * 5.);
      vec3 n = normalize(mat3(modelMatrix) * normal);
      gl_Position = projectionMatrix * viewMatrix * vec4(wp + n * uW * k, 1.);
    }`,
  fragmentShader: `void main(){ gl_FragColor = vec4(${glsl(HEX.ink)}, 1.); }`,
});

const SKIP_HULL = /^(Eye|Brow|Moustache|Sageo|CapeTie|HatCord|Strap|Thumb)/;
const CREASE = { Cape: 22, Kasa: 30, Sode: 30, Blade: 35, Tsuba: 40, Tsuka: 40, Obi: 30, Waraji: 35, Saya: 60 };

const lineMats = [];
const lineMat = (px, alpha = 1) => {
  const m = new LineMaterial({ color: HEX.ink, linewidth: px, transparent: alpha < 1, opacity: alpha });
  lineMats.push(m);
  return m;
};

// each edge split in 3 with jittered joints: the hand's wobble
function wobble(edges, amp, seed) {
  const out = [];
  let s = seed;
  const r = () => ((s = (s * 16807) % 2147483647) / 2147483647 - 0.5) * 2 * amp;
  for (let i = 0; i < edges.length; i += 6) {
    const a = new THREE.Vector3().fromArray(edges, i), b = new THREE.Vector3().fromArray(edges, i + 3);
    const p = [a, a.clone().lerp(b, 1 / 3), a.clone().lerp(b, 2 / 3), b];
    for (let k = 1; k < 3; k++) p[k].add(new THREE.Vector3(r(), r(), r()));
    for (let k = 0; k < 3; k++) out.push(p[k].x, p[k].y, p[k].z, p[k + 1].x, p[k + 1].y, p[k + 1].z);
  }
  return out;
}

export function paintFigure(root) {
  const meshes = [];
  root.traverse((o) => { if (o.isMesh) meshes.push(o); });
  const cache = {};
  for (const mesh of meshes) {
    const key = mesh.material.name;
    if (!HEX[key]) continue;
    const name = mesh.name;
    mesh.material = cache[key] ||= toonMat(HEX[key], key === 'ink');
    mesh.userData.deform = [];
    const geo = mesh.geometry;
    geo.computeBoundingSphere();
    const size = geo.boundingSphere.radius;

    if (!SKIP_HULL.test(name)) {
      const g = geo.clone();
      for (const a of Object.keys(g.attributes)) if (a !== 'position') g.deleteAttribute(a);
      g.setIndex(null);
      const hg = mergeVertices(g, 1e-4);
      hg.computeVertexNormals();
      const hull = new THREE.Mesh(hg, hullMat(Math.min(0.011, Math.max(0.0025, size * 0.035))));
      hull.name = name + '_hull';
      mesh.add(hull);
      if (name === 'Cape') mesh.userData.deform.push({ attr: hg.attributes.position, rest: Float32Array.from(hg.attributes.position.array) });
    }

    const crease = Object.entries(CREASE).find(([k]) => name.startsWith(k));
    if (crease) {
      const edges = new THREE.EdgesGeometry(geo, crease[1]).attributes.position.array;
      for (const [amp, seed, px, a] of [[0.004, 11, 2.2, 1], [0.008, 97, 1.1, 0.7]]) {
        const lg = new LineSegmentsGeometry();
        const pos = wobble(edges, amp, seed + name.length);
        lg.setPositions(pos);
        const line = new LineSegments2(lg, lineMat(px, a));
        line.renderOrder = 2;
        mesh.add(line);
        if (name === 'Cape') mesh.userData.deform.push({ attr: lg.attributes.instanceStart.data, rest: Float32Array.from(pos) });
      }
    }
    if (name === 'Cape') mesh.userData.deform.push({ attr: geo.attributes.position, rest: Float32Array.from(geo.attributes.position.array) });
  }
}

export const setLineResolution = (w, h) => lineMats.forEach((m) => m.resolution.set(w, h));
