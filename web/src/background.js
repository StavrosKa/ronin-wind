import * as THREE from 'three';
import { HEX, glsl, NOISE } from './palette.js';

// Painted backdrop on a plane glued to the camera: sky bands, rust sun, teal hills, ink gusts.
// The 3D ground plane covers everything below the horizon. uAz slides the painting a little
// as the viewer orbits, so it feels like a distant canvas rather than a flat sticker.
const frag = /* glsl */ `
precision highp float;
varying vec2 vUv;
uniform float uTime; uniform float uAz;
${NOISE}
const vec3 PAPER = ${glsl(HEX.paper)}, CREAM = ${glsl(HEX.cream)}, INK = ${glsl(HEX.ink)};
const vec3 RUST = ${glsl(HEX.rust)}, MUSTARD = ${glsl(HEX.mustard)}, TEAL = ${glsl(HEX.teal)};
float edge(float d, vec2 p, float amp){ return d + (fbm(p) - .5) * amp; }

void main(){
  vec2 uv = vUv; uv.x += uAz * .12;
  vec2 p = vec2(uv.x * 16.0, uv.y * 9.0);
  float t = uTime;

  float s1 = .84 + .008*sin(t*.30), s2 = .70 + .008*sin(t*.23+1.), s3 = .56 + .008*sin(t*.27+2.), s4 = .42 + .006*sin(t*.2);
  vec3 col = MUSTARD;
  float y = edge(uv.y, p*vec2(.7, 2.2) + 3., .03);
  if (y < s1) col = CREAM;
  if (y < s2) col = MUSTARD;
  if (y < s3) col = CREAM;
  if (y < s4) col = MUSTARD;

  vec2 sc = vec2(.30, .60);
  float sd = length((uv - sc) * vec2(16., 9.)) - (1.9 + .04*sin(t*1.5));
  sd = edge(sd, p*1.6, .08);
  float stripe = step(.5, fract((uv.y - sc.y) * 22.0)) * step(uv.y, sc.y - .02) * smoothstep(0., .1, sc.y - uv.y);
  if (sd < 0. && stripe < .5) col = RUST;

  float x = uv.x;
  float hill = .43 + .2 * smoothstep(1.0, .1, x) * (.6 + .4*sin(x*9. + 1.)) + .04*sin(x*5.+.5);
  if (edge(uv.y - hill, p*1.3 + 8., .05) < 0.) col = TEAL;
  float hill2 = .43 + .08 + .05*sin(x*7.+2.);
  if (edge(uv.y - hill2, p*1.6 + 20., .04) < 0. && x > .55) col = TEAL;

  float streak = fbm(vec2(p.x * .9 + t*.02, p.y * 14.));
  col *= 1.0 - .045 * smoothstep(.55, .75, streak);

  // ink gusts travelling with the wind (left to right)
  for (int k = 0; k < 6; k++){
    float fk = float(k);
    float by = .45 + fk * .09;
    float cy = by + .022 * sin(uv.x * 5.0 + fk * 1.7 - t * .4);
    float dash = fract((uv.x * 16.0 - t * (2.4 + .3*fk) + fk * 2.7) / 7.0);
    float len = smoothstep(0., .08, dash) * smoothstep(.34, .26, dash);
    float w = .0032 * len;
    float line = smoothstep(w, w * .4, abs(uv.y - cy) + (vnoise(p * 9. + fk) - .5) * .0016);
    col = mix(col, INK, line * .9 * step(.03, len));
  }
  gl_FragColor = vec4(col, 1.0);
}
`;

export function makeBackground(camera) {
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uAz: { value: 0 } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: frag, depthWrite: false, depthTest: false,
  });
  const dist = 60;
  const h = 2 * dist * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(h * camera.aspect * 1.3, h * 1.3), mat);
  mesh.position.z = -dist;
  mesh.renderOrder = -10;
  mesh.frustumCulled = false;
  camera.add(mesh);
  return { mesh, update: (t, az) => { mat.uniforms.uTime.value = t; mat.uniforms.uAz.value = az; } };
}

