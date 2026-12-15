import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { makeBackground, makePetals } from './background.js';
import { setupMotion } from './motion.js';
import { paintFigure, setLineResolution } from './paint.js';

const stage = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.toneMapping = THREE.AgXToneMapping; // applies to stock materials; painted shaders output the exact palette
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
stage.appendChild(renderer.domElement);

// Same framing as the Blender test camera: ortho, 6 units wide, 16:9.
const W = 6, H = W * 9 / 16;
const camera = new THREE.OrthographicCamera(-W / 2, W / 2, H / 2, -H / 2, 0.1, 50);
const CAM = new THREE.Vector3(-0.75, 1.15, 8);
camera.position.copy(CAM);

const scene = new THREE.Scene();
const bg = makeBackground();
const petals = makePetals();
scene.add(bg.mesh, petals.mesh);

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
  bg.update(t);
  motion(t);
  petals.update(t);
  // barely-there camera drift; no parallax layers
  camera.position.set(CAM.x + 0.025 * Math.sin(t * 0.21), CAM.y + 0.018 * Math.sin(t * 0.17 + 1), CAM.z);
  renderer.render(scene, camera);
}
const t0 = performance.now();
function frame() {
  if (!frozen) tick((performance.now() - t0) / 1000);
  requestAnimationFrame(frame);
}
frame();
// deterministic stepping for screenshots: window.__seek(seconds)
window.__seek = (T) => { frozen = true; for (let s = 0; s <= T; s += 1 / 60) tick(s); };
window.__ready = true;

