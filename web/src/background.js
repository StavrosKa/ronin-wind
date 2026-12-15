import * as THREE from 'three';
import { HEX, glsl, NOISE } from './palette.js';

// Full-frame painted backdrop: sky bands, rust sun, teal hills, paper ground, ink gusts.
// uv.y = 0.159 is the ground line (feet of the figure), matching the camera in main.js.
const frag = /* glsl */ `
precision highp float;
varying vec2 vUv;
uniform float uTime;
${NOISE}
const vec3 PAPER = ${glsl(HEX.paper)}, CREAM = ${glsl(HEX.cream)}, INK = ${glsl(HEX.ink)};
const vec3 RUST = ${glsl(HEX.rust)}, MUSTARD = ${glsl(HEX.mustard)}, TEAL = ${glsl(HEX.teal)};
const float GROUND = 0.159;

// painterly edge: threshold wobbles with noise so shapes feel brushed, not vector
float edge(float d, vec2 p, float amp){ return d + (fbm(p) - .5) * amp; }

void main(){
  vec2 uv = vUv;
  vec2 p = vec2(uv.x * 16.0, uv.y * 9.0);
  float t = uTime;

  // sky bands, slowly shifting up and down
  float s1 = .80 + .008*sin(t*.30), s2 = .66 + .008*sin(t*.23+1.), s3 = .52 + .008*sin(t*.27+2.);
  vec3 col = MUSTARD;
  float y = edge(uv.y, p*vec2(.7, 2.2) + 3., .03);
  if (y < s1) col = CREAM;
  if (y < s2) col = MUSTARD;
  if (y < s3) col = CREAM;

  // sun: rust disc with retro cut stripes, gentle pulse
  vec2 sc = vec2(.27, .56);
  float sd = length((uv - sc) * vec2(16., 9.)) - (1.95 + .04*sin(t*1.5));
  sd = edge(sd, p*1.6, .08);
  float stripe = step(.5, fract((uv.y - sc.y) * 22.0)) * step(uv.y, sc.y - .02) * smoothstep(0., .1, sc.y - uv.y);
  if (sd < 0. && stripe < .5) col = RUST;

  // teal hills: tall on the left, dropping away behind the figure
  float x = uv.x;
  float hill = GROUND + .02 + .20 * smoothstep(.75, .15, x) * (.65 + .35*sin(x*9. + 1.)) + .05*sin(x*5.+.5);
  float hy = edge(uv.y - hill, p*1.3 + 8., .05);
  if (hy < 0.) col = TEAL;
  float hill2 = GROUND + .03 + .09*sin(x*7.+2.)*smoothstep(1., .4, x) * .5 + .06;
  if (edge(uv.y - hill2, p*1.6 + 20., .04) < 0. && x > .62) col = TEAL;

  // paper ground with an inked horizon
  float gy = edge(uv.y - GROUND, p*vec2(1.2, 4.) + 40., .01);
  if (gy < 0.) col = PAPER;
  col = mix(col, INK, smoothstep(.0045, .0015, abs(gy)));

  // dry-brush streaks across every fill (kept subtle so colours stay full strength)
  float streak = fbm(vec2(p.x * .9 + t*.02, p.y * 14.));
  col *= 1.0 - .045 * smoothstep(.55, .75, streak);

  // ink wind gusts: dashes travelling right to left
  for (int k = 0; k < 6; k++){
    float fk = float(k);
    float by = .34 + fk * .105;
    float cy = by + .022 * sin(uv.x * 5.0 + fk * 1.7 + t * .4);
    float dash = fract((uv.x * 16.0 + t * (2.4 + .3*fk) + fk * 2.7) / 7.0);
    float len = smoothstep(0., .08, dash) * smoothstep(.34, .26, dash);  // pointed ends
    float w = .0032 * len;
    float line = smoothstep(w, w * .4, abs(uv.y - cy) + (vnoise(p * 9. + fk) - .5) * .0016);
    col = mix(col, INK, line * .9 * step(.03, len));
  }

  gl_FragColor = vec4(col, 1.0);
}
`;

export function makeBackground() {
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: frag,
    depthWrite: false,
  });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(6 * 1.1, 3.375 * 1.1), mat);
  mesh.position.set(-0.75, 1.15, -3);
  mesh.renderOrder = -10;
  return { mesh, update: (t) => { mat.uniforms.uTime.value = t; } };
}

// Drifting petals: small pointed leaves riding the wind, rhythmic sine flutter.
export function makePetals(count = 34) {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0.05); shape.quadraticCurveTo(0.035, 0, 0, -0.05); shape.quadraticCurveTo(-0.035, 0, 0, 0.05);
  const geo = new THREE.ShapeGeometry(shape);
  const colors = [HEX.rust, HEX.teal, HEX.cream, HEX.rust];
  const mesh = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false }), count);
  const seed = Array.from({ length: count }, (_, i) => ({
    x: (i * 0.6180339 % 1) * 8, y: 0.25 + ((i * 0.7548776) % 1) * 2.6,
    sp: 0.55 + ((i * 0.5698403) % 1) * 0.5, ph: i * 1.3, sc: 0.8 + ((i * 0.3247) % 1) * 0.9,
  }));
  seed.forEach((s, i) => mesh.setColorAt(i, new THREE.Color(colors[i % 4])));
  const m = new THREE.Object3D();
  mesh.renderOrder = 5;
  return {
    mesh,
    update(t) {
      seed.forEach((s, i) => {
        const x = 3.6 - ((s.x + t * s.sp) % 8.4);
        const y = s.y + 0.18 * Math.sin(t * 1.1 + s.ph) - 0.03 * (x + 3);
        m.position.set(x, y, 1.5);
        m.rotation.set(0, 0, t * 1.4 * s.sp + s.ph);
        m.scale.setScalar(s.sc);
        m.updateMatrix();
        mesh.setMatrixAt(i, m.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
    },
  };
}

