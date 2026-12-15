import * as THREE from 'three';
import { HEX, glsl, NOISE } from './palette.js';

const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// ---- sword cycle: high guard -> wind-up -> fast cut -> hold -> slow return
const PERIOD = 4.8;
export function swing(t) {
  const p = (t % PERIOD) / PERIOD;
  const wind = -0.22 * sstep(0.0, 0.5, p);
  const cut = 2.25 * sstep(0.5, 0.62, p);
  const back = -2.03 * sstep(0.78, 1.0, p);
  return wind + cut + back;
}

// ---- cape: chain of damped springs; first link follows gusts and the sword's slipstream
const SEGS = 6, K = 34, C = 4.8;
const gust = (t) => 0.55 * Math.sin(t * 0.7) + 0.35 * Math.sin(t * 1.9 + 1) + 0.2 * Math.sin(t * 3.3 + 2.1);
const ANCHOR = new THREE.Vector3(0, 1.42, -0.075), CAPE_LEN = 1.55;

export function setupMotion(ronin, scene) {
  const shoulder = ronin.getObjectByName('ShoulderR');
  const elbow = ronin.getObjectByName('ElbowR');
  const wrist = ronin.getObjectByName('WristR');
  const katana = ronin.getObjectByName('Katana');
  const cape = ronin.getObjectByName('Cape');
  const deform = cape.userData.deform || [];

  const off = new Float64Array(SEGS), vel = new Float64Array(SEGS);
  const bend = (rest, out, i) => {
    const x = rest[i], y = rest[i + 1], z = rest[i + 2];
    const w = Math.min(1, Math.hypot(x - ANCHOR.x, y - ANCHOR.y, z - ANCHOR.z) / CAPE_LEN);
    const f = w * (SEGS - 1), i0 = Math.floor(f), i1 = Math.min(SEGS - 1, i0 + 1), m = f - i0;
    const o = (off[i0] * (1 - m) + off[i1] * m) * w * w;
    out[i] = x + 0.12 * o;
    out[i + 1] = y + 0.5 * o;
    out[i + 2] = z + 0.28 * o * Math.sign(x - ANCHOR.x || 1) * -1;
  };

  // ---- trail ribbon between two points on the blade, history of world-space samples
  const N = 44;
  const tg = new THREE.BufferGeometry();
  const tp = new Float32Array(N * 6), ta = new Float32Array(N * 2), ts = new Float32Array(N * 2);
  for (let i = 0; i < N; i++) { ts[i * 2] = 0; ts[i * 2 + 1] = 1; }
  const idx = [];
  for (let i = 0; i < N - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  tg.setAttribute('position', new THREE.BufferAttribute(tp, 3).setUsage(THREE.DynamicDrawUsage));
  tg.setAttribute('aAge', new THREE.BufferAttribute(ta, 1));
  tg.setAttribute('aSide', new THREE.BufferAttribute(ts, 1));
  tg.setIndex(idx);
  const trailMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, transparent: true, depthWrite: false,
    vertexShader: 'attribute float aAge; attribute float aSide; varying float vAge; varying float vSide; void main(){ vAge = aAge; vSide = aSide; gl_Position = projectionMatrix*viewMatrix*vec4(position,1.); }',
    fragmentShader: /* glsl */ `
      varying float vAge; varying float vSide; ${NOISE}
      void main(){
        float n = fbm(vec2(vAge * 11., vSide * 15.));
        float fresh = 1. - vAge;
        if (fresh * 1.5 + (n - .5) * .9 < .45) discard;          // dry-brush gaps open with age
        if (fract(vSide * 9. + n * 2.) < .12 * vAge) discard;    // bristle gaps
        vec3 col = ${glsl(HEX.rust)};
        if (vSide > .93 - .05 * n) col = ${glsl(HEX.ink)};       // inked leading edge
        gl_FragColor = vec4(col, 1.);
      }`,
  });
  const trail = new THREE.Mesh(tg, trailMat);
  trail.frustumCulled = false;
  trail.renderOrder = 3;
  scene.add(trail);
  const hist = [];
  const A = new THREE.Vector3(0.45, -0.014, 0), B = new THREE.Vector3(0.76, -0.045, 0); // blade-local (X along blade)
  let prevAng = 0, prevT = 0;

  return function update(t) {
    const dt = Math.min(0.05, Math.max(0.001, t - prevT));
    const ang = swing(t);
    // whole arm swings about the shoulder; elbow opens up through the cut; wrist snaps last
    shoulder.rotation.set(ang, 0, 0);
    elbow.rotation.set(-0.6 * Math.max(0, ang) / 2.25 + 0.15 * Math.sin(t * 1.3) * 0.1, 0, 0);
    wrist.rotation.set(0.35 * Math.max(0, ang - 1.2), 0, 0);
    const angVel = (ang - prevAng) / dt;
    prevAng = ang; prevT = t;

    const drive = gust(t) - 0.03 * angVel;
    for (let i = 0; i < SEGS; i++) {
      const target = i === 0 ? drive : off[i - 1];
      vel[i] += (K * (target - off[i]) - C * vel[i]) * dt;
      off[i] += vel[i] * dt;
    }
    for (const { attr, rest } of deform) {
      const arr = attr.array;
      for (let i = 0; i < rest.length; i += 3) bend(rest, arr, i);
      attr.needsUpdate = true;
    }

    ronin.updateWorldMatrix(true, true);
    hist.unshift({ t, a: katana.localToWorld(A.clone()), b: katana.localToWorld(B.clone()) });
    if (hist.length > N) hist.pop();
    for (let i = 0; i < N; i++) {
      const h = hist[Math.min(i, hist.length - 1)];
      const age = i < hist.length ? Math.min(1, (t - h.t) / 0.6) : 1;
      tp.set([h.a.x, h.a.y, h.a.z, h.b.x, h.b.y, h.b.z], i * 6);
      ta[i * 2] = ta[i * 2 + 1] = age;
    }
    tg.attributes.position.needsUpdate = true;
    tg.attributes.aAge.needsUpdate = true;
    prevT = t;
  };
}
