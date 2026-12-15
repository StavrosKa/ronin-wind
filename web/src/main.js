import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { makeBackground, makeGround, makePetals } from './background.js';
import { setupMotion } from './motion.js';
import { paintFigure, setLineResolution } from './paint.js';

const stage = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.toneMapping = THREE.AgXToneMapping; // painted shaders bypass it so the palette stays exact
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
stage.appendChild(renderer.domElement);

const camera = new THREE.PerspectiveCamera(32, 16 / 9, 0.1, 200);
camera.position.set(1.7, 1.0, 4.1);
const scene = new THREE.Scene();
scene.add(camera);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0.2, 1.08, 0);
controls.enableDamping = true;
controls.enablePan = false;
controls.minDistance = 2.5;
controls.maxDistance = 9;
controls.minPolarAngle = 1.15;
controls.maxPolarAngle = 1.72;
controls.minAzimuthAngle = -1.25;
controls.maxAzimuthAngle = 1.25;
controls.update();

const bg = makeBackground(camera);
const ground = makeGround();
const petals = makePetals();
scene.add(ground.group, petals.mesh);

const gltf = await new GLTFLoader().loadAsync('/models/ronin.glb');
const ronin = gltf.scene;
scene.add(ronin);
paintFigure(ronin);
const motion = setupMotion(ronin, scene);

function resize() {
  const { clientWidth: w, clientHeight: h } = stage;
  renderer.setSize(w, h, false);
  const dpr = renderer.getPixelRatio();
  setLineResolution(w * dpr, h * dpr);
}
resize();
new ResizeObserver(resize).observe(stage);

let frozen = false;
function tick(t) {
  motion(t);
  bg.update(t, controls.getAzimuthalAngle());
  ground.update(t);
  petals.update(t);
  controls.update();
  renderer.render(scene, camera);
}
const t0 = performance.now();
function frame() {
  if (!frozen) tick((performance.now() - t0) / 1000);
  requestAnimationFrame(frame);
}
frame();
// deterministic stepping for screenshots: __seek(seconds, azimuthRad?, polarRad?)
window.__seek = (T, az, polar) => {
  frozen = true;
  for (let s = 0; s <= T; s += 1 / 60) tick(s);
  if (az !== undefined) {
    const r = camera.position.distanceTo(controls.target);
    const pol = polar ?? Math.PI / 2 - 0.05;
    camera.position.set(controls.target.x + r * Math.sin(pol) * Math.sin(az), controls.target.y + r * Math.cos(pol), controls.target.z + r * Math.sin(pol) * Math.cos(az));
    controls.update();
    tick(T);
  }
};
window.__ready = true;



