// Renderer, lights, ground shadow, ink pool and drifting mist.
import * as THREE from 'three';
import { NOISE_GLSL } from './ink-shader.js';

const PAPER = new THREE.Color(0xeee9de);

export function createScene(container) {
  const renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.setClearColor(0x000000, 0);
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(PAPER.clone().convertSRGBToLinear(), 9, 26);

  // dramatic key from high front-left, soft fill, cool rim from behind
  const key = new THREE.DirectionalLight(0xffffff, 3.4);
  key.position.set(-2.6, 5.2, 3.2);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  const sc = key.shadow.camera;
  sc.left = -1.4; sc.right = 1.4; sc.top = 2.2; sc.bottom = -1.0; sc.near = 1; sc.far = 12;
  key.shadow.bias = -0.0005;
  key.shadow.normalBias = 0.025;
  key.target.position.set(0, 0.9, 0);
  scene.add(key, key.target);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x303030, 0.55));
  const rim = new THREE.DirectionalLight(0xffffff, 1.5);
  rim.position.set(2.4, 2.6, -4.0);
  scene.add(rim);

  // ground: shadow only (the paper is the ground)
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({ opacity: 0.62, color: 0x0b0b0c }));
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);

  // ink pool under the feet: a soft, ragged wash
  const pool = new THREE.Mesh(
    new THREE.PlaneGeometry(3.6, 3.6),
    new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { uInk: { value: new THREE.Color(0x141416).convertSRGBToLinear() } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: `varying vec2 vUv; uniform vec3 uInk; ${NOISE_GLSL}
        void main(){
          vec2 p = (vUv - 0.5) * 2.0;
          float r = length(p * vec2(1.0, 1.25));
          float n = inkFbm(vec3(p * 3.0, 1.7));
          float edge = 0.55 + 0.35 * n;
          float a = smoothstep(edge, edge - 0.35, r) * (0.22 + 0.25 * inkFbm(vec3(p * 9.0, 4.0)));
          a += smoothstep(edge + 0.03, edge, r) * smoothstep(edge - 0.06, edge, r) * 0.12; // tide line of a drying wash
          gl_FragColor = vec4(uInk * a, a);
        }`,
      premultipliedAlpha: true,
    })
  );
  pool.rotation.x = -Math.PI / 2;
  pool.position.y = 0.002;
  pool.renderOrder = -1;
  scene.add(pool);

  const mist = makeMist(scene);
  return { renderer, scene, key, rim, ground, mist };
}

function mistTexture() {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 128;
  const g = c.getContext('2d');
  for (let i = 0; i < 60; i++) {
    const x = 70 + Math.random() * 116, y = 56 + Math.random() * 16, r = 16 + Math.random() * 34;
    const grad = g.createRadialGradient(x, y, 0, x, y, r);
    grad.addColorStop(0, 'rgba(255,255,255,0.10)');
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = grad;
    g.fillRect(0, 0, 256, 128);
  }
  // feather to nothing at the sprite's border
  g.globalCompositeOperation = 'destination-in';
  const mask = g.createRadialGradient(128, 64, 10, 128, 64, 64);
  mask.addColorStop(0, 'rgba(0,0,0,1)');
  mask.addColorStop(1, 'rgba(0,0,0,0)');
  g.setTransform(2, 0, 0, 1, -128, 0);
  g.fillStyle = mask;
  g.fillRect(0, 0, 256, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function makeMist(scene) {
  const tex = mistTexture();
  const sprites = [];
  for (let i = 0; i < 14; i++) {
    const m = new THREE.SpriteMaterial({ map: tex, color: 0xf4f1ea, transparent: true, opacity: 0.32, depthWrite: false, fog: false });
    const s = new THREE.Sprite(m);
    const a = (i / 14) * Math.PI * 2 + Math.random() * 0.4;
    const r = 2.6 + Math.random() * 4.0; // keep the drifting banks off the figure
    s.position.set(Math.cos(a) * r, 0.04 + Math.random() * 0.22, Math.sin(a) * r);
    s.scale.set(3.5 + Math.random() * 3, 1.2 + Math.random() * 0.6, 1);
    s.userData = { a, r, speed: 0.015 + Math.random() * 0.02, y: s.position.y };
    scene.add(s);
    sprites.push(s);
  }
  return {
    sprites,
    update(t, camera) {
      const camD = Math.hypot(camera.position.x, camera.position.z);
      for (const s of sprites) {
        const u = s.userData;
        const a = u.a + t * u.speed;
        s.position.set(Math.cos(a) * u.r, u.y + Math.sin(t * 0.2 + u.a) * 0.05, Math.sin(a) * u.r);
        // banks between the camera and the figure would veil him: only keep the ones beside/behind
        const d = Math.hypot(s.position.x - camera.position.x, s.position.z - camera.position.z);
        s.material.opacity = 0.32 * THREE.MathUtils.smoothstep(d, camD * 0.85, camD * 1.15);
      }
    },
  };
}
