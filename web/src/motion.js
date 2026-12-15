import * as THREE from 'three';
import { HEX, glsl, NOISE } from './palette.js';

const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// ---- blade swing: wind-up, fast cut, hold, slow return (radians about the view axis)
const PERIOD = 4.4;
export function swingAngle(t) {
  const p = (t % PERIOD) / PERIOD;
  const wind = 0.26 * sstep(0, 0.5, p);                    // slight pull back
  const cut = -2.0 * sstep(0.5, 0.64, p);                  // the cut
  const back = 1.74 * sstep(0.8, 1.0, p);                  // return to guard
  return wind + cut + back + 0.03 * Math.sin(t * 2.3);
}

// ---- cape: chain of damped springs driven by gusts and by the sword's own motion.
const SEGS = 6;
const K = 38, C = 5.2; // stiffness, damping: dampened, slightly delayed
const gust = (t) => 0.55 * Math.sin(t * 0.7) + 0.35 * Math.sin(t * 1.9 + 1.0) + 0.2 * Math.sin(t * 3.3 + 2.1);

export function setupMotion(ronin, scene) {
  const katana = ronin.getObjectByName('Katana');
  const cape = ronin.getObjectByName('Cape');
  const baseQ = katana.quaternion.clone();
  const axis = new THREE.Vector3(0, 0, 1)
    .applyQuaternion(ronin.getWorldQuaternion(new THREE.Quaternion()).invert()); // view axis in figure space
  const qs = new THREE.Quaternion();

  // cape rest shape
  const pos = cape.geometry.attributes.position;
  const rest = Float32Array.from(pos.array);
  const lines = cape.userData.lines || [];
  const off = new Float64Array(SEGS), vel = new Float64Array(SEGS);
  const bend = (x, y, z, out, i) => {
    const w = Math.min(1, Math.max(0, -x / 1.9));
    const f = w * (SEGS - 1), i0 = Math.floor(f), i1 = Math.min(SEGS - 1, i0 + 1), m = f - i0;
    const o = off[i0] * (1 - m) + off[i1] * m;
    const e = w * w;
    out[i] = x + 0.05 * o * e;
    out[i + 1] = y + 0.55 * o * e;      // flutter up and down
    out[i + 2] = z + 0.30 * o * e * (y > 1 ? 1 : -1);
  };

  // ---- trail ribbon: last N blade samples (tip and mid-blade), shaded in rust
  const N = 40;
  const tg = new THREE.BufferGeometry();
  const tp = new Float32Array(N * 2 * 3), ta = new Float32Array(N * 2), ts = new Float32Array(N * 2);
  for (let i = 0; i < N; i++) { ta[i * 2] = ta[i * 2 + 1] = i / (N - 1); ts[i * 2] = 0; ts[i * 2 + 1] = 1; }
  const idx = [];
  for (let i = 0; i < N - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  tg.setAttribute('position', new THREE.BufferAttribute(tp, 3).setUsage(THREE.DynamicDrawUsage));
  tg.setAttribute('aAge', new THREE.BufferAttribute(ta, 1));
  tg.setAttribute('aSide', new THREE.BufferAttribute(ts, 1));
  tg.setIndex(idx);
  const trailMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, depthTest: false, transparent: true,
    vertexShader: 'attribute float aAge; attribute float aSide; varying float vAge; varying float vSide; varying vec2 vP; void main(){ vAge=aAge; vSide=aSide; vP=position.xy; gl_Position = projectionMatrix*viewMatrix*vec4(position,1.); }',
    fragmentShader: /* glsl */ `
      varying float vAge; varying float vSide; varying vec2 vP; ${NOISE}
      void main(){
        float n = fbm(vec2(vAge * 11., vSide * 15.));
        float fresh = 1. - vAge;
        // painterly dissolve: dry-brush gaps open up as the stroke ages (no soft alpha)
        if (fresh * 1.5 + (n - .5) * .9 < .45) discard;
        // bristle gaps along the stroke
        if (fract(vSide * 9. + n * 2.) < .12 * vAge) discard;
        vec3 col = ${glsl(HEX.rust)};
        if (vSide > .93 - .05 * n) col = ${glsl(HEX.ink)};     // inked leading edge
        gl_FragColor = vec4(col, 1.);
      }`,
  });
  const trail = new THREE.Mesh(tg, trailMat);
  trail.frustumCulled = false;
  trail.renderOrder = 3;
  scene.add(trail);
  const hist = []; // {t, a:Vector3, b:Vector3}
  const A = new THREE.Vector3(0.79, -0.05, 0), B = new THREE.Vector3(1.04, -0.09, 0);
  const prev = { ang: 0, t: 0 };

  return function update(t) {
    const dt = Math.min(0.05, Math.max(0.001, t - prev.t));
    // sword
    const ang = swingAngle(t);
    qs.setFromAxisAngle(axis, ang);
    katana.quaternion.copy(baseQ).premultiply(qs);
    const angVel = (ang - prev.ang) / dt;
    prev.ang = ang; prev.t = t;

    // cape springs: first segment follows gust + sword slipstream, rest follow their neighbour
    const drive = gust(t) - 0.04 * angVel;
    for (let i = 0; i < SEGS; i++) {
      const target = i === 0 ? drive : off[i - 1];
      vel[i] += (K * (target - off[i]) - C * vel[i]) * dt;
      off[i] += vel[i] * dt;
    }
    const out = pos.array;
    for (let i = 0; i < out.length; i += 3) bend(rest[i], rest[i + 1], rest[i + 2], out, i);
    pos.needsUpdate = true;
    for (const { lg, base } of lines) {
      const arr = lg.attributes.instanceStart.data.array;
      for (let i = 0; i < base.length; i += 3) bend(base[i], base[i + 1], base[i + 2], arr, i);
      lg.attributes.instanceStart.data.needsUpdate = true;
    }

    // trail
    katana.updateWorldMatrix(true, false);
    hist.unshift({ t, a: katana.localToWorld(A.clone()), b: katana.localToWorld(B.clone()) });
    if (hist.length > N) hist.pop();
    for (let i = 0; i < N; i++) {
      const h = hist[Math.min(i, hist.length - 1)];
      const age = Math.min(1, (t - h.t) / 0.6);
      tp.set([h.a.x, h.a.y, 0.9, h.b.x, h.b.y, 0.9], i * 6);
      ta[i * 2] = ta[i * 2 + 1] = i < hist.length ? age : 1;
    }
    tg.attributes.position.needsUpdate = true;
    tg.attributes.aAge.needsUpdate = true;
  };
}
