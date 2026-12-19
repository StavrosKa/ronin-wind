// Orbit: full 360° around the figure, damped, zoom limits, vertical movement (orbit up/down plus
// a clamped vertical pan on right-drag / two-finger drag).
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

export function createControls(camera, dom) {
  const c = new OrbitControls(camera, dom);
  c.enableDamping = true;
  c.dampingFactor = 0.07;
  c.rotateSpeed = 0.7;
  c.zoomSpeed = 0.8;
  c.minDistance = 1.3;
  c.maxDistance = 9;
  c.minPolarAngle = 0.2;
  c.maxPolarAngle = 1.66; // a little below the horizon, never under the ground
  c.screenSpacePanning = true;
  c.panSpeed = 0.6;
  c.keyPanSpeed = 0;
  c.target.set(0, 0.92, 0);
  // pan only vertically, within the figure's height
  c.addEventListener('change', () => {
    const t = c.target;
    const dx = t.x, dz = t.z;
    if (dx !== 0 || dz !== 0) {
      camera.position.x -= dx; camera.position.z -= dz;
      t.x = 0; t.z = 0;
    }
    const y = THREE.MathUtils.clamp(t.y, 0.25, 1.75);
    camera.position.y += y - t.y;
    t.y = y;
    if (camera.position.y < 0.08) camera.position.y = 0.08;
  });
  return c;
}
