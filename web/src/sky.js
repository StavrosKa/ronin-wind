import * as THREE from 'three';

// Shared animated uniforms
export const U = { uTime: { value: 0 }, uWind: { value: 0.35 }, uRays: { value: 1 } };

export const SUN_DIR = new THREE.Vector3(0.82, 0.30, 0.34).normalize(); // behind the figure, upper right of the default view

const NOISE = /* glsl */ `
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y);
}
float fbm(vec2 p){ float a = .5, s = 0.; for(int i=0;i<5;i++){ s += a*vnoise(p); p = p*2.03 + 7.1; a *= .5; } return s; }
`;

// ------------------------------------------------------------------ sky
// Stormy painted sky: warped clouds, a hidden sun glowing through them, god-ray streaks.
// Lives on a plane glued to the camera; sun position and horizon are re-projected every frame.
const skyFrag = /* glsl */ `
precision highp float;
uniform vec2 uRes; uniform float uTime, uHorizon, uYaw, uRays, uSunVis; uniform vec2 uSunUV;
${NOISE}
void main(){
  vec2 uv = gl_FragCoord.xy / uRes;
  float asp = uRes.x / uRes.y;
  float h = uv.y - uHorizon;
  float t = uTime * .012;

  float base = mix(.30, .015, pow(smoothstep(-.02, .75, h), .55));
  vec2 p = vec2(uv.x * asp * 1.1 + uYaw * 1.6, uv.y * 1.6);
  vec2 q = vec2(fbm(p * 1.3 + vec2(t, 0.)), fbm(p * 1.3 + vec2(5.2, 1.3) - t));
  float c = fbm(p * vec2(1.5, 3.0) + q * 2.6 + vec2(t * 2., 0.));
  float dens = smoothstep(.40, .56, c);

  vec2 d2 = (uv - uSunUV) * vec2(asp, 1.);
  float sd = length(d2);
  float lit = exp(-sd * 1.35) * uSunVis;
  float glow = (exp(-sd * 1.8) * 3.2 + exp(-sd * 8.) * 9.) * uSunVis;

  // cloud bodies: dark on the far side, glowing rims towards the sun
  float body = mix(.0, 1.7, pow(clamp(lit * 1.3, 0., 1.), 1.6) * smoothstep(.2, .85, c));
  vec3 col = vec3(mix(base, body, dens * .92));
  col += glow * (.35 + .65 * (1. - dens * .8));

  // rays
  float ang = atan(d2.y, d2.x);
  float rr = fbm(vec2(ang * 7.5, uTime * .03));
  float rays = pow(smoothstep(.42, .88, rr), 1.6) * exp(-sd * 1.0) * uRays * uSunVis;
  col += rays * 1.5;

  // far treeline / hills silhouette at the horizon, softened by mist
  float ridge = .012 + .035 * fbm(vec2(uv.x * asp * 3. + uYaw * 3., 3.)) + .02 * smoothstep(.3, 1., fbm(vec2(uv.x * asp * 1.2 + uYaw * 3., 9.)));
  float sil = smoothstep(ridge, ridge - .008, h) * smoothstep(-.04, .0, h);
  col = mix(col, vec3(.10), sil * .9);
  col = mix(col, vec3(.45), smoothstep(.02, -.02, h) * .5);
  gl_FragColor = vec4(col * .75, 1.);
}
`;

export function makeSky(camera, renderer) {
  const mat = new THREE.ShaderMaterial({
    uniforms: {
      uRes: { value: new THREE.Vector2(1600, 900) }, uTime: U.uTime, uRays: U.uRays,
      uHorizon: { value: 0.4 }, uYaw: { value: 0 }, uSunUV: { value: new THREE.Vector2(0.7, 0.6) }, uSunVis: { value: 1 },
    },
    vertexShader: 'void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: skyFrag, depthWrite: false, depthTest: false,
  });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(4, 4), mat);
  mesh.position.z = -50;
  mesh.scale.set(40, 40, 1);
  mesh.renderOrder = -10;
  mesh.frustumCulled = false;
  camera.add(mesh);
  const fwd = new THREE.Vector3(), v = new THREE.Vector3();
  return {
    update(res) {
      mat.uniforms.uRes.value.set(res.x, res.y);
      camera.getWorldDirection(fwd);
      const pitch = Math.asin(THREE.MathUtils.clamp(fwd.y, -1, 1));
      mat.uniforms.uHorizon.value = 0.5 - Math.tan(pitch) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
      mat.uniforms.uYaw.value = Math.atan2(fwd.x, fwd.z);
      v.copy(camera.position).addScaledVector(SUN_DIR, 200).project(camera);
      const vis = SUN_DIR.dot(fwd) > 0 ? 1 : 0;
      mat.uniforms.uSunUV.value.set(vis ? (v.x + 1) / 2 : 0.5 - SUN_DIR.dot(new THREE.Vector3().crossVectors(fwd, camera.up)) * 4, vis ? (v.y + 1) / 2 : 0.6);
      mat.uniforms.uSunVis.value = vis ? 1 : 0.25;
    },
  };
}

