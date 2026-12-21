import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { FruitParams } from './types'
import { clamp, hash, mix, mulberry32, smoothstep } from './rng'

export interface SeedInfo {
  s: number
  angle: number
  pos: THREE.Vector3
  normal: THREE.Vector3
  size: number
  row?: number
}

export interface FruitShape {
  p: FruitParams
  maxR: number
  depthR: number
  height: number
  yTop: number
  yBottom: number
  topDent: number
  radiusFactor: (s: number) => number
  radiusAt: (s: number) => number
  centerAt: (s: number) => THREE.Vector3
  point: (s: number, a: number, radialScale?: number) => THREE.Vector3
  normalAt: (s: number, a: number) => THREE.Vector3
}

export function makeShape(p: FruitParams): FruitShape {
  const maxR = p.width * 0.5
  const depthScale = p.depthRatio
  const height = p.height
  const topDent = height * 0.035
  const isMelon = p.kind === 'watermelon'
  const exponent = isMelon ? 0.48 : 0.56

  const warp = isMelon ? 1.0 : 0.98 - clamp(p.shoulder) * 0.26
  const radiusFactor = (sInput: number) => {
    const s = clamp(sInput)
    // Skew the profile so the widest part sits at the shoulders for strawberry,
    // while keeping a smooth heart-like top and a tapered tip.
    const w = Math.pow(s, warp)
    let r = Math.pow(Math.max(0, Math.sin(Math.PI * w)), exponent)
    const t = smoothstep(0.36, 1.0, s)
    r *= 1 - p.taper * (isMelon ? 0.22 : 0.62) * t
    r *= 1 + (p.shoulder - 0.5) * (isMelon ? 0.1 : 0.14) * Math.exp(-Math.pow((s - 0.3) / 0.24, 2))
    return Math.max(0, r)
  }

  const radiusAt = (s: number) => maxR * radiusFactor(s)
  const centerAt = (s: number) => {
    const b = Math.sin(Math.PI * clamp(s))
    return new THREE.Vector3(p.bendX * b - 0, (0.5 - clamp(s)) * height - topDent * Math.exp(-Math.pow(clamp(s) / 0.075, 2)), p.bendY * b)
  }

  const point = (sInput: number, angle: number, radialScale = 1) => {
    const s = clamp(sInput)
    let R = radiusFactor(s) * maxR * radialScale
    R *= 1 + p.ribs * (isMelon ? 0.03 : 0.016) * Math.cos(angle * (isMelon ? Math.max(3, p.stripeCount) : 5) + 0.4)
    // asymmetry (keeps profile smooth)
    R *= 1 + p.asymmetry * Math.sin(angle + 1.1) * Math.pow(Math.sin(Math.PI * s), 0.7)
    const x = R * Math.cos(angle)
    const z = R * depthScale * Math.sin(angle)
    const c = centerAt(s)
    return new THREE.Vector3(c.x + x, c.y, c.z + z)
  }

  const normalAt = (s: number, angle: number) => {
    const eps = 0.002
    const p0 = point(s, angle)
    const ps = point(Math.min(1, s + eps), angle).sub(point(Math.max(0, s - eps), angle))
    const pa = point(s, angle + eps).sub(point(s, angle - eps))
    const n = new THREE.Vector3().crossVectors(pa, ps)
    if (n.lengthSq() < 1e-10) return new THREE.Vector3(Math.cos(angle), 0, Math.sin(angle)).normalize()
    n.normalize()
    const radial = new THREE.Vector3(Math.cos(angle), 0, Math.sin(angle) * depthScale).normalize()
    if (n.dot(radial) < 0) n.negate()
    return n
  }

  return {
    p,
    maxR,
    depthR: maxR * depthScale,
    height,
    yTop: height * 0.5,
    yBottom: -height * 0.5,
    topDent,
    radiusFactor,
    radiusAt,
    centerAt,
    point,
    normalAt,
  }
}

/* ------------------------------------------------------------------ */
/* Seed layouts                                                        */
/* ------------------------------------------------------------------ */

