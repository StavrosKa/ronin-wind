import * as THREE from 'three';
import { U } from './sky.js';

const B = (x, y, z) => new THREE.Vector3(x, z, -y); // Blender axes -> three axes
const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// ---- katana poses: origin O sits at the tsuba, d is the blade direction (figure space)
const A_SAYA = B(0.12, 0.95, -0.28).normalize();
const MOUTH = B(0.12, -0.14, 1.0);
const POSES = {
  idle: { O: MOUTH.clone(), d: A_SAYA.clone() },
  draw: { O: MOUTH.clone().addScaledVector(A_SAYA, -0.19), d: A_SAYA.clone() },
  guard: { O: B(-0.12, -0.40, 1.27), d: B(0.0, -0.9, 0.42).normalize() },
};

// slash: hand circles the shoulder; a is the swing angle about the body's lateral axis
const CENTER = B(-0.2, 0.0, 1.35), D0 = B(-0.1, 0.5, 0.86).normalize();
const rx = (v, a) => { // rotate Blender-space vector about X, then convert
  return v;
};
function slashPose(a) {
  const bo = new THREE.Vector3(0, 0, 0.45), bd = new THREE.Vector3(-0.1, 0.5, 0.86).normalize();
  const rot = (v) => new THREE.Vector3(v.x, v.y * Math.cos(a) - v.z * Math.sin(a), v.y * Math.sin(a) + v.z * Math.cos(a));
  const o = rot(bo), d = rot(bd);
  return { O: B(-0.2 + o.x, o.y, 1.35 + o.z), d: B(d.x, d.y, d.z).normalize() };
}
const SLASH_LEN = 1.9;
function slashAngle(ts) {
  if (ts < 0.55) return -0.55 * sstep(0, 0.55, ts);
  if (ts < 0.8) return -0.55 + 2.75 * sstep(0.55, 0.8, ts);
  return 2.2;
}

export function setupMotion(ronin, scene) {
  const shoulder = ronin.getObjectByName('ShoulderR');
  const elbow = ronin.getObjectByName('ElbowR');
  const katana = ronin.getObjectByName('Katana');
  const S = shoulder.position.clone();
  const restUpper = elbow.position.clone(), restFore = ronin.getObjectByName('WristR').position.clone();
  const L1 = restUpper.length(), L2 = restFore.length();
  restUpper.normalize(); restFore.normalize();
  const POLE = new THREE.Vector3(-1, -0.35, -0.15).normalize();

  const cur = { O: POSES.idle.O.clone(), d: POSES.idle.d.clone() };
  let pose = 'idle', slashT = -1, prevO = cur.O.clone(), prevT = 0;
  const q = new THREE.Quaternion(), qs = new THREE.Quaternion(), qf = new THREE.Quaternion();
  const BASE = new THREE.Vector3(1, 0, 0);

  // ---- trail ribbon: brush stroke following the blade
  const N = 46;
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
    uniforms: { uStr: { value: 0 } },
    vertexShader: 'attribute float aAge; attribute float aSide; varying float vAge; varying float vSide; void main(){ vAge = aAge; vSide = aSide; gl_Position = projectionMatrix*viewMatrix*vec4(position,1.); }',
    fragmentShader: /* glsl */ `varying float vAge; varying float vSide; uniform float uStr;
      float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
        return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
      void main(){
        float n = vn(vec2(vAge * 12., vSide * 16.)) * .6 + vn(vec2(vAge * 30., vSide * 40.)) * .4;
        float fresh = 1. - vAge;
        if (fresh * 1.5 + (n - .5) * .9 < .42) discard;
        if (fract(vSide * 11. + n * 2.) < .16 * vAge) discard;
        float edge = smoothstep(.0, .25, vSide) * smoothstep(1., .75, vSide);
        gl_FragColor = vec4(vec3(1.1 + edge * .6) * uStr, 1.);
      }`,
  });
  const trail = new THREE.Mesh(tg, trailMat);
  trail.frustumCulled = false;
  trail.renderOrder = 3;
  scene.add(trail);
  const hist = [];
  const PA = new THREE.Vector3(0.6, -0.02, 0), PB = new THREE.Vector3(0.75, -0.046, 0);
  let trailStr = 0;

  const solveArm = (T) => {
    const toT = T.clone().sub(S);
    const d = THREE.MathUtils.clamp(toT.length(), Math.abs(L1 - L2) + 0.01, (L1 + L2) * 0.999);
    const u = toT.normalize();
    const cosA = THREE.MathUtils.clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
    const alpha = Math.acos(cosA);
    const pp = POLE.clone().addScaledVector(u, -POLE.dot(u)).normalize();
    const upper = u.clone().multiplyScalar(Math.cos(alpha)).addScaledVector(pp, Math.sin(alpha)).normalize();
    const E = S.clone().addScaledVector(upper, L1);
    const hand = S.clone().addScaledVector(u, d);
    const fore = hand.sub(E).normalize();
    qs.setFromUnitVectors(restUpper, upper);
    shoulder.quaternion.copy(qs);
    qf.setFromUnitVectors(restFore, fore);
    elbow.quaternion.copy(qs).invert().multiply(qf);
  };

  const api = {
    setPose(p) { pose = p; if (p === 'slash') slashT = 0; },
    get pose() { return pose; },
    setWind(v) { api.windTarget = v; },
    windTarget: U.uWind.value,
    update(t) {
      const dt = Math.min(0.05, Math.max(0.001, t - prevT));
      prevT = t;
      U.uWind.value += (api.windTarget - U.uWind.value) * Math.min(1, dt * 2);

      let target = POSES[pose] || POSES.guard, k = 5;
      if (slashT >= 0) {
        slashT += dt;
        const a = slashAngle(slashT);
        target = slashPose(a);
        k = slashT > 0.5 && slashT < 0.85 ? 42 : 9;
        if (slashT > SLASH_LEN) { slashT = -1; pose = 'guard'; }
      }
      const f = 1 - Math.exp(-k * dt);
      cur.O.lerp(target.O, f);
      cur.d.lerp(target.d, f).normalize();

      katana.position.copy(cur.O);
      katana.quaternion.setFromUnitVectors(BASE, cur.d);
      katana.updateMatrixWorld(true);
      solveArm(katana.localToWorld(new THREE.Vector3(-0.12, 0, 0)));

      // trail strength follows blade speed
      const speed = cur.O.distanceTo(prevO) / dt; prevO.copy(cur.O);
      const tipSpeed = speed + cur.d.length();
      trailStr += ((slashT >= 0 && slashT > 0.5 ? 1 : 0.0) - trailStr) * Math.min(1, dt * 6);
      trailMat.uniforms.uStr.value = trailStr;
      ronin.updateWorldMatrix(true, true);
      hist.unshift({ t, a: katana.localToWorld(PA.clone()), b: katana.localToWorld(PB.clone()) });
      if (hist.length > N) hist.pop();
      for (let i = 0; i < N; i++) {
        const h = hist[Math.min(i, hist.length - 1)];
        tp.set([h.a.x, h.a.y, h.a.z, h.b.x, h.b.y, h.b.z], i * 6);
        ta[i * 2] = ta[i * 2 + 1] = i < hist.length ? Math.min(1, (t - h.t) / 0.42) : 1;
      }
      tg.attributes.position.needsUpdate = true;
      tg.attributes.aAge.needsUpdate = true;
    },
  };
  return api;
}