// ---------------------------------------------------- environment map for metal sheen
export function makeEnvironment(renderer) {
  const env = new THREE.Scene();
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    uniforms: { uSun: { value: SUN_DIR } },
    vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: /* glsl */ `varying vec3 vD; uniform vec3 uSun;
      void main(){
        vec3 d = normalize(vD);
        vec3 c = mix(vec3(.02), vec3(.55, .57, .6), smoothstep(-.15, .5, d.y));
        float s = max(dot(d, uSun), 0.);
        c += vec3(1., .93, .82) * (pow(s, 240.) * 40. + pow(s, 12.) * 1.4);
        gl_FragColor = vec4(c, 1.);
      }`,
  });
  env.add(new THREE.Mesh(new THREE.SphereGeometry(50, 32, 16), m));
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(env, 0.03).texture;
  pm.dispose();
  return tex;
}

// ------------------------------------------------------------------ ground
function streakTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = '#808080';
  g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 2600; i++) {            // long horizontal dry-brush strokes
    const v = 90 + Math.random() * 90;
    g.strokeStyle = `rgba(${v},${v},${v},${0.12 + Math.random() * 0.2})`;
    g.lineWidth = 0.6 + Math.random() * 2.2;
    const x = Math.random() * 512, y = Math.random() * 512, l = 30 + Math.random() * 140;
    g.beginPath(); g.moveTo(x, y); g.lineTo(x + l, y + (Math.random() - 0.5) * 6); g.stroke();
  }
  for (let i = 0; i < 1800; i++) {            // scattered pale specks
    g.fillStyle = `rgba(255,255,255,${Math.random() * 0.5})`;
    g.fillRect(Math.random() * 512, Math.random() * 512, 1 + Math.random() * 2, 1 + Math.random());
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(30, 30);
  t.anisotropy = 8;
  return t;
}

export function makeGround() {
  const tex = streakTexture();
  const mesh = new THREE.Mesh(
    new THREE.CircleGeometry(90, 64).rotateX(-Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0x121211, roughness: 1, metalness: 0, bumpMap: tex, bumpScale: 2.5, map: tex }),
  );
  mesh.receiveShadow = true;
  return mesh;
}

// ------------------------------------------------ drifting dust, ash and mist specks
export function makeParticles(count = 1600) {
  const pos = new Float32Array(count * 3), seed = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) {
    pos.set([(Math.random() - 0.5) * 16, Math.random() * 4.2, (Math.random() - 0.5) * 16], i * 3);
    seed.set([Math.random(), Math.random(), Math.random(), 0.4 + Math.random() * 1.4], i * 4);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('aSeed', new THREE.BufferAttribute(seed, 4));
  const m = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { uTime: U.uTime, uWind: U.uWind, uVis: { value: 1 }, uScale: { value: 40 } },
    vertexShader: /* glsl */ `
      attribute vec4 aSeed; uniform float uTime, uWind, uScale; varying float vA;
      void main(){
        vec3 p = position;
        float sp = .12 + uWind * 1.6;
        p.z = mod(p.z - uTime * sp * (.5 + aSeed.x) + 8., 16.) - 8.;       // wind blows toward -Z
        p.x += sin(uTime * .5 + aSeed.y * 6.28) * .25;
        p.y += sin(uTime * .7 + aSeed.z * 6.28) * .12;
        vec4 mv = modelViewMatrix * vec4(p, 1.);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = aSeed.w * uScale / -mv.z;
        vA = (.25 + .6 * aSeed.x) * smoothstep(-8., -5., p.z) * smoothstep(8., 5., p.z);
      }`,
    fragmentShader: /* glsl */ `varying float vA; uniform float uVis;
      void main(){ float d = length(gl_PointCoord - .5); if (d > .5) discard; gl_FragColor = vec4(vec3(1.), vA * uVis * smoothstep(.5, .15, d)); }`,
  });
  const pts = new THREE.Points(g, m);
  pts.frustumCulled = false;
  return { points: pts, material: m };
}