export function layoutStrawberrySeeds(shape: FruitShape, p: FruitParams): SeedInfo[] {
  const rng = mulberry32(p.seed * 7919 + 17)
  const n = Math.round(p.seedCount)
  const out: SeedInfo[] = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  const offset = rng() * Math.PI * 2
  for (let i = 0; i < n; i++) {
    const f = (i + 0.5) / n
    let s = 0.06 + 0.87 * Math.pow(f, 0.93)
    s += (rng() - 0.5) * 0.012
    s = clamp(s, 0.035, 0.955)
    let angle = i * golden + offset + (rng() - 0.5) * 0.15
    const pos = shape.point(s, angle)
    const normal = shape.normalAt(s, angle)
    // smaller seeds near the stem and the tip
    const edge = Math.min(1, Math.sin(Math.PI * s) * 1.8)
    const size = (0.62 + 0.52 * edge) * (0.85 + rng() * 0.3)
    out.push({ s, angle, pos, normal, size })
  }
  return out
}

export function layoutWatermelonSeeds(shape: FruitShape, p: FruitParams): SeedInfo[] {
  const rng = mulberry32(p.seed * 6151 + 91)
  const n = Math.round(p.seedCount)
  const out: SeedInfo[] = []
  if (n === 0) return out
  const rows = Math.max(4, Math.min(10, Math.round(4 + p.fiberDensity * 4)))
  const perRow = Math.max(1, Math.ceil(n / rows))
  const baseAngles: number[] = []
  for (let r = 0; r < rows; r++) baseAngles.push((r / rows) * Math.PI * 2 + 0.22)
  for (let i = 0; i < n; i++) {
    const row = i % rows
    const j = Math.floor(i / rows)
    const tf = (j + 0.5) / perRow
    const s = clamp(0.17 + 0.66 * tf + (rng() - 0.5) * 0.025, 0.12, 0.88)
    const angle = baseAngles[row] + (rng() - 0.5) * 0.16 + 0.06 * Math.sin(tf * 8 + row)
    const radial = 0.43 + 0.2 * Math.sin(Math.PI * tf) + (rng() - 0.5) * 0.05
    const pos = shape.point(s, angle, radial)
    const normal = shape.normalAt(s, angle)
    out.push({ s, angle, pos, normal, size: 0.85 + rng() * 0.3, row })
  }
  return out
}

export function layoutSeeds(shape: FruitShape, p: FruitParams): SeedInfo[] {
  return p.kind === 'watermelon' ? layoutWatermelonSeeds(shape, p) : layoutStrawberrySeeds(shape, p)
}

/* ------------------------------------------------------------------ */
/* Body mesh with dimples                                              */
/* ------------------------------------------------------------------ */

