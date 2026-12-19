// Perspective camera with a cinematic default framing and an eased reset.
import * as THREE from 'three';

export const HOME = {
  position: new THREE.Vector3(-1.75, 1.2, 4.0), // three-quarter front, a touch below the kasa
  target: new THREE.Vector3(0, 0.92, 0),
};

export function createCamera() {
  const camera = new THREE.PerspectiveCamera(32, window.innerWidth / window.innerHeight, 0.05, 80);
  camera.position.copy(HOME.position);
  camera.lookAt(HOME.target);
  return camera;
}

/** Ease camera + orbit target back to the home framing. Returns an update(dt) that reports when done. */
export function flyHome(camera, controls, duration = 1.4) {
  const p0 = camera.position.clone(), t0 = controls.target.clone();
  // travel around the orbit, not through the figure
  const s0 = new THREE.Spherical().setFromVector3(p0.clone().sub(t0));
  const s1 = new THREE.Spherical().setFromVector3(HOME.position.clone().sub(HOME.target));
  let dTheta = s1.theta - s0.theta;
  dTheta = Math.atan2(Math.sin(dTheta), Math.cos(dTheta));
  let k = 0;
  return (dt) => {
    k = Math.min(1, k + dt / duration);
    const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    const tgt = t0.clone().lerp(HOME.target, e);
    const s = new THREE.Spherical(
      THREE.MathUtils.lerp(s0.radius, s1.radius, e),
      THREE.MathUtils.lerp(s0.phi, s1.phi, e),
      s0.theta + dTheta * e
    );
    camera.position.copy(tgt).add(new THREE.Vector3().setFromSpherical(s));
    controls.target.copy(tgt);
    camera.lookAt(tgt);
    return k >= 1;
  };
}
