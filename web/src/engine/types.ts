export type FruitKind = 'strawberry' | 'watermelon'
export type ViewMode = 'whole' | 'cut' | 'xray' | 'layers' | 'cells' | 'graph'
export type CellDetail = 'off' | 'shader' | 'cut' | 'closeup'
export type GraphMode = 'balanced' | 'deep'

export interface FruitParams {
  kind: FruitKind
  seed: number
  height: number
  width: number
  depthRatio: number
  shoulder: number
  taper: number
  asymmetry: number
  bendX: number
  bendY: number
  ribs: number
  ripeness: number
  seedCount: number
  seedSize: number
  dimpleDepth: number
  dimpleRadius: number
  calyxSize: number
  calyxLeaves: number
  fiberDensity: number
  fiberSpread: number
  coreSize: number
  cavitySize: number
  rindThickness: number
  stripeWidth: number
  stripeCount: number
  variation: number
  viewMode: ViewMode
  cellDetail: CellDetail
  graphMode: GraphMode
  cutPos: number // -1..1 relative to half depth
  layers: {
    skin: boolean
    flesh: boolean
    seeds: boolean
    fibers: boolean
    core: boolean
    calyx: boolean
  }
  backend?: string
}

export const STRAWBERRY_DEFAULTS: FruitParams = {
  kind: 'strawberry',
  seed: 1337,
  height: 2.15,
  width: 1.78,
  depthRatio: 0.92,
  shoulder: 0.62,
  taper: 0.55,
  asymmetry: 0.025,
  bendX: 0.04,
  bendY: 0.0,
  ribs: 0.15,
  ripeness: 0.88,
  seedCount: 480,
  seedSize: 1.0,
  dimpleDepth: 0.024,
  dimpleRadius: 0.062,
  calyxSize: 1.0,
  calyxLeaves: 8,
  fiberDensity: 0.62,
  fiberSpread: 0.55,
  coreSize: 0.22,
  cavitySize: 0.55,
  rindThickness: 0.12,
  stripeWidth: 0.42,
  stripeCount: 8,
  variation: 0,
  viewMode: 'whole',
  cellDetail: 'cut',
  graphMode: 'balanced',
  cutPos: 0,
  layers: { skin: true, flesh: true, seeds: true, fibers: true, core: true, calyx: true },
}

export const WATERMELON_DEFAULTS: FruitParams = {
  ...STRAWBERRY_DEFAULTS,
  kind: 'watermelon',
  seed: 4242,
  height: 2.15,
  width: 1.72,
  depthRatio: 0.98,
  shoulder: 0.62,
  taper: 0.18,
  asymmetry: 0.012,
  bendX: 0,
  bendY: 0,
  ribs: 0.25,
  ripeness: 0.82,
  seedCount: 180,
  seedSize: 0.95,
  dimpleDepth: 0,
  dimpleRadius: 0.05,
  calyxSize: 0.55,
  calyxLeaves: 3,
  fiberDensity: 0.55,
  fiberSpread: 0.5,
  coreSize: 0.22,
  cavitySize: 0.3,
  rindThickness: 0.13,
  stripeWidth: 0.46,
  stripeCount: 7,
}

export const PRESETS: Record<string, { label: string; kind: FruitKind; overrides: Partial<FruitParams> }> = {
  classic: { label: 'Классическая', kind: 'strawberry', overrides: { ripeness: 0.9, seed: 1337 } },
  green: { label: 'Зелёная', kind: 'strawberry', overrides: { ripeness: 0.22, seed: 712 } },
  overripe: { label: 'Переспелая', kind: 'strawberry', overrides: { ripeness: 1.0, seed: 901, taper: 0.68, shoulder: 0.52 } },
  giant: { label: 'Крупная', kind: 'strawberry', overrides: { height: 2.5, width: 2.05, seed: 349, seedCount: 560 } },
  elongated: { label: 'Удлинённая', kind: 'strawberry', overrides: { height: 2.45, width: 1.6, taper: 0.72, seed: 220 } },
  watermelonClassic: { label: 'Классический', kind: 'watermelon', overrides: { ripeness: 0.86, seed: 4242 } },
  watermelonEarly: { label: 'Ранний', kind: 'watermelon', overrides: { ripeness: 0.42, seed: 551, stripeCount: 6 } },
  watermelonOverripe: { label: 'Переспелый', kind: 'watermelon', overrides: { ripeness: 1.0, seed: 882, rindThickness: 0.09 } },
  watermelonSeedless: { label: 'Бессемянный', kind: 'watermelon', overrides: { ripeness: 0.88, seedCount: 20, seed: 777 } },
}

export function defaultFor(kind: FruitKind): FruitParams {
  const base = kind === 'watermelon' ? WATERMELON_DEFAULTS : STRAWBERRY_DEFAULTS
  return { ...base, layers: { ...base.layers } }
}

export function randomizeParams(p: FruitParams): FruitParams {
  const r = (min: number, max: number) => min + Math.random() * (max - min)
  const ri = (min: number, max: number) => Math.floor(r(min, max + 1))
  const next: FruitParams = { ...p, layers: { ...p.layers } }
  next.seed = ri(1, 99999)
  next.height = +r(1.85, 2.55).toFixed(2)
  next.width = +r(1.5, 2.05).toFixed(2)
  next.shoulder = +r(0.32, 0.86).toFixed(2)
  next.taper = +r(0.25, p.kind === 'watermelon' ? 0.32 : 0.78).toFixed(2)
  next.asymmetry = +r(0.008, 0.06).toFixed(3)
  next.bendX = +r(-0.1, 0.1).toFixed(3)
  next.bendY = +r(-0.04, 0.05).toFixed(3)
  next.ribs = +r(0.0, 0.55).toFixed(2)
  next.ripeness = +r(0.55, 1.0).toFixed(2)
  next.seedCount = p.kind === 'watermelon' ? ri(90, 240) : ri(380, 570)
  next.seedSize = +r(0.85, 1.15).toFixed(2)
  next.dimpleDepth = +r(0.016, 0.032).toFixed(3)
  next.dimpleRadius = +r(0.052, 0.072).toFixed(3)
  next.fiberDensity = +r(0.4, 0.9).toFixed(2)
  next.fiberSpread = +r(0.35, 0.8).toFixed(2)
  next.coreSize = +r(0.16, 0.3).toFixed(2)
  next.cavitySize = +r(0.3, 0.75).toFixed(2)
  next.calyxSize = +r(0.8, 1.2).toFixed(2)
  next.calyxLeaves = p.kind === 'watermelon' ? ri(2, 4) : ri(6, 11)
  next.stripeWidth = +r(0.3, 0.58).toFixed(2)
  next.stripeCount = ri(5, 10)
  next.rindThickness = +r(0.09, 0.18).toFixed(2)
  next.variation = (next.variation ?? 0) + 1
  return next
}

export function encodeParams(p: FruitParams): string {
  const json = JSON.stringify(p)
  const bytes = new TextEncoder().encode(json)
  let bin = ''
  bytes.forEach((b) => (bin += String.fromCharCode(b)))
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export function decodeParams(s: string): FruitParams | null {
  try {
    let b64 = s.replace(/-/g, '+').replace(/_/g, '/')
    while (b64.length % 4) b64 += '='
    const bin = atob(b64)
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0))
    const obj = JSON.parse(new TextDecoder().decode(bytes))
    const base = defaultFor(obj.kind === 'watermelon' ? 'watermelon' : 'strawberry')
    return { ...base, ...obj, layers: { ...base.layers, ...(obj.layers || {}) } }
  } catch {
    return null
  }
}