class DimpleGrid {
  bins = new Map<number, SeedInfo[]>()
  key(a: number, b: number) {
    return a * 4096 + b
  }
  constructor(public seeds: SeedInfo[], public shape: FruitShape, public p: FruitParams) {
    const cell = 0.09
    for (const s of seeds) {
      const a = Math.floor((s.s % 1 + 1) % 1 / cell)
      const b = Math.floor((((s.angle % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2)) / (Math.PI * 2) / cell)
      const k = this.key(a, b)
      if (!this.bins.has(k)) this.bins.set(k, [])
      this.bins.get(k)!.push(s)
    }
  }
  sample(s: number, angle: number): { factor: number; d: number } {
    if (this.p.kind === 'watermelon' || this.p.dimpleDepth <= 0) return { factor: 0, d: 99 }
    const cell = 0.09
    const a0 = Math.floor(s / cell)
    const b0 = Math.floor((((angle % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2)) / (Math.PI * 2) / cell)
    let minD = 99
    const rad = this.shape.radiusAt(s)
    const R = Math.max(0.05, this.p.dimpleRadius * 2.1)
    for (let da = -1; da <= 1; da++) {
      for (let db = -1; db <= 1; db++) {
        const arr = this.bins.get(this.key(a0 + da, ((b0 + db) % 32 + 32) % 32))
        if (!arr) continue
        for (const sd of arr) {
          const ds = (s - sd.s) * this.shape.height
          let dA = angle - sd.angle
          while (dA > Math.PI) dA -= Math.PI * 2
          while (dA < -Math.PI) dA += Math.PI * 2
          const dAng = dA * rad
          const d = Math.hypot(ds, dAng)
          if (d < minD) minD = d
        }
      }
    }
    const x = minD / R
    return { factor: Math.exp(-x * x), d: minD }
  }
}

export interface BodyResult {
  geometry: THREE.BufferGeometry
  dimpleAttr: Float32Array
}

export function buildBodyGeometry(shape: FruitShape, seeds: SeedInfo[], nu = 160, nv = 112, applyDimple = true): BodyResult {
  const p = shape.p
  const grid = new DimpleGrid(seeds, shape, p)
  const cols = nu + 1
  const rows = nv + 1
  const pos = new Float32Array(cols * rows * 3)
  const uv = new Float32Array(cols * rows * 2)
  const color = new Float32Array(cols * rows * 3)
  const dimpleAttr = new Float32Array(cols * rows)
  const sMin = 0.001
  const sMax = 0.999

  for (let j = 0; j < rows; j++) {
    const s = mix(sMin, sMax, j / (rows - 1))
    for (let i = 0; i < cols; i++) {
      const a = (i / nu) * Math.PI * 2
      const pt = shape.point(s, a)
      let dim = 0
      if (applyDimple) {
        const d = grid.sample(s, a)
        dim = d.factor
        if (dim > 0) {
          const disp = p.dimpleDepth * (0.9 * dim + 0.12 * Math.exp(-Math.pow(d.d / (p.dimpleRadius * 2.6), 2)))
          // move inward following the radial direction and slightly up toward the dimple center
          pt.x -= Math.cos(a) * disp
          pt.z -= Math.sin(a) * shape.p.depthRatio * disp
          pt.y += Math.sin(Math.PI * s) * disp * 0.12
        }
      }
      const idx = j * cols + i
      pos[idx * 3] = pt.x
      pos[idx * 3 + 1] = pt.y
      pos[idx * 3 + 2] = pt.z
      uv[idx * 2] = i / nu
      uv[idx * 2 + 1] = s
      dimpleAttr[idx] = dim
      // vertex color: ripeness gradient + darker dimples + pale shoulders
      if (p.kind === 'strawberry') {
        const ripe = p.ripeness
        const shoulderGreen = smoothstep(0.18, 0.0, s) * (1 - smoothstep(0.55, 0.95, ripe))
        const pale = smoothstep(0.93, 0.55, ripe)
        const baseR = mix(0.35, 0.86, ripe) * mix(1, 0.82, pale * 0.6)
        const baseG = mix(0.42, 0.09, ripe) * mix(1, 1.1, shoulderGreen) + shoulderGreen * 0.32 + pale * 0.28
        const baseB = mix(0.16, 0.05, ripe) + shoulderGreen * 0.1 + pale * 0.14
        const shade = 1 - 0.36 * dim
        const speck = (hash(idx * 3 + 1) - 0.5) * 0.045 * (0.5 + ripe * 0.5)
        color[idx * 3] = clamp((baseR + speck) * shade)
        color[idx * 3 + 1] = clamp((baseG + speck * 1.4) * shade)
        color[idx * 3 + 2] = clamp((baseB + speck) * shade)
      } else {
        const stripe = 0.5 + 0.5 * Math.cos(a * Math.max(3, p.stripeCount) + Math.sin(s * 5) * 0.35)
        const dark = smoothstep(1 - p.stripeWidth, 1 - p.stripeWidth + 0.16, stripe)
        const w = 0.12 + 0.05 * (1 - p.ripeness)
        color[idx * 3] = mix(0.13, 0.035, dark) * (1 - w * 0.1)
        color[idx * 3 + 1] = mix(0.42, 0.20, dark)
        color[idx * 3 + 2] = mix(0.16, 0.07, dark)
      }
    }
  }

  const indices: number[] = []
  for (let j = 0; j < nv; j++) {
    for (let i = 0; i < nu; i++) {
      const a = j * cols + i
      const b = a + 1
      const c = a + cols
      const d = c + 1
      indices.push(a, b, c, b, d, c)
    }
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
  geo.setAttribute('color', new THREE.BufferAttribute(color, 3))
  geo.setIndex(indices)
  geo.computeVertexNormals()
  geo.computeBoundingSphere()
  return { geometry: geo, dimpleAttr }
}

/* ------------------------------------------------------------------ */
/* Calyx leaves & stem                                                 */
/* ------------------------------------------------------------------ */

export function buildCalyx(shape: FruitShape, p: FruitParams): THREE.BufferGeometry {
  const rng = mulberry32(p.seed * 3571 + 5)
  const geos: THREE.BufferGeometry[] = []
  const isMelon = p.kind === 'watermelon'
  const leaves = Math.max(isMelon ? 2 : 4, Math.round(p.calyxLeaves))
  const scale = p.calyxSize * (isMelon ? 0.55 : 1)
  const topY = shape.yTop - shape.topDent
  const lenSeg = 10
  const widSeg = 4
  for (let l = 0; l < leaves; l++) {
    const ang = (l / leaves) * Math.PI * 2 + (rng() - 0.5) * 0.25
    const L = (isMelon ? 0.34 : 0.72) * scale * (0.78 + rng() * 0.38)
    const W = (isMelon ? 0.16 : 0.24) * scale * (0.82 + rng() * 0.36)
    const droop = (0.34 + rng() * 0.28) * (isMelon ? 1.2 : 1)
    const curl = (rng() - 0.5) * 0.32
    const verts: number[] = []
    const uvs: number[] = []
    for (let i = 0; i <= lenSeg; i++) {
      const t = i / lenSeg
      const radial = 0.03 + (0.12 + L) * Math.pow(t, 0.86)
      const lift = Math.sin(Math.PI * t) * L * (0.18 - droop * 0.3) + Math.sin(t * Math.PI) * 0.08
      const y = topY + 0.03 + lift - droop * Math.pow(t, 1.75) * L * 0.62
      const cx = Math.cos(ang) * radial
      const cz = Math.sin(ang) * radial * shape.p.depthRatio
      const side = new THREE.Vector3(-Math.sin(ang), 0, Math.cos(ang) * shape.p.depthRatio)
      const w = W * Math.pow(Math.sin(Math.PI * clamp(t * 0.94 + 0.06)), 0.62) * (1 + 0.12 * Math.sin(t * 17 + l))
      for (let k = 0; k <= widSeg; k++) {
        const u = k / widSeg * 2 - 1
        const twist = curl * t
        const vx = cx + side.x * u * w + Math.sin(twist) * 0
        const vz = cz + side.z * u * w
        const vy = y + u * u * w * 0.24 + Math.sin(t * 2.1 + l) * u * w * twist * 0.28
        verts.push(vx, vy, vz)
        uvs.push(t, (u + 1) / 2)
      }
    }
    const cols = widSeg + 1
    const idx: number[] = []
    for (let i = 0; i < lenSeg; i++) {
      for (let k = 0; k < widSeg; k++) {
        const a = i * cols + k
        const b = a + 1
        const c = a + cols
        const d = c + 1
        idx.push(a, c, b, b, c, d)
      }
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3))
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2))
    g.setIndex(idx)
    g.computeVertexNormals()
    geos.push(g)
  }
  const merged = mergeGeometries(geos, false)
  merged.computeVertexNormals()
  return merged
}

