import * as THREE from 'three';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js';
import { HEX, glsl, NOISE } from './palette.js';

// Which palette colour each Blender object is filled with.
const FILL = [
  [/^(Hakama|LegFront|LegBack)/, HEX.teal],
  [/^(Torso|Collar|UpperArm|Forearm|Kasa|Flap)/, HEX.paper],
  [/^(Head|Neck|Hand|Katana)/, HEX.cream],
  [/^(Sash|Foot|Hair|Ponytail)/, HEX.ink],
  [/^Cape/, HEX.rust],
];
const PLANAR = /^(Cape|Flap)/; // single-sheet cloth: no hull, edges only

const fillMat = (hex) => new THREE.ShaderMaterial({
  side: THREE.DoubleSide,
  uniforms: {},
  vertexShader: 'varying vec3 vW; void main(){ vW = (modelMatrix * vec4(position,1.)).xyz; gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(position,1.); }',
  fragmentShader: /* glsl */ `
    varying vec3 vW; ${NOISE}
    void main(){
      vec3 base = ${glsl(hex)};
      // flat colour; dry-brush: long vertical strokes, hard-edged, 14% darker
      float n = fbm(vec2(vW.x * 7., vW.y * 38.));
      float bristle = smoothstep(.55, .60, n);
      float fleck = step(.96, vnoise(vW.xy * 90.));
      gl_FragColor = vec4(base * (1. - .09 * bristle) + fleck * .04, 1.);
    }`,
});

// Inverted-hull ink contour: back faces pushed along smoothed normals, width varies like pressure.
const hullMat = (width) => new THREE.ShaderMaterial({
  side: THREE.BackSide,
  uniforms: { uW: { value: width } },
  vertexShader: /* glsl */ `
    uniform float uW; ${NOISE}
    void main(){
      vec3 wp = (modelMatrix * vec4(position,1.)).xyz;
      float w = uW * (.55 + .9 * fbm(wp.xy * 6.5 + wp.z * 3.));
      vec3 n = normalize(mat3(modelMatrix) * normal);
      gl_Position = projectionMatrix * viewMatrix * vec4(wp + n * w, 1.);
    }`,
  fragmentShader: `void main(){ gl_FragColor = vec4(${glsl(HEX.ink)}, 1.); }`,
});

const lineMats = [];
const lineMat = (px, alpha = 1) => {
  const m = new LineMaterial({ color: HEX.ink, linewidth: px, transparent: alpha < 1, opacity: alpha, worldUnits: false });
  lineMats.push(m);
  return m;
};

// Hand-wobbled copy of an edge set: each edge split in 3 with jittered joints.
function wobble(edgePositions, amp, seed) {
  const out = [];
  let s = seed;
  const r = () => ((s = (s * 16807) % 2147483647) / 2147483647 - 0.5) * 2 * amp;
  for (let i = 0; i < edgePositions.length; i += 6) {
    const a = new THREE.Vector3().fromArray(edgePositions, i);
    const b = new THREE.Vector3().fromArray(edgePositions, i + 3);
    const pts = [a, a.clone().lerp(b, 1 / 3), a.clone().lerp(b, 2 / 3), b];
    for (let k = 1; k < 3; k++) pts[k].add(new THREE.Vector3(r(), r(), r()));
    if (amp > 0.006) { pts[0].add(new THREE.Vector3(r(), r(), 0).multiplyScalar(.5)); }
    for (let k = 0; k < 3; k++) out.push(pts[k].x, pts[k].y, pts[k].z, pts[k + 1].x, pts[k + 1].y, pts[k + 1].z);
  }
  return out;
}

export function paintFigure(root) {
  const meshes = [];
  root.traverse((o) => { if (o.isMesh) meshes.push(o); });
  for (const mesh of meshes) {
    const name = mesh.name;
    const fill = FILL.find(([re]) => re.test(name));
    if (!fill) continue;
    const planar = PLANAR.test(name);
    const geo = mesh.geometry;
    mesh.material = fillMat(fill[1]);

    if (!planar) {
      const g = geo.clone();
      g.deleteAttribute('uv'); g.deleteAttribute('normal');
      const hg = mergeVertices(g, 1e-4);
      hg.computeVertexNormals();
      const hull = new THREE.Mesh(hg, hullMat(0.042));
      mesh.add(hull);
    }

    // inner fold / crease lines; cloth and blade get a lower crease threshold
    const angle = /Katana/.test(name) ? 28 : planar ? 42 : 62;
    const edges = new THREE.EdgesGeometry(geo, angle).attributes.position.array;
    for (const [amp, seed, px, a] of [[0.007, 11, 3.2, 1], [0.012, 97, 1.6, 0.7]]) {
      const lg = new LineSegmentsGeometry();
      const pos = wobble(edges, amp, seed + name.length);
      lg.setPositions(pos);
      if (/^Cape/.test(name)) (mesh.userData.lines ||= []).push({ lg, base: Float32Array.from(pos) });
      const line = new LineSegments2(lg, lineMat(px, a));
      line.renderOrder = 2;
      mesh.add(line);
    }
  }
}

export const setLineResolution = (w, h) => lineMats.forEach((m) => m.resolution.set(w, h));


