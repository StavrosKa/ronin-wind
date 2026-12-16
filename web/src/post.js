import * as THREE from 'three';

// Painterly finish: Kuwahara daubs, filmic curve, tone ramp ("grade"), paper grain, vignette.
const RAMPS = {
  charcoal: [[.02, .02, .025], [.15, .155, .16], [.43, .44, .45], [.79, .8, .8], [.97, .97, .97]],
  sepia: [[.04, .03, .025], [.2, .15, .11], [.5, .4, .3], [.82, .72, .57], [.98, .93, .82]],
  dusk: [[.03, .05, .08], [.17, .2, .25], [.52, .45, .39], [.92, .62, .36], [1, .9, .68]],
  night: [[.01, .02, .03], [.05, .13, .15], [.22, .4, .42], [.58, .75, .72], [.9, .98, .95]],
};

const frag = /* glsl */ `
precision highp float;
uniform sampler2D tDiffuse; uniform vec2 uRes; uniform float uPaint, uTime, uGrain;
uniform vec3 uR[5];
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
float lum(vec3 c){ return dot(c, vec3(.2126, .7152, .0722)); }
vec3 tmap(vec3 x){ x *= .9; return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14), 0., 1.); }

vec3 kuwahara(vec2 uv, float s){
  vec2 px = s / uRes;
  vec3 best = texture2D(tDiffuse, uv).rgb; float bv = 1e9;
  for (int q = 0; q < 4; q++){
    vec2 sg = vec2(q == 0 || q == 2 ? -1. : 1., q < 2 ? -1. : 1.);
    vec3 sum = vec3(0.); float sq = 0., n = 0.;
    for (int i = 0; i <= 4; i++) for (int j = 0; j <= 4; j++){
      vec3 c = min(texture2D(tDiffuse, uv + sg * vec2(float(i), float(j)) * px).rgb, vec3(4.));
      sum += c; float l = lum(tmap(c)); sq += l * l; n += 1.;
    }
    vec3 m = sum / n; float lm = lum(tmap(m)); float v = sq / n - lm * lm;
    if (v < bv){ bv = v; best = m; }
  }
  return best;
}

void main(){
  vec2 uv = gl_FragCoord.xy / uRes;
  vec3 c0 = texture2D(tDiffuse, uv).rgb;
  vec3 c = uPaint > .01 ? mix(c0, kuwahara(uv, 1. + uPaint * .6), clamp(uPaint, 0., 1.)) : c0;
  vec3 t = tmap(c);
  float v = pow(lum(t), .4545);                       // perceptual luminance
  v = mix(v, v * v * (3. - 2. * v), .45);             // painterly contrast
  // paper / canvas grain and a few dry streaks
  float g = hash(floor(gl_FragCoord.xy / 1.6) + floor(uTime * 12.)) - .5;
  float paper = vn(gl_FragCoord.xy / 38.) * .035 + vn(gl_FragCoord.xy * vec2(.04, 1.) / 3.) * .02;
  v += g * .05 * uGrain + (paper - .027) * uGrain;
  vec2 d = uv - .5;
  v *= 1. - .55 * pow(length(d * vec2(1.1, 1.25)) * 1.3, 2.4);
  v = clamp(v, 0., 1.);
  float f = v * 4.; int i0 = int(min(floor(f), 3.));
  vec3 a = uR[0], b = uR[1];
  if (i0 == 1){ a = uR[1]; b = uR[2]; } else if (i0 == 2){ a = uR[2]; b = uR[3]; } else if (i0 == 3){ a = uR[3]; b = uR[4]; }
  gl_FragColor = vec4(mix(a, b, f - float(i0)), 1.);
}
`;

export function createPost(renderer) {
  const rt = new THREE.WebGLRenderTarget(16, 16, { type: THREE.HalfFloatType, samples: 4 });
  const mat = new THREE.ShaderMaterial({
    uniforms: {
      tDiffuse: { value: rt.texture }, uRes: { value: new THREE.Vector2(16, 16) }, uPaint: { value: 0.4 },
      uTime: { value: 0 }, uGrain: { value: 1 }, uR: { value: RAMPS.charcoal.map((c) => new THREE.Vector3(...c)) },
    },
    vertexShader: 'void main(){ gl_Position = vec4(position.xy, 0., 1.); }',
    fragmentShader: frag, depthTest: false, depthWrite: false,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat);
  quad.frustumCulled = false;
  const pscene = new THREE.Scene();
  pscene.add(quad);
  const pcam = new THREE.Camera();
  let from = null, to = null, k = 1;
  return {
    uniforms: mat.uniforms,
    resize(w, h) { rt.setSize(w, h); mat.uniforms.uRes.value.set(w, h); },
    setGrade(name) {
      from = mat.uniforms.uR.value.map((v) => v.clone());
      to = RAMPS[name].map((c) => new THREE.Vector3(...c));
      k = 0;
    },
    render(scene, camera, t, dt) {
      mat.uniforms.uTime.value = t;
      if (k < 1) {
        k = Math.min(1, k + dt * 1.6);
        const e = k * k * (3 - 2 * k);
        mat.uniforms.uR.value.forEach((v, i) => v.copy(from[i]).lerp(to[i], e));
      }
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      renderer.render(pscene, pcam);
    },
  };
}