export function buildStem(shape: FruitShape, p: FruitParams): THREE.BufferGeometry {
  const isMelon = p.kind === 'watermelon'
  const r = (isMelon ? 0.06 : 0.052) * p.calyxSize
  const h = (isMelon ? 0.22 : 0.34) * (0.8 + p.calyxSize * 0.25)
  const g = new THREE.CylinderGeometry(r * 0.82, r, h, 10, 3, false)
  g.translate(0, shape.yTop - shape.topDent + h * 0.42, 0)
  // slightly bend via vertex manipulation
  const pos = g.attributes.position as THREE.BufferAttribute
  for (let i = 0; i < pos.count; i++) {
    const y = pos.getY(i)
    const k = Math.max(0, (y - (shape.yTop - shape.topDent)) / h)
    pos.setX(i, pos.getX(i) + k * k * 0.035)
  }
  g.computeVertexNormals()
  return g
}

/* ------------------------------------------------------------------ */
/* Core, cavity, flesh shell                                           */
/* ------------------------------------------------------------------ */

export function buildCoreStrawberry(shape: FruitShape, p: FruitParams): THREE.BufferGeometry {
  const cf = p.coreSize
  const coreGeo = buildBodyGeometry(
    {
      ...shape,
      maxR: shape.maxR * cf,
      depthR: shape.depthR * cf * 0.63,
      height: shape.height * 0.74,
      yTop: shape.height * 0.35,
      yBottom: -shape.height * 0.39,
      topDent: 0,
      radiusFactor: (s) => Math.pow(Math.max(0, Math.sin(Math.PI * clamp(s))), 0.5) * (1 + (1 - s) * 0.18),
      radiusAt: (s) => shape.maxR * cf * Math.pow(Math.max(0, Math.sin(Math.PI * clamp(s))), 0.5),
      centerAt: (s) => new THREE.Vector3(0, (0.23 - clamp(s) * 0.72) * shape.height, 0),
      point: (s, a, rs = 1) => {
        const R = shape.maxR * cf * Math.pow(Math.max(0, Math.sin(Math.PI * clamp(s))), 0.5) * (1 + (1 - s) * 0.18) * rs
        return new THREE.Vector3(R * Math.cos(a), (0.23 - clamp(s) * 0.72) * shape.height, R * shape.p.depthRatio * 0.63 * Math.sin(a))
      },
      normalAt: () => new THREE.Vector3(0, 0, 1),
      p: { ...shape.p, dimpleDepth: 0 },
    },
    [],
    72,
    48,
    false,
  ).geometry
  return coreGeo
}

