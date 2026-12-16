import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { U, SUN_DIR, makeSky, makeEnvironment, makeGround, makeParticles } from './sky.js';
import { loadFigure } from './figure.js';
import { setupMotion } from './motion.js';
import { createPost } from './post.js';

const stage = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.toneMapping = THREE.NoToneMapping; // the post pass owns tone mapping and the final grade
renderer.shadowMap.enabled = true;
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
stage.insertBefore(renderer.domElement, stage.firstChild);

const gltfLoader = new GLTFLoader().setDRACOLoader(new DRACOLoader().setDecoderPath('/draco/'));
const figureLoad = loadFigure(gltfLoader, '/models/ronin.glb'); // fetch + parse while the rest of the scene is set up
const camera = new THREE.PerspectiveCamera(30, 16 / 9, 0.1, 250);
const scene = new THREE.Scene();
scene.add(camera);
scene.fog = new THREE.FogExp2(new THREE.Color().setRGB(0.5, 0.5, 0.5, THREE.LinearSRGBColorSpace), 0.032);

// ---- camera presets, orbit
const TARGET = new THREE.Vector3(0.0, 1.1, 0.12);
const VIEWS = {
  profile: new THREE.Vector3(-3.7, 1.2, 0.25),
  q3: new THREE.Vector3(-3.2, 1.4, 2.6),
  front: new THREE.Vector3(0.9, 1.35, 4.5),
  back: new THREE.Vector3(3.5, 1.55, -4.2),
};
camera.position.copy(VIEWS.profile);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(TARGET);
controls.enableDamping = true;
controls.enablePan = false;
controls.minDistance = 2.4;
controls.maxDistance = 9;
controls.minPolarAngle = 1.15;
controls.maxPolarAngle = 1.75;
controls.autoRotateSpeed = 0.7;
controls.update();
let tween = null;
function goView(name) { tween = { from: camera.position.clone(), to: VIEWS[name].clone(), t: 0 }; }

// ---- light: hidden sun behind the figure (rim + long shadow), soft warm key and cool fill from the camera side
scene.environment = makeEnvironment(renderer);
scene.environmentIntensity = 1.0;
const sun = new THREE.DirectionalLight(0xfff0dc, 4.2);
sun.position.copy(SUN_DIR).multiplyScalar(14);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -3.2, right: 3.2, top: 3.2, bottom: -3.2, near: 1, far: 30 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.025;
scene.add(sun, sun.target);
scene.add(new THREE.HemisphereLight(0x8a8f96, 0x1a1a18, 1.3));
const key = new THREE.DirectionalLight(0xffe6c8, 2.6);
key.position.set(-4, 5, 2.5);
scene.add(key);
const fill = new THREE.DirectionalLight(0xb7c3cf, 3.2);
fill.position.set(-6, 3, 1);
scene.add(fill);

performance.mark('a-start'); const sky = makeSky(camera, renderer);
scene.add(makeGround());
const dust = makeParticles();
scene.add(dust.points);

performance.mark('b-env'); const ronin = await figureLoad;
performance.mark('c-glb'); scene.add(ronin);
const motion = setupMotion(ronin, scene);
const post = createPost(renderer);

performance.mark('d-post'); const res = new THREE.Vector2();
function resize() {
  const w = stage.clientWidth, h = stage.clientHeight, dpr = renderer.getPixelRatio();
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  res.set(Math.round(w * dpr), Math.round(h * dpr));
  post.resize(res.x, res.y);
  dust.material.uniforms.uScale.value = 34 * dpr * (h / 720);
}
resize();
new ResizeObserver(resize).observe(stage);

// ---- UI
const $ = (s) => document.querySelector(s);
const groups = {
  pose: (v) => motion.setPose(v),
  cam: (v) => goView(v),
  wind: (v) => motion.setWind(parseFloat(v)),
  grade: (v) => post.setGrade(v),
};
function mark(group, v) { group.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.v === v)); }
document.querySelectorAll('.row[data-group]').forEach((row) => {
  row.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-v]');
    if (!b) return;
    groups[row.dataset.group](b.dataset.v);
    mark(row, b.dataset.v);
  });
});
const toggle = (sel, fn) => $(sel).addEventListener('click', (e) => { e.currentTarget.classList.toggle('on'); fn(e.currentTarget.classList.contains('on')); });
toggle('#orbit', (on) => { controls.autoRotate = on; });
toggle('#rays', (on) => { U.uRays.value = on ? 1 : 0; });
toggle('#dust', (on) => { dust.material.uniforms.uVis.value = on ? 1 : 0; });
toggle('#shadow', (on) => { sun.castShadow = on; });
$('#paint').addEventListener('input', (e) => { post.uniforms.uPaint.value = parseFloat(e.target.value); });
$('#hide').addEventListener('click', () => $('#ui').classList.add('hidden'));
$('#toggle').addEventListener('click', () => $('#ui').classList.remove('hidden'));
const POSE_KEYS = { 1: 'idle', 2: 'draw', 3: 'guard', 4: 'slash' };
addEventListener('keydown', (e) => {
  if (POSE_KEYS[e.key]) { motion.setPose(POSE_KEYS[e.key]); mark($('.row[data-group=pose]'), POSE_KEYS[e.key]); }
  if (e.key === 'h' || e.key === 'H') $('#ui').classList.toggle('hidden');
});
// after a slash the pose settles into guard: reflect that on the buttons
setInterval(() => { if (motion.pose === 'guard') mark($('.row[data-group=pose]'), 'guard'); }, 400);

// ---- loop
let frozen = false, last = 0, first = true;
function tick(t) {
  const dt = Math.min(0.05, Math.max(0.0001, t - last)); last = t;
  U.uTime.value = t;
  motion.update(t);
  if (tween) {
    tween.t = Math.min(1, tween.t + dt / 1.4);
    const e = tween.t * tween.t * (3 - 2 * tween.t);
    camera.position.lerpVectors(tween.from, tween.to, e);
    if (tween.t >= 1) tween = null;
  }
  controls.update();
  sky.update(res);
  post.render(scene, camera, t, dt);
  if (first) { first = false; performance.mark('e-frame1'); }
}
const t0 = performance.now();
(function frame() {
  if (!frozen) tick((performance.now() - t0) / 1000);
  requestAnimationFrame(frame);
})();
requestAnimationFrame(() => requestAnimationFrame(() => $('#loading').classList.add('done')));
addEventListener('keydown', (e) => { if (e.key === 'f' || e.key === 'F') document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); });

// deterministic stepping for screenshots: __seek(seconds, {pose, view, grade, wind})
window.__seek = (T, o = {}) => {
  frozen = true;
  if (o.view) { camera.position.copy(VIEWS[o.view]); tween = null; controls.update(); }
  if (o.grade) post.setGrade(o.grade);
  if (o.wind !== undefined) motion.windTarget = o.wind;
  if (o.pose) motion.setPose(o.pose);
  const s0 = last; // T = seconds to simulate from now
  for (let s = s0 + 1 / 60; s <= s0 + T; s += 1 / 60) tick(s);
};
window.__ready = true;
