// Final pass: the scene (rendered with alpha) is laid onto procedural paper with ink stains,
// a dry-brush ensō, ink bleeding at the silhouette, paper grain and a faint vignette.
import * as THREE from 'three';
import { NOISE_GLSL } from './ink-shader.js';

export function createEffects(renderer) {
  const size = renderer.getDrawingBufferSize(new THREE.Vector2());
  const rt = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: 4 });

  const mat = new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: {
      tScene: { value: rt.texture },
      uRes: { value: size.clone() },
      uTime: { value: 0 },
      uPaper: { value: new THREE.Color(0xeee9de) },
      uInk: { value: new THREE.Color(0x111113) },
      uGrain: { value: 1.0 },
      uEnso: { value: 1.0 },
    },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: /* glsl */ `
      varying vec2 vUv;
      uniform sampler2D tScene; uniform vec2 uRes; uniform float uTime;
      uniform vec3 uPaper; uniform vec3 uInk; uniform float uGrain; uniform float uEnso;
      ${NOISE_GLSL}
      float alphaAt(vec2 uv) { return texture2D(tScene, uv).a; }
      void main() {
        vec2 uv = vUv;
        float aspect = uRes.x / uRes.y;
        vec2 p = (uv - 0.5) * vec2(aspect, 1.0);

        // ---- paper: fibres, cloudy formation, a few old ink stains
        float fib = inkFbm(vec3(uv.x * uRes.x * 0.012, uv.y * uRes.y * 0.05, 1.0));
        float cloud = inkFbm(vec3(p * 2.2, 3.0));
        vec3 paper = uPaper * (0.94 + 0.05 * cloud + 0.035 * (fib - 0.5));
        float stain = smoothstep(0.62, 0.78, inkFbm(vec3(p * 1.4 + 9.0, 5.0)));
        paper = mix(paper, uInk, stain * 0.07);
        float spot = smoothstep(0.83, 0.9, inkFbm(vec3(p * 5.0 + 3.0, 8.0)));
        paper = mix(paper, uInk, spot * 0.10);

        // ---- ensō: one dry-brush circle behind the figure, open at the lower left
        vec2 q = p - vec2(0.14, 0.06);
        float ang = atan(q.y, q.x);
        float along = fract((ang + 2.4) / 6.2831853);           // 0 at the start of the stroke
        float R = 0.33 + 0.012 * sin(ang * 3.0 + 1.0);
        float width = mix(0.045, 0.006, pow(along, 1.6)) * smoothstep(0.0, 0.03, along) * (1.0 - smoothstep(0.86, 0.93, along));
        float d = abs(length(q) - R);
        float bristle = inkFbm(vec3(along * 40.0, (length(q) - R) / max(width, 1e-3) * 2.0, 2.0));
        float dry = smoothstep(0.25 + along * 0.45, 0.7 + along * 0.2, bristle);
        float enso = smoothstep(width, width * 0.6, d) * dry * uEnso;
        paper = mix(paper, uInk, enso * 0.34);
        // a low horizontal wash anchoring the ground
        float wash = smoothstep(0.32, 0.0, abs(uv.y - 0.16 + 0.03 * inkFbm(vec3(uv.x * 4.0, 0.0, 6.0)))) * 0.08;
        paper = mix(paper, uInk, wash * (0.6 + 0.4 * inkFbm(vec3(uv * 14.0, 7.0))));

        // ---- scene over paper (scene target holds premultiplied linear colour)
        vec4 s = texture2D(tScene, uv);
        vec3 sc = s.a > 0.0 ? pow(s.rgb / max(s.a, 1e-4), vec3(1.0 / 2.2)) : vec3(0.0);
        // ink bleeds a little into the paper around the figure
        vec2 px = 1.0 / uRes;
        float halo = 0.0;
        for (int k = 0; k < 8; k++) {
          float a = float(k) * 0.785398;
          halo += alphaAt(uv + vec2(cos(a), sin(a)) * px * 3.5);
        }
        halo = max(halo / 8.0 - s.a, 0.0);
        float bleedN = inkFbm(vec3(uv * uRes * 0.03, 9.0));
        vec3 col = mix(paper, uInk, halo * 0.45 * bleedN);
        // shadows (dark, partly transparent) take the paper's tooth
        float a = s.a;
        if (a < 0.995) a *= 0.75 + 0.5 * fib;
        col = mix(col, sc, clamp(a, 0.0, 1.0));

        // ---- grain + vignette
        float grain = inkHash(vec3(gl_FragCoord.xy, floor(uTime * 12.0))) - 0.5;
        col += grain * 0.035 * uGrain;
        col *= 0.92 + 0.08 * (0.6 + 0.4 * fib);
        float vig = smoothstep(1.05, 0.35, length(p * vec2(0.9, 1.1)));
        col = mix(col * 0.82, col, vig);
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat);
  const postScene = new THREE.Scene();
  postScene.add(quad);
  const postCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

  return {
    uniforms: mat.uniforms,
    setSize(w, h) {
      rt.setSize(w, h);
      mat.uniforms.uRes.value.set(w, h);
    },
    render(scene, camera, t) {
      mat.uniforms.uTime.value = t;
      renderer.setRenderTarget(rt);
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      renderer.render(postScene, postCam);
    },
  };
}
