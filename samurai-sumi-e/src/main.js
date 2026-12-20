import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { createScene } from './scene.js';
import { createCamera, flyHome } from './camera.js';
import { createControls } from './controls.js';
import { createAnimation, CLIPS } from './animation.js';
import { applyInk, inkUniforms } from './ink-shader.js';
import { createEffects } from './effects.js';
import { createGarmentHover } from './garments.js';

const stage = document.getElementById('stage');
const { renderer, scene, mist } = createScene(stage);
const camera = createCamera();
const controls = createControls(camera, renderer.domElement);
const effects = createEffects(renderer);
const garments = createGarmentHover(renderer, camera, document.getElementById('garment'));
inkUniforms.uPx.value = renderer.getPixelRatio();

function resize() {
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  // portrait screens: widen the vertical fov so the figure keeps the width it has at 4:3
  const a = Math.min(1, camera.aspect / 0.75);
  camera.fov = Math.min(64, THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(16)) / a)));
  camera.updateProjectionMatrix();
  const s = renderer.getDrawingBufferSize(new THREE.Vector2());
  effects.setSize(s.x, s.y);
}
window.addEventListener('resize', resize);
resize();

// ---------------------------------------------------------------- UI
const ui = {
  veil: document.getElementById('veil'),
  progress: document.getElementById('progress'),
  clips: document.getElementById('clips'),
  info: document.getElementById('info'),
};
let anim = null;
for (const [i, c] of CLIPS.entries()) {
  const b = document.createElement('button');
  b.textContent = c.label;
  b.dataset.clip = c.name;
  b.title = `${c.label} (${i + 1})`;
  b.addEventListener('click', () => setClip(c.name));
  ui.clips.appendChild(b);
}
function setClip(name) {
  if (!anim) return;
  anim.play(name);
  for (const b of ui.clips.children) b.setAttribute('aria-pressed', String(b.dataset.clip === name));
}
let homing = null;
const resetView = () => { homing = flyHome(camera, controls); };
const fullscreen = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {});
const toggleInfo = (force) => {
  const open = typeof force === 'boolean' ? force : ui.info.hidden;
  ui.info.hidden = !open;
  document.getElementById('btn-info').setAttribute('aria-expanded', String(open));
};
document.getElementById('btn-reset').addEventListener('click', resetView);
document.getElementById('btn-full').addEventListener('click', fullscreen);
document.getElementById('btn-info').addEventListener('click', () => toggleInfo());
document.getElementById('info-close').addEventListener('click', () => toggleInfo(false));
document.addEventListener('fullscreenchange', () => document.body.classList.toggle('is-full', !!document.fullscreenElement));
window.addEventListener('keydown', (e) => {
  if (e.target.closest && e.target.closest('input, textarea')) return;
  const n = Number(e.key);
  if (n >= 1 && n <= CLIPS.length) setClip(CLIPS[n - 1].name);
  else if (e.key === 'r' || e.key === 'R') resetView();
  else if (e.key === 'f' || e.key === 'F') fullscreen();
  else if (e.key === 'i' || e.key === 'I') toggleInfo();
  else if (e.key === 'Escape') toggleInfo(false);
});
controls.addEventListener('start', () => { homing = null; });

// ---------------------------------------------------------------- model
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
loader.load(
  import.meta.env.BASE_URL + 'models/samurai.glb',
  (gltf) => {
    const root = gltf.scene;
    applyInk(root);
    scene.add(root);
    anim = createAnimation(root, gltf.animations);
    garments.setTargets(root);
    setClip('Idle');
    // reveal once the first ink frame is on screen
    requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('ready')));
    window.__ronin = { scene, camera, controls, anim, root, setClip, renderer, clips: gltf.animations.map((a) => [a.name, +a.duration.toFixed(2)]) };
  },
  (e) => { if (e.total) ui.progress.textContent = `${Math.round((e.loaded / e.total) * 100)}%`; },
  (err) => {
    console.error(err);
    ui.progress.textContent = 'The ink would not take. Reload to try again.';
  }
);

// ---------------------------------------------------------------- loop
const timer = new THREE.Timer();
timer.connect(document);
let frozen = false;
function frame() {
  timer.update();
  const dt = Math.min(timer.getDelta(), 1 / 20);
  const t = timer.getElapsed();
  if (!frozen) {
    anim?.update(dt);
    inkUniforms.uTime.value = t;
    mist.update(t, camera);
  }
  if (homing && homing(dt)) homing = null;
  controls.update();
  garments.update(performance.now());
  effects.render(scene, camera, t);
}
renderer.setAnimationLoop(frame);

// test hook: step the clip deterministically (?debug)
if (new URLSearchParams(location.search).has('debug')) {
  window.__seek = (clip, seconds, view) => {
    frozen = true;
    setClip(clip);
    const a = anim.actions[clip];
    anim.mixer.stopAllAction();
    a.reset().play();
    anim.mixer.setTime(seconds);
    if (view) {
      camera.position.set(...view.position);
      controls.target.set(...(view.target || [0, 0.92, 0]));
      camera.lookAt(controls.target);
    }
    controls.update();
    mist.update(seconds, camera);
    effects.render(scene, camera, seconds);
    return renderer.domElement.toDataURL('image/png').length;
  };
}