export function buildCavityMesh(shape: FruitShape, p: FruitParams): THREE.BufferGeometry {
  const s = new THREE.SphereGeometry(1, 28, 22)
  const sc = p.cavitySize
  s.scale(shape.maxR * 0.055 * (0.5 + sc), shape.height * 0.17 * sc, shape.depthR * 0.3 * (0.55 + sc * 0.5))
  s.translate(0, (0.5 - 0.46) * shape.height, 0)
  return s
}

/* ------------------------------------------------------------------ */
/* Seeds mesh geometry                                                 */
/* ------------------------------------------------------------------ */

export function buildSeedGeometry(kind: FruitParams['kind']): THREE.BufferGeometry {
  const g = new THREE.SphereGeometry(1, 10, 7)
  const pos = g.attributes.position as THREE.BufferAttribute
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i)
    const y = pos.getY(i)
    const z = pos.getZ(i)
    if (kind === 'strawberry') {
      // teardrop achene
      const taper = 1 - 0.35 * smoothstep(0.0, 1.0, y)
      pos.setXYZ(i, x * 0.46 * taper, y * 1.0, z * 0.3 * taper)
    } else {
      // watermelon seed: flat oval with pointed tip
      const tip = 1 - 0.5 * smoothstep(0.1, 1.0, y)
      pos.setXYZ(i, x * 0.52 * tip, y * 1.0, z * 0.24)
    }
  }
  g.computeVertexNormals()
  return g
}

/* ------------------------------------------------------------------ */
/* Fibers                                                              */
/* ------------------------------------------------------------------ */

