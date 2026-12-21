import * as THREE from 'three'
import type { CellDetail, FruitParams } from './types'

export interface MaterialSet {
  skin: THREE.MeshPhysicalMaterial
  seeds: THREE.MeshStandardMaterial
  flesh: THREE.MeshPhysicalMaterial
  core: THREE.MeshPhysicalMaterial
  cavity: THREE.MeshStandardMaterial
  fiber: THREE.MeshStandardMaterial
  fiberLines: THREE.LineBasicMaterial
  calyx: THREE.MeshPhysicalMaterial
  stem: THREE.MeshStandardMaterial
  cap: THREE.ShaderMaterial
  shadow: THREE.MeshBasicMaterial
  all: THREE.Material[]
}

const CELL_MODE: Record<CellDetail, number> = { off: 0, shader: 1, cut: 2, closeup: 3 }

const CAP_VERT = /* glsl */ `
varying vec2 vUv;
varying vec3 vPos;
void main() {
  vUv = uv;
  vPos = position;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`

const CAP_FRAG = /* glsl */ `
precision highp float;
varying vec2 vUv;
varying vec3 vPos;
uniform float uKind;
uniform float uRipeness;
uniform float uCore;
uniform float uCavity;
uniform float uRind;
uniform float uCell;
uniform float uCutRatio;
uniform float uSeedCount;
uniform float uSeedSize;
uniform float uTime;
uniform vec3 uLight;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
vec2 hash22(vec2 p) {
  float n = sin(dot(p, vec2(127.1, 311.7)));
  return fract(vec2(0.5 * n + 0.5, 0.5 * sin(dot(p, vec2(269.5, 183.3))) + 0.5));
}
float noise2(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  for (int i = 0; i < 4; i++) {
    v += a * noise2(p);
    p = p * 2.03 + vec2(13.7, 7.1);
    a *= 0.5;
  }
  return v;
}
// Voronoi: returns (F1, F2, cellId)
vec3 voronoi(vec2 x) {
  vec2 n = floor(x);
  vec2 f = fract(x);
  float f1 = 8.0;
  float f2 = 8.0;
  float id = 0.0;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 g = vec2(float(i), float(j));
      vec2 o = hash22(n + g);
      vec2 r = g + o - f;
      float d = length(r);
      if (d < f1) {
        f2 = f1;
        f1 = d;
        id = hash21(n + g + 3.1);
      } else if (d < f2) {
        f2 = d;
      }
    }
  }
  return vec3(f1, f2, id);
}

float cellPattern(vec2 p, float strength) {
  if (strength <= 0.001) return 1.0;
  vec3 v = voronoi(p);
  float wall = smoothstep(0.055, 0.015, v.y - v.x);
  float fill = 0.86 + 0.14 * v.z;
  float micro = 1.0 + 0.08 * sin(v.x * 28.0 + v.z * 12.0);
  return mix(1.0, fill * micro - wall * 0.32, strength);
}

vec3 strawberryCap(vec2 uv) {
  float u = uv.x;
  float v = uv.y;
  float au = abs(u);

  // ---- flesh base -------------------------------------------------------
  float ripe = clamp(uRipeness, 0.05, 1.0);
  float n1 = fbm(vec2(u * 4.5, v * 7.0));
  float n2 = fbm(vec2(u * 11.0 + 5.0, v * 16.0));
  vec3 fleshOuter = mix(vec3(0.55, 0.16, 0.07), vec3(0.83, 0.16, 0.055), ripe);
  vec3 fleshInner = mix(vec3(0.74, 0.28, 0.13), vec3(0.96, 0.34, 0.17), ripe);
  float edgeFall = smoothstep(0.18, 0.96, au);
  vec3 col = mix(fleshInner, fleshOuter, edgeFall * 0.9);
  col *= 0.82 + 0.28 * n1;
  col = mix(col, col * vec3(1.12, 0.86, 0.72), n2 * 0.18);

  // ---- vascular rays ----------------------------------------------------
  vec2 rc = vec2(u, (v - 0.40));
  float rLen = length(rc * vec2(1.2, 1.0));
  float ang = atan(rc.y, rc.x);
  float rayWave = sin(ang * 23.0 + sin(ang * 6.0) * 1.8 + v * 5.0);
  float rays = smoothstep(0.52, 0.92, rayWave * 0.5 + 0.5);
  float rayBand = smoothstep(0.14, 0.23, rLen) * (1.0 - smoothstep(0.42, 0.62, rLen));
  col = mix(col, vec3(0.99, 0.82, 0.72), rays * rayBand * 0.42);

  // ---- white core -------------------------------------------------------
  float coreHalf = (0.115 + uCore * 0.38) * (0.78 + 0.30 * sin(clamp(v, 0.0, 1.0) * 3.14159));
  float cy = (v - 0.40) / 0.37;
  float cxn = u / max(coreHalf, 0.02);
  float coreD = sqrt(cxn * cxn * 0.72 + cy * cy * 0.9);
  // slight lobes at the shoulders
  coreD += 0.06 * sin(ang * 5.0) * smoothstep(0.25, 0.0, v);
  float core = 1.0 - smoothstep(0.86, 1.02, coreD);
  float coreEdge = smoothstep(0.72, 0.96, coreD) * (1.0 - smoothstep(0.98, 1.16, coreD));
  vec3 coreCol = mix(vec3(0.94, 0.82, 0.72), vec3(1.0, 0.93, 0.86), 1.0 - smoothstep(0.2, 0.95, coreD));
  coreCol *= 0.92 + 0.12 * fbm(vec2(u * 9.0, v * 14.0));
  // core cells are long and stretched
  float coreCells = cellPattern(vec2(u * 16.0, v * 46.0), clamp(uCell, 0.0, 1.0) * 0.7);
  col = mix(col, coreCol * mix(1.0, coreCells, step(0.5, uCell)), core);
  // pink halo around the core
  col = mix(col, vec3(0.97, 0.64, 0.54), coreEdge * 0.26);

  // ---- central cavity ---------------------------------------------------
  float slitHalf = (0.022 + uCavity * 0.055) * (1.0 - 0.45 * pow((v - 0.45) / 0.23, 2.0));
  float slitMask = (1.0 - smoothstep(slitHalf * 0.72, slitHalf, au)) * smoothstep(0.20, 0.27, v) * (1.0 - smoothstep(0.64, 0.73, v));
  float slitRim = (1.0 - smoothstep(slitHalf * 1.05, slitHalf * 1.65, au)) * smoothstep(0.19, 0.27, v) * (1.0 - smoothstep(0.63, 0.74, v)) - slitMask;
  col = mix(col, vec3(0.82, 0.36, 0.28), max(slitRim, 0.0) * 0.55);
  col = mix(col, vec3(0.10, 0.018, 0.018), slitMask);
  // tiny seeds inside the cavity (vertical row)
  for (int i = 0; i < 6; i++) {
    float fi = float(i);
    float sy = 0.285 + fi * 0.056;
    float sx = 0.30 * slitHalf * sin(fi * 2.4 + 1.2);
    vec2 d = vec2((u - sx) / (slitHalf * 0.44), (v - sy) / 0.024);
    float dotMask = 1.0 - smoothstep(0.72, 1.0, length(d));
    float hi = (1.0 - smoothstep(0.0, 0.5, length(d - vec2(-0.25, -0.25))));
    vec3 sc = mix(vec3(0.72, 0.48, 0.15), vec3(1.0, 0.82, 0.4), hi * 0.7);
    col = mix(col, sc, dotMask * slitMask);
  }

  // ---- cells / tissue detail -------------------------------------------
  float cellStrength = uCell <= 0.5 ? 0.0 : (uCell <= 1.5 ? 0.42 : (uCell <= 2.5 ? 0.82 : 1.0));
  vec2 cellUv = vec2(u * 15.0, v * 21.0);
  if (uCell > 2.5) cellUv *= 1.65;
  float cells = cellPattern(cellUv, 1.0);
  col *= mix(1.0, cells, cellStrength * 0.72);
  // wet juice glints
  float glint = smoothstep(0.93, 1.0, fbm(vec2(u * 26.0, v * 30.0))) * (0.35 + 0.45 * n2);
  col += vec3(1.0, 0.92, 0.85) * glint * 0.22 * (1.0 - core * 0.5);

  // ---- skin rim ---------------------------------------------------------
  float rim = smoothstep(0.955, 0.985, au);
  vec3 skinCol = mix(vec3(0.5, 0.13, 0.05), vec3(0.78, 0.11, 0.05), ripe);
  col = mix(col, skinCol, rim);
  float rimGloss = smoothstep(0.90, 0.97, au) * (1.0 - rim);
  col = mix(col, vec3(0.95, 0.42, 0.28), rimGloss * 0.35);

  // ---- light & SSS ------------------------------------------------------
  float lit = 0.72 + 0.28 * clamp(dot(normalize(uLight), normalize(vec3(u * 0.5 - 0.2, 0.4 - v, 0.85))), 0.0, 1.0);
  float sss = core * 0.18 + coreEdge * 0.35 + (1.0 - edgeFall) * 0.12;
  col = col * lit + vec3(1.0, 0.35, 0.2) * sss * 0.22;
  // focus falloff at the very bottom tip
  col *= 0.97 + 0.05 * sin(v * 3.14159);
  return col;
}

vec3 watermelonCap(vec2 uv) {
  float u = uv.x;
  float v = uv.y;
  float au = abs(u);
  float ripe = clamp(uRipeness, 0.05, 1.0);
  float rind = clamp(uRind, 0.04, 0.35);

  // flesh: gradient from pink near the rind to deep red at the heart
  float heart = exp(-pow(length(vec2(u * 0.72, (v - 0.45) * 0.85)), 2.0) * 2.4);
  float n1 = fbm(vec2(u * 5.0, v * 6.0));
  float n2 = fbm(vec2(u * 13.0, v * 19.0));
  vec3 fleshDeep = mix(vec3(0.72, 0.15, 0.15), vec3(0.90, 0.10, 0.12), ripe);
  vec3 fleshLight = mix(vec3(0.86, 0.42, 0.36), vec3(1.0, 0.33, 0.29), ripe);
  vec3 col = mix(fleshLight, fleshDeep, smoothstep(0.15, 0.85, heart + n1 * 0.22));
  col *= 0.86 + 0.24 * n1;
  col = mix(col, col * vec3(1.06, 0.9, 0.86), (n2 - 0.5) * 0.35);

  // juicy sugar crystals / water cells
  float sugar = smoothstep(0.9, 0.995, noise2(vec2(u * 42.0, v * 34.0)));
  col += vec3(1.0, 0.82, 0.78) * sugar * 0.2;

  // pale central placenta line
  float axis = exp(-pow(u / 0.055, 2.0)) * (0.6 + 0.4 * sin(v * 9.0));
  col = mix(col, vec3(0.98, 0.78, 0.7), axis * 0.35);

  // rind bands
  float rindEdge = smoothstep(1.0 - rind * 1.3, 1.0 - rind, au);
  float rindWhite = smoothstep(1.0 - rind * 2.5, 1.0 - rind * 1.35, au);
  vec3 whiteRind = mix(vec3(0.74, 0.82, 0.58), vec3(0.92, 0.95, 0.78), smoothstep(1.0 - rind * 2.0, 1.0 - rind * 1.1, au));
  col = mix(col, whiteRind, rindWhite * 0.96);
  vec3 greenRind = mix(vec3(0.08, 0.22, 0.08), vec3(0.16, 0.4, 0.13), n1);
  col = mix(col, greenRind, rindEdge);
  // thin pale inner rind transition
  float trans = smoothstep(1.0 - rind * 2.9, 1.0 - rind * 2.2, au) * (1.0 - smoothstep(1.0 - rind * 2.2, 1.0 - rind * 1.7, au));
  col = mix(col, vec3(0.94, 0.8, 0.72), trans * 0.5);

  // seeds in rows (black teardrops) — only if seed count is meaningful
  if (uSeedCount > 25.0) {
    float cols = 4.0;
    for (int c = 0; c < 4; c++) {
      float fc = float(c);
      float cx = (c < 2 ? -1.0 : 1.0) * (0.17 + 0.16 * (c == 0 || c == 2 ? 0.0 : 1.0));
      for (int r = 0; r < 5; r++) {
        float fr = float(r);
        if (fr > 4.0 - step(0.5, mod(fc * 2.0 + fr, 3.0))) continue;
        float cy = 0.235 + fr * 0.095 + 0.018 * sin(fc * 2.0 + fr * 3.0);
        float cxo = cx + 0.04 * sin(fr * 2.1 + fc * 1.4);
        vec2 d = vec2(u - cxo, v - cy);
        // rotate toward the heart
        float ang = (cx > 0.0 ? 1.0 : -1.0) * (0.28 + 0.16 * sin(fr * 1.3 + fc));
        float ca = cos(ang), sa = sin(ang);
        vec2 dr = vec2(ca * d.x - sa * d.y, sa * d.x + ca * d.y);
        float sz = 0.030 * uSeedSize;
        float sd = length(vec2(dr.x / (sz * 0.62), dr.y / (sz * 1.35)));
        float mask = 1.0 - smoothstep(0.78, 1.0, sd);
        float hi = 1.0 - smoothstep(0.1, 0.75, length(vec2(dr.x / (sz * 0.5) + 0.25, dr.y / (sz * 1.2) + 0.3)));
        vec3 seedCol = mix(vec3(0.035, 0.025, 0.02), vec3(0.24, 0.17, 0.11), hi * 0.75);
        col = mix(col, seedCol, mask);
      }
    }
  }

  // cells
  float cellStrength = uCell <= 0.5 ? 0.0 : (uCell <= 1.5 ? 0.35 : (uCell <= 2.5 ? 0.7 : 1.0));
  vec2 cellUv = vec2(u * 11.0, v * 14.0);
  if (uCell > 2.5) cellUv *= 1.75;
  float cells = cellPattern(cellUv, 1.0);
  col *= mix(1.0, cells, cellStrength * 0.55 * (1.0 - rindEdge));

  // light and juicy SSS
  float lit = 0.72 + 0.28 * clamp(dot(normalize(uLight), normalize(vec3(u * 0.5 - 0.2, 0.4 - v, 0.85))), 0.0, 1.0);
  float sss = heart * 0.3 + (1.0 - rindWhite) * 0.12;
  col = col * lit + vec3(0.95, 0.22, 0.18) * sss * 0.26;
  float glint = smoothstep(0.94, 1.0, fbm(vec2(u * 24.0, v * 28.0)));
  col += vec3(1.0, 0.88, 0.8) * glint * 0.16;
  return col;
}

void main() {
  vec2 p = vec2(vUv.x, vUv.y);
  vec3 col = uKind < 0.5 ? strawberryCap(p) : watermelonCap(p);
  // gentle vignette / edge darkening
  float vig = 1.0 - 0.18 * smoothstep(0.75, 1.0, abs(p.x));
  col *= vig;
  gl_FragColor = vec4(col, 1.0);
}
`

