// Fixed palette. Custom shaders output these sRGB values untouched (no tone-map chunk),
// so what is painted is exactly the hex below.
export const HEX = {
  paper: 0xEFE3C8, cream: 0xF7F0DC, ink: 0x2B2118,
  rust: 0xB4532A, mustard: 0xD89B32, teal: 0x2F5D5A, night: 0x1C3634,
};
export const rgb = (h) => [(h >> 16 & 255) / 255, (h >> 8 & 255) / 255, (h & 255) / 255];
export const glsl = (h) => `vec3(${rgb(h).map((v) => v.toFixed(5)).join(',')})`;

// Shared GLSL: hash noise and fbm for the dry-brush look.
export const NOISE = /* glsl */ `
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y);
}
float fbm(vec2 p){ float a = .5, s = 0.; for(int i=0;i<4;i++){ s += a*vnoise(p); p *= 2.03; a *= .5; } return s; }
`;