export function buildFibers(shape: FruitShape, p: FruitParams, seeds: SeedInfo[]): { lines: THREE.BufferGeometry; tubes: THREE.BufferGeometry } {
  const rng = mulberry32(p.seed * 2281 + 31)
  const isMelon = p.kind === 'watermelon'
  const mainCount = Math.round((isMelon ? 8 : 7) + p.fiberDensity * (isMelon ? 10 : 14))
  const branchEvery = Math.max(1, Math.round(mix(9, 2, p.fiberDensity)))
  const linePos: number[] = []
  const lineCol: number[] = []
  const tubeGeos: THREE.BufferGeometry[] = []

  const coreRadius = (s: number) => {
    if (isMelon) return shape.radiusAt(s) * 0.22 * (1 + p.fiberSpread * 0.4)
    return shape.radiusAt(s) * (0.16 + p.coreSize * 0.72) * (1 - 0.25 * smoothstep(0.55, 1, s))
  }
  const fiberColor = (t: number): [number, number, number] => {
    if (isMelon) return [0.95, 0.82, 0.66]
    return [mix(1.0, 0.95, t), mix(0.93, 0.62, t), mix(0.82, 0.52, t)]
  }

  const addLine = (a: THREE.Vector3, b: THREE.Vector3, col: [number, number, number]) => {
    linePos.push(a.x, a.y, a.z, b.x, b.y, b.z)
    lineCol.push(...col, ...col)
  }

  // main vascular bundles from the stem down to the tip
  for (let m = 0; m < mainCount; m++) {
    const baseAngle = (m / mainCount) * Math.PI * 2 + (rng() - 0.5) * 0.25
    const pts: THREE.Vector3[] = []
    const nSeg = 18
    for (let i = 0; i <= nSeg; i++) {
      const s = mix(0.04, 0.955, i / nSeg)
      const wob = 0.055 * Math.sin(s * 11 + m * 1.7) * (0.4 + p.fiberSpread)
      const ang = baseAngle + wob + 0.12 * Math.sin(s * 5 + m)
      const rad = coreRadius(s) * (0.85 + 0.25 * Math.sin(s * 7 + m * 2)) * (0.85 + p.fiberSpread * 0.3)
      const c = shape.centerAt(s)
      const pt = new THREE.Vector3(
        c.x + Math.cos(ang) * rad,
        c.y,
        c.z + Math.sin(ang) * rad * shape.p.depthRatio,
      )
      pts.push(pt)
      if (i > 0) addLine(pts[i - 1], pt, fiberColor(s))
    }
    if (p.fiberDensity > 0.18) {
      const curve = new THREE.CatmullRomCurve3(pts)
      tubeGeos.push(new THREE.TubeGeometry(curve, 34, isMelon ? 0.006 : 0.0085, 4, false))
    }
  }

  // branches connecting selected seeds to the vascular skeleton
  for (let i = 0; i < seeds.length; i += branchEvery) {
    const sd = seeds[i]
    if (isMelon && rng() > 0.55 + p.fiberDensity * 0.4) continue
    if (!isMelon && rng() > 0.45 + p.fiberDensity * 0.55) continue
    const start = shape.point(sd.s, sd.angle, isMelon ? 0.63 : 0.955)
    const c = shape.centerAt(sd.s)
    const targetR = coreRadius(sd.s)
    const target = new THREE.Vector3(c.x + Math.cos(sd.angle + 0.4) * targetR, c.y, c.z + Math.sin(sd.angle + 0.4) * targetR * shape.p.depthRatio)
    const mid = start.clone().lerp(target, 0.5)
    mid.y += (rng() - 0.5) * 0.05
    mid.x += (rng() - 0.5) * 0.05
    addLine(start, mid, fiberColor(sd.s))
    addLine(mid, target, fiberColor(sd.s))
    if (i % (branchEvery * 3) === 0) {
      // radial spokes in the flesh
      const outer = shape.point(sd.s, sd.angle, 0.98)
      const inner = shape.point(sd.s, sd.angle, isMelon ? 0.42 : 0.25)
      addLine(inner, outer, fiberColor(sd.s))
    }
  }

  const lines = new THREE.BufferGeometry()
  lines.setAttribute('position', new THREE.Float32BufferAttribute(linePos, 3))
  lines.setAttribute('color', new THREE.Float32BufferAttribute(lineCol, 3))
  const tubes = tubeGeos.length ? mergeGeometries(tubeGeos, false) : new THREE.BufferGeometry()
  return { lines, tubes }
}

/* ------------------------------------------------------------------ */
/* Cut cap                                                             */
/* ------------------------------------------------------------------ */

export interface CutCapResult {
  geometry: THREE.BufferGeometry
  valid: boolean
  halfWidth: number
  zMin: number
  zMax: number
}