export function calyxColor(ripe: number): THREE.Color {
  const t = Math.max(0, Math.min(1, ripe))
  const dry = Math.max(0, Math.min(1, (t - 0.86) / 0.14))
  const fresh = [0.08 + 0.06 * t, 0.36 + 0.1 * Math.min(t, 0.8), 0.07 + 0.03 * t]
  const dried = [0.34, 0.27, 0.11]
  return new THREE.Color().setRGB(
    fresh[0] + (dried[0] - fresh[0]) * dry,
    fresh[1] + (dried[1] - fresh[1]) * dry,
    fresh[2] + (dried[2] - fresh[2]) * dry,
  )
}

export function createMaterials(p: FruitParams): MaterialSet {
  const isMelon = p.kind === 'watermelon'
  const ripe = p.ripeness
  const skin = new THREE.MeshPhysicalMaterial({
    vertexColors: true,
    roughness: isMelon ? 0.34 : 0.30,
    metalness: 0,
    clearcoat: isMelon ? 0.22 : 0.3,
    clearcoatRoughness: isMelon ? 0.38 : 0.32,
    sheen: isMelon ? 0.06 : 0.11,
    sheenColor: new THREE.Color(isMelon ? '#8bd47c' : '#ff7d66'),
    sheenRoughness: 0.55,
    side: THREE.FrontSide,
  })
  const seeds = new THREE.MeshStandardMaterial({
    color: isMelon
      ? new THREE.Color().setRGB(0.07 + (1 - ripe) * 0.45, 0.055 + (1 - ripe) * 0.42, 0.04 + (1 - ripe) * 0.3)
      : new THREE.Color().setRGB(0.78 - ripe * 0.16, 0.48 - ripe * 0.18, 0.14 - ripe * 0.04),
    roughness: 0.42,
    metalness: 0.02,
  })
  const flesh = new THREE.MeshPhysicalMaterial({
    color: isMelon ? new THREE.Color().setRGB(0.78, 0.13, 0.16) : new THREE.Color().setRGB(0.78, 0.2, 0.12),
    roughness: 0.38,
    clearcoat: 0.25,
    sheen: 0.4,
    sheenColor: new THREE.Color('#ff8c7a'),
    transmission: isMelon ? 0.12 : 0.05,
    thickness: 0.18,
    attenuationColor: new THREE.Color(isMelon ? '#e23a3a' : '#e05a3a'),
    attenuationDistance: 0.6,
  })
  const core = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(isMelon ? '#f0d8c6' : '#f5e8dd'),
    roughness: 0.52,
    clearcoat: 0.18,
    sheen: 0.3,
    sheenColor: new THREE.Color('#ffcfc2'),
    transmission: 0.06,
    thickness: 0.2,
    attenuationColor: new THREE.Color('#ffd9c9'),
    attenuationDistance: 0.5,
  })
  const cavity = new THREE.MeshStandardMaterial({
    color: new THREE.Color('#3c0a0c'),
    roughness: 0.32,
    metalness: 0,
  })
  const fiber = new THREE.MeshStandardMaterial({
    color: new THREE.Color(isMelon ? '#f1cfa6' : '#f6e0c8'),
    roughness: 0.5,
    transparent: true,
    opacity: 0.9,
  })
  const fiberLines = new THREE.LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: 0.8,
    depthWrite: false,
  })
  const calyx = new THREE.MeshPhysicalMaterial({
    color: calyxColor(ripe),
    roughness: 0.62,
    sheen: 0.22,
    sheenColor: new THREE.Color('#b7dc86'),
    side: THREE.DoubleSide,
  })
  const stem = new THREE.MeshStandardMaterial({
    color: new THREE.Color().setRGB(0.42 + (1 - ripe) * 0.1, 0.52 - ripe * 0.16, 0.2 + (1 - ripe) * 0.05),
    roughness: 0.7,
  })
  const cap = new THREE.ShaderMaterial({
    vertexShader: CAP_VERT,
    fragmentShader: CAP_FRAG,
    side: THREE.DoubleSide,
    uniforms: {
      uKind: { value: isMelon ? 1 : 0 },
      uRipeness: { value: ripe },
      uCore: { value: p.coreSize },
      uCavity: { value: p.cavitySize },
      uRind: { value: p.rindThickness },
      uCell: { value: CELL_MODE[p.cellDetail] },
      uCutRatio: { value: Math.abs(p.cutPos) },
      uSeedCount: { value: p.seedCount },
      uSeedSize: { value: p.seedSize },
      uTime: { value: 0 },
      uLight: { value: new THREE.Vector3(-0.55, 0.75, 0.85).normalize() },
    },
  })
  const shadow = new THREE.MeshBasicMaterial({
    color: 0x000000,
    transparent: true,
    opacity: 0.36,
    depthWrite: false,
  })
  const all = [skin, seeds, flesh, core, cavity, fiber, fiberLines, calyx, stem, cap, shadow]
  return { skin, seeds, flesh, core, cavity, fiber, fiberLines, calyx, stem, cap, shadow, all }
}
