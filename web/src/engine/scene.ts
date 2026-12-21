import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import type { FruitParams } from './types'
import {
  buildBodyGeometry,
  buildCalyx,
  buildCavityMesh,
  buildCoreStrawberry,
  buildCutCap,
  buildFibers,
  buildInnerShell,
  buildSeedGeometry,
  buildStem,
  layoutSeeds,
  makeShape,
  type FruitShape,
} from './geometry'
import { calyxColor, createMaterials, type MaterialSet } from './materials'
import { mulberry32 } from './rng'

interface FruitParts {
  group: THREE.Group
  body?: THREE.Mesh
  innerFlesh?: THREE.Mesh
  core?: THREE.Mesh
  cavity?: THREE.Mesh
  seeds?: THREE.InstancedMesh
  fiberTubes?: THREE.Mesh
  fiberLines?: THREE.LineSegments
  calyx?: THREE.Mesh
  stem?: THREE.Mesh
  cap?: THREE.Mesh
  capValid: boolean
  shape: FruitShape
}

export class FruitStudio {
  renderer: THREE.WebGLRenderer
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  controls: OrbitControls
  private container: HTMLElement
  private materials: MaterialSet | null = null
  private parts: FruitParts | null = null
  private clipping = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)
  private floor: THREE.Mesh
  private shadowDisc: THREE.Mesh
  private raf = 0
  private params: FruitParams | null = null
  private renderListeners = new Set<() => void>()
  autoRotate = false

  constructor(container: HTMLElement) {
    this.container = container
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.setSize(container.clientWidth || 800, container.clientHeight || 600)
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 0.95
    this.renderer.localClippingEnabled = true
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    container.appendChild(this.renderer.domElement)
    this.renderer.domElement.style.display = 'block'
    this.renderer.domElement.style.width = '100%'
    this.renderer.domElement.style.height = '100%'

    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color('#0c0d12')
    // subtle radial backdrop plane
    const backdrop = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 24),
      new THREE.ShaderMaterial({
        depthWrite: false,
        uniforms: {},
        vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
        fragmentShader: `varying vec2 vUv;
          void main(){
            vec2 p = vUv - 0.5;
            float d = length(p * vec2(1.0, 1.35));
            vec3 c = mix(vec3(0.075, 0.085, 0.11), vec3(0.015, 0.018, 0.026), smoothstep(0.1, 0.75, d));
            gl_FragColor = vec4(c, 1.0);
          }`,
      }),
    )
    backdrop.position.set(0, 1.2, -6)
    this.scene.add(backdrop)

    this.camera = new THREE.PerspectiveCamera(34, (container.clientWidth || 800) / (container.clientHeight || 600), 0.1, 100)
    this.camera.position.set(0.55, 0.25, 6.4)
    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.target.set(0, 0.06, 0)
    this.controls.enableDamping = true
    this.controls.dampingFactor = 0.075
    this.controls.minDistance = 2.2
    this.controls.maxDistance = 14
    this.controls.maxPolarAngle = Math.PI * 0.86
    this.controls.update()

    const hemi = new THREE.HemisphereLight(0xbfd4ff, 0x2a1a14, 0.62)
    this.scene.add(hemi)
    const key = new THREE.DirectionalLight(0xfff0df, 2.55)
    key.position.set(-3.4, 4.6, 5.2)
    key.castShadow = true
    key.shadow.mapSize.set(2048, 2048)
    key.shadow.camera.near = 1
    key.shadow.camera.far = 18
    key.shadow.camera.left = -3.5
    key.shadow.camera.right = 3.5
    key.shadow.camera.top = 3.5
    key.shadow.camera.bottom = -3.5
    key.shadow.bias = -0.0008
    this.scene.add(key)
    const fill = new THREE.DirectionalLight(0xa9c8ff, 0.72)
    fill.position.set(4.2, 1.2, 3.4)
    this.scene.add(fill)
    const rim = new THREE.DirectionalLight(0xffc9a6, 1.55)
    rim.position.set(2.2, 2.8, -4.6)
    this.scene.add(rim)
    const rimLeft = new THREE.DirectionalLight(0x9fc4ff, 0.62)
    rimLeft.position.set(-3.8, 1.5, -3.2)
    this.scene.add(rimLeft)

    const floorGeo = new THREE.PlaneGeometry(40, 40)
    const floorMat = new THREE.MeshPhysicalMaterial({
      color: 0x07080b,
      roughness: 0.24,
      metalness: 0.45,
      clearcoat: 0.35,
      clearcoatRoughness: 0.16,
    })
    this.floor = new THREE.Mesh(floorGeo, floorMat)
    this.floor.rotation.x = -Math.PI / 2
    this.floor.position.y = -1.1
    this.floor.receiveShadow = true
    this.scene.add(this.floor)

    this.shadowDisc = new THREE.Mesh(
      new THREE.CircleGeometry(1, 48),
      new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.34, depthWrite: false }),
    )
    this.shadowDisc.rotation.x = -Math.PI / 2
    this.shadowDisc.position.y = -1.095
    this.shadowDisc.scale.set(1.05, 0.62, 1)
    this.scene.add(this.shadowDisc)

    const onResize = () => this.resize()
    window.addEventListener('resize', onResize)
    this.renderer.domElement.addEventListener('webglcontextlost', (e) => e.preventDefault())

    const animate = () => {
      this.raf = requestAnimationFrame(animate)
      if (this.autoRotate) {
        const g = this.parts?.group
        if (g) g.rotation.y += 0.0028
      }
      this.controls.update()
      this.renderer.render(this.scene, this.camera)
      this.renderListeners.forEach((fn) => fn())
    }
    animate()
  }

  onRender(fn: () => void) {
    this.renderListeners.add(fn)
    return () => this.renderListeners.delete(fn)
  }

  resize() {
    const w = this.container.clientWidth || 800
    const h = this.container.clientHeight || 600
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(w, h, false)
  }

  disposeParts() {
    if (this.parts) {
      this.scene.remove(this.parts.group)
      this.parts.group.traverse((o) => {
        const m = o as THREE.Mesh
        if (m.geometry) m.geometry.dispose()
        if (m.material) {
          const mats = Array.isArray(m.material) ? m.material : [m.material]
          mats.forEach((x) => x.dispose())
        }
      })
      this.parts = null
    }
    if (this.materials) {
      this.materials.all.forEach((m) => m.dispose())
      this.materials = null
    }
  }

  update(p: FruitParams) {
    this.params = p
    this.disposeParts()
    const mats = createMaterials(p)
    this.materials = mats
    const shape = makeShape(p)
    const isMelon = p.kind === 'watermelon'
    const group = new THREE.Group()
    const parts: FruitParts = { group, shape, capValid: false }

    const seeds = layoutSeeds(shape, p)
    const bodyRes = buildBodyGeometry(shape, seeds, isMelon ? 132 : 168, isMelon ? 96 : 116, true)
    const bodyMat = mats.skin
    const body = new THREE.Mesh(bodyRes.geometry, bodyMat)
    body.castShadow = true
    body.receiveShadow = false
    body.name = 'skin'
    group.add(body)
    parts.body = body

    if (isMelon) {
      const innerGeo = buildInnerShell(shape, p)
      const inner = new THREE.Mesh(innerGeo, mats.flesh)
      inner.name = 'flesh'
      group.add(inner)
      parts.innerFlesh = inner
    }

    // seeds
    const seedGeo = buildSeedGeometry(p.kind)
    const inst = new THREE.InstancedMesh(seedGeo, mats.seeds, Math.max(1, seeds.length))
    inst.castShadow = false
    inst.name = 'seeds'
    const dummy = new THREE.Object3D()
    const rng = mulberry32(p.seed * 1777 + 3)
    const up = new THREE.Vector3(0, 1, 0)
    const baseSize = isMelon ? 0.055 : 0.0305
    const color = new THREE.Color()
    for (let i = 0; i < seeds.length; i++) {
      const sd = seeds[i]
      const sc = baseSize * sd.size * p.seedSize
      if (p.kind === 'strawberry') {
        // achenes lie flat in the dimple: long axis follows the meridian, thin axis = normal
        const eps = 0.002
        const tangent = shape.point(Math.min(1, sd.s + eps), sd.angle).sub(shape.point(Math.max(0, sd.s - eps), sd.angle))
        if (tangent.lengthSq() < 1e-10) tangent.set(0, -1, 0)
        tangent.normalize()
        const zAxis = sd.normal.clone().normalize()
        const xAxis = new THREE.Vector3().crossVectors(tangent, zAxis)
        if (xAxis.lengthSq() < 1e-8) xAxis.set(1, 0, 0)
        xAxis.normalize()
        const yAxis = new THREE.Vector3().crossVectors(zAxis, xAxis).normalize()
        dummy.position.copy(sd.pos).addScaledVector(sd.normal, -0.002)
        dummy.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(xAxis, yAxis, zAxis))
      } else {
        dummy.position.copy(sd.pos)
        const q = new THREE.Quaternion().setFromUnitVectors(up, sd.normal)
        const twist = new THREE.Quaternion().setFromAxisAngle(up, rng() * Math.PI * 2)
        dummy.quaternion.copy(q).multiply(twist)
      }
      dummy.scale.set(sc, sc, sc)
      dummy.updateMatrix()
      inst.setMatrixAt(i, dummy.matrix)
      const tint = 0.82 + rng() * 0.34
      if (p.kind === 'strawberry') {
        color.setRGB(0.78 * tint, 0.5 * tint, 0.16 * tint)
      } else {
        const b = 0.03 + (1 - p.ripeness) * 0.22
        color.setRGB(b * tint, b * tint * 0.92, b * tint * 0.85)
      }
      inst.setColorAt(i, color)
    }
    inst.instanceMatrix.needsUpdate = true
    if (inst.instanceColor) inst.instanceColor.needsUpdate = true
    group.add(inst)
    parts.seeds = inst

    // core & cavity
    if (p.kind === 'strawberry') {
      const coreGeo = buildCoreStrawberry(shape, p)
      const core = new THREE.Mesh(coreGeo, mats.core)
      core.name = 'core'
      group.add(core)
      parts.core = core
      const cavity = new THREE.Mesh(buildCavityMesh(shape, p), mats.cavity)
      cavity.name = 'cavity'
      group.add(cavity)
      parts.cavity = cavity
    } else {
      const coreGeo = buildCoreStrawberry(shape, { ...p, coreSize: Math.max(0.08, p.coreSize * 0.32), cavitySize: p.cavitySize })
      const core = new THREE.Mesh(coreGeo, mats.core)
      core.name = 'core'
      group.add(core)
      parts.core = core
    }

    // vascular skeleton
    const fib = buildFibers(shape, p, seeds)
    const fiberTubes = new THREE.Mesh(fib.tubes, mats.fiber)
    fiberTubes.name = 'fibers'
    group.add(fiberTubes)
    parts.fiberTubes = fiberTubes
    const fiberLines = new THREE.LineSegments(fib.lines, mats.fiberLines)
    fiberLines.name = 'fiber-lines'
    group.add(fiberLines)
    parts.fiberLines = fiberLines

    // calyx + stem
    const calyxGeo = buildCalyx(shape, p)
    const calyx = new THREE.Mesh(calyxGeo, mats.calyx)
    calyx.castShadow = true
    calyx.name = 'calyx'
    group.add(calyx)
    parts.calyx = calyx
    const stem = new THREE.Mesh(buildStem(shape, p), mats.stem)
    stem.castShadow = true
    stem.name = 'stem'
    group.add(stem)
    parts.stem = stem

    // cut cap
    const capRes = buildCutCap(shape, p)
    if (capRes.valid) {
      const cap = new THREE.Mesh(capRes.geometry, mats.cap)
      cap.name = 'cut-cap'
      cap.renderOrder = 2
      group.add(cap)
      parts.cap = cap
      parts.capValid = true
    }

    this.parts = parts
    this.scene.add(group)

    // floor & contact shadow follow the fruit height
    const floorY = shape.yBottom - 0.004
    this.floor.position.y = floorY
    this.shadowDisc.position.y = floorY + 0.004
    this.shadowDisc.scale.set(shape.maxR * 1.25, shape.depthR * 1.1, 1)
    this.controls.target.y = 0.04

    this.applyState(p)
  }

  private applyState(p: FruitParams) {
    const parts = this.parts
    const mats = this.materials
    if (!parts || !mats) return
    const isCut = p.viewMode === 'cut' || p.viewMode === 'cells'
    const isXray = p.viewMode === 'xray'
    const isLayers = p.viewMode === 'layers'

    // clipping plane (keep the back part z <= cutPos)
    const cutZ = p.cutPos * parts.shape.depthR * 0.92
    this.clipping.normal.set(0, 0, -1)
    this.clipping.constant = cutZ

    const allMats = mats.all.filter((m) => m !== mats.shadow && m !== mats.cap)
    for (const m of allMats) {
      ;(m as any).clippingPlanes = isCut ? [this.clipping] : []
      m.needsUpdate = true
    }
    if (parts.cap) {
      parts.cap.visible = isCut
      parts.cap.material = mats.cap
    }

    // layer visibility
    const layer = p.layers
    if (parts.body) parts.body.visible = layer.skin
    if (parts.innerFlesh) parts.innerFlesh.visible = layer.flesh
    if (parts.seeds) parts.seeds.visible = layer.seeds
    if (parts.fiberTubes) parts.fiberTubes.visible = layer.fibers
    if (parts.fiberLines) parts.fiberLines.visible = layer.fibers
    if (parts.core) parts.core.visible = layer.core
    if (parts.cavity) parts.cavity.visible = layer.core
    if (parts.calyx) parts.calyx.visible = layer.calyx
    if (parts.stem) parts.stem.visible = layer.calyx

    // skin transparency modes
    if (isXray) {
      mats.skin.transparent = true
      mats.skin.opacity = 0.28
      mats.skin.depthWrite = false
      mats.skin.needsUpdate = true
      if (parts.innerFlesh) {
        mats.flesh.transparent = true
        mats.flesh.opacity = 0.22
        mats.flesh.depthWrite = false
        mats.flesh.needsUpdate = true
      }
      if (parts.body) parts.body.renderOrder = 3
    } else if (isLayers) {
      mats.skin.transparent = true
      mats.skin.opacity = 0.14
      mats.skin.depthWrite = false
      mats.skin.needsUpdate = true
      mats.flesh.transparent = true
      mats.flesh.opacity = 0.32
      mats.flesh.depthWrite = false
      mats.flesh.needsUpdate = true
    } else {
      mats.skin.transparent = false
      mats.skin.opacity = 1
      mats.skin.depthWrite = true
      mats.skin.needsUpdate = true
      mats.flesh.transparent = false
      mats.flesh.opacity = 1
      mats.flesh.depthWrite = true
      mats.flesh.needsUpdate = true
    }

    // cap shader uniforms
    const u = mats.cap.uniforms
    u.uKind.value = p.kind === 'watermelon' ? 1 : 0
    u.uRipeness.value = p.ripeness
    u.uCore.value = p.coreSize
    u.uCavity.value = p.cavitySize
    u.uRind.value = p.rindThickness
    const cellMap: Record<string, number> = { off: 0, shader: 1, cut: 2, closeup: 3 }
    u.uCell.value = p.viewMode === 'cells' ? 3 : cellMap[p.cellDetail] ?? 2
    u.uCutRatio.value = Math.abs(p.cutPos)
    u.uSeedCount.value = p.seedCount
    u.uSeedSize.value = p.seedSize

    // seed material color follows ripeness (vertex/instance colors may override but update base too)
    if (p.kind === 'strawberry') {
      mats.seeds.color.setRGB(0.78 - p.ripeness * 0.16, 0.48 - p.ripeness * 0.18, 0.14 - p.ripeness * 0.04)
    } else {
      mats.seeds.color.setRGB(0.07 + (1 - p.ripeness) * 0.45, 0.055 + (1 - p.ripeness) * 0.42, 0.04 + (1 - p.ripeness) * 0.3)
    }
    mats.calyx.color.copy(calyxColor(p.ripeness))
  }

  getStats() {
    let vertices = 0
    let triangles = 0
    this.parts?.group.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (mesh.isMesh && mesh.geometry) {
        const g = mesh.geometry
        const pos = g.getAttribute('position')
        const inst = mesh as THREE.InstancedMesh
        const mult = inst.isInstancedMesh ? inst.count : 1
        if (pos) vertices += pos.count * mult
        if (g.index) triangles += (g.index.count / 3) * mult
        else if (pos) triangles += (pos.count / 3) * mult
      }
    })
    return { vertices, triangles: Math.round(triangles) }
  }

  resetCamera(mode?: string) {
    this.camera.position.set(0.55, 0.25, 6.4)
    this.controls.target.set(0, 0.06, 0)
    if (mode === 'cut' || mode === 'cells') {
      this.camera.position.set(0.25, 0.22, 5.6)
    }
    this.controls.update()
  }

  exportPNG(): string {
    this.renderer.render(this.scene, this.camera)
    return this.renderer.domElement.toDataURL('image/png')
  }

  exportGLB(): Promise<Blob> {
    return new Promise((resolve, reject) => {
      const exporter = new GLTFExporter()
      const root = this.parts?.group
      if (!root) return reject(new Error('Нет геометрии для экспорта'))
      exporter.parse(
        root,
        (result) => {
          if (result instanceof ArrayBuffer) resolve(new Blob([result], { type: 'model/gltf-binary' }))
          else reject(new Error('Неожиданный формат GLB'))
        },
        (err) => reject(err),
        { binary: true },
      )
    })
  }

  dispose() {
    cancelAnimationFrame(this.raf)
    this.disposeParts()
    this.controls.dispose()
    this.renderer.dispose()
    this.renderer.domElement.remove()
  }
}