// 3D painted ground: paper plane to the horizon, hand-inked rings, plus swaying grass blades.
export function makeGround() {
  const g = new THREE.Group();
  const gm = new THREE.ShaderMaterial({
    vertexShader: 'varying vec3 vW; void main(){ vW = (modelMatrix*vec4(position,1.)).xyz; gl_Position = projectionMatrix*viewMatrix*vec4(vW,1.); }',
    fragmentShader: /* glsl */ `varying vec3 vW; ${NOISE}
      void main(){
        vec3 col = ${glsl(HEX.paper)};
        float st = fbm(vec2(vW.x * 1.2, vW.z * 9.));
        col = mix(col, ${glsl(HEX.mustard)}, smoothstep(.62, .68, st) * .55);   // dry-brush streaks of the ground
        float r = length(vW.xz);
        float ring = smoothstep(.02, .0, abs(r - 2.3 - .05*fbm(vW.xz*4.)));    // inked circle round the figure
        col = mix(col, ${glsl(HEX.ink)}, ring);
        gl_FragColor = vec4(col, 1.);
      }`,
  });
  const plane = new THREE.Mesh(new THREE.CircleGeometry(80, 48).rotateX(-Math.PI / 2), gm);
  plane.position.y = -0.002;
  g.add(plane);

  // grass: instanced tapered blades, bend with the wind in the vertex shader
  const blade = new THREE.BufferGeometry();
  blade.setAttribute('position', new THREE.Float32BufferAttribute([-0.012, 0, 0, 0.012, 0, 0, 0, 0.2, 0], 3));
  const N = 420;
  const off = new Float32Array(N * 4);
  for (let i = 0; i < N; i++) {
    const a = Math.random() * Math.PI * 2, r = 2.5 + Math.random() * 7;
    off.set([Math.cos(a) * r, Math.sin(a) * r, Math.random() * 6.28, 0.6 + Math.random() * 1.1], i * 4);
  }
  const ig = new THREE.InstancedBufferGeometry();
  ig.index = null;
  ig.setAttribute('position', blade.attributes.position);
  ig.setAttribute('aOff', new THREE.InstancedBufferAttribute(off, 4));
  ig.instanceCount = N;
  const grassMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, uniforms: { uTime: { value: 0 } },
    vertexShader: /* glsl */ `attribute vec4 aOff; uniform float uTime; varying float vH;
      void main(){
        vec3 p = position * aOff.w; vH = position.y / .2;
        float sway = sin(uTime * 1.6 + aOff.z + aOff.x * .5) * .08 + .22;   // leaning downwind (+X)
        p.x += sway * vH * vH * aOff.w;
        p += vec3(aOff.x, 0., aOff.y);
        gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.);
      }`,
    fragmentShader: `varying float vH; void main(){ gl_FragColor = vec4(mix(${glsl(HEX.ink)}, ${glsl(HEX.teal)}, step(.55, vH)), 1.); }`,
  });
  const grass = new THREE.Mesh(ig, grassMat);
  grass.frustumCulled = false;
  g.add(grass);
  return { group: g, update: (t) => { grassMat.uniforms.uTime.value = t; } };
}

// Drifting petals, rhythmic sine flutter, riding the wind to +X.
export function makePetals(count = 40) {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0.07); shape.quadraticCurveTo(0.045, 0, 0, -0.07); shape.quadraticCurveTo(-0.045, 0, 0, 0.07);
  const geo = new THREE.ShapeGeometry(shape);
  const colors = [HEX.rust, HEX.teal, HEX.cream, HEX.rust];
  const mesh = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false }), count);
  const seed = Array.from({ length: count }, (_, i) => ({
    x: (i * 0.618034 % 1) * 12, y: 0.3 + ((i * 0.754878) % 1) * 3.0, z: -3 + ((i * 0.569840) % 1) * 5,
    sp: 0.5 + ((i * 0.5698403) % 1) * 0.5, ph: i * 1.3, sc: 0.8 + ((i * 0.3247) % 1) * 0.9,
  }));
  seed.forEach((s, i) => mesh.setColorAt(i, new THREE.Color(colors[i % 4])));
  const m = new THREE.Object3D();
  return {
    mesh,
    update(t) {
      seed.forEach((s, i) => {
        m.position.set(-6 + ((s.x + t * s.sp) % 12), s.y + 0.2 * Math.sin(t * 1.1 + s.ph), s.z + 0.3 * Math.sin(t * .7 + s.ph));
        m.rotation.set(t * 1.2 + s.ph, t * 0.9 * s.sp, t * 1.4 * s.sp + s.ph);
        m.scale.setScalar(s.sc);
        m.updateMatrix();
        mesh.setMatrixAt(i, m.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
    },
  };
}