export function buildCutCap(shape: FruitShape, p: FruitParams): CutCapResult {
  const cutPos = p.cutPos * shape.depthR * 0.92
  const rows = 96
  const verts: number[] = []
  const uvs: number[] = []
  const extras: number[] = []
  const idx: number[] = []
  let maxExtent = 0
  const rowData: Array<{ ok: boolean; xL: number; xR: number; y: number; s: number; ext: number; xc: number }> = []

  for (let j = 0; j <= rows; j++) {
    const s = mix(0.004, 0.996, j / rows)
    const R = shape.radiusAt(s)
    const c = shape.centerAt(s)
    const localCut = cutPos - c.z
    const depthR = R * shape.p.depthRatio
    const e = localCut / Math.max(depthR, 1e-5)
    if (Math.abs(e) >= 0.999 || R < 1e-4) {
      rowData.push({ ok: false, xL: 0, xR: 0, y: c.y, s, ext: 0, xc: c.x })
      continue
    }
    const ext = R * Math.sqrt(Math.max(0, 1 - e * e))
    maxExtent = Math.max(maxExtent, ext)
    rowData.push({ ok: true, xL: c.x - ext, xR: c.x + ext, y: c.y, s, ext, xc: c.x })
  }

  let lastValid = -1
  for (let j = 0; j <= rows; j++) {
    const r = rowData[j]
    if (!r.ok) continue
    const base = verts.length / 3
    const u = maxExtent > 0 ? r.ext / maxExtent : 1
    verts.push(r.xL, r.y, cutPos + 0.0012)
    verts.push(r.xR, r.y, cutPos + 0.0012)
    uvs.push(-u, r.s)
    uvs.push(u, r.s)
    extras.push(1, 1) // placeholder (edge marker)
    if (lastValid >= 0) {
      const lb = lastValid * 2
      idx.push(lb, lb + 2, lb + 1, lb + 1, lb + 2, lb + 3)
    }
    lastValid = j
  }
  // compact: rebuild vertices only for valid rows and fix indices
  const validRows: typeof rowData = []
  for (let j = 0; j <= rows; j++) if (rowData[j].ok) validRows.push(rowData[j])
  const nRows = validRows.length
  if (nRows < 2) return { geometry: new THREE.BufferGeometry(), valid: false, halfWidth: 0.3, zMin: cutPos, zMax: cutPos }
  const newVerts: number[] = []
  const newUvs: number[] = []
  const newIdx: number[] = []
  for (let j = 0; j < nRows; j++) {
    const r = validRows[j]
    const u = maxExtent > 0 ? r.ext / maxExtent : 1
    newVerts.push(r.xL, r.y, cutPos + 0.0012, r.xR, r.y, cutPos + 0.0012)
    newUvs.push(-u, r.s, u, r.s)
    if (j > 0) {
      const a = (j - 1) * 2
      newIdx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3)
    }
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(newVerts, 3))
  g.setAttribute('uv', new THREE.Float32BufferAttribute(newUvs, 2))
  g.setIndex(newIdx)
  g.computeVertexNormals()
  return { geometry: g, valid: true, halfWidth: maxExtent, zMin: cutPos, zMax: cutPos }
}

/* ------------------------------------------------------------------ */
/* Inner flesh shell for melon                                         */
/* ------------------------------------------------------------------ */

export function buildInnerShell(shape: FruitShape, p: FruitParams): THREE.BufferGeometry {
  const inner = buildBodyGeometry(
    {
      ...shape,
      maxR: shape.maxR * 0.84,
      depthR: shape.depthR * 0.84,
      height: shape.height * 0.9,
      centerAt: (s) => new THREE.Vector3(0, (0.5 - clamp(s)) * shape.height * 0.9, 0),
      point: (s, a, rs = 1) => {
        const R = shape.radiusFactor(s) * shape.maxR * 0.84 * rs
        const y = (0.5 - clamp(s)) * shape.height * 0.9
        return new THREE.Vector3(R * Math.cos(a), y, R * shape.p.depthRatio * Math.sin(a))
      },
    },
    [],
    72,
    52,
    false,
  ).geometry
  return inner
}

export function disposeObject(obj: THREE.Object3D) {
  obj.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (mesh.geometry) mesh.geometry.dispose()
  })
}
