import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { FruitStudio } from './engine/scene'
import { buildFruitGraph, type FruitGraph } from './engine/nodes'
import {
  decodeParams,
  defaultFor,
  encodeParams,
  PRESETS,
  randomizeParams,
  type CellDetail,
  type FruitKind,
  type FruitParams,
  type GraphMode,
  type ViewMode,
} from './engine/types'
import {
  clearAuth,
  fetchUser,
  getStoredToken,
  getStoredUser,
  GITHUB_CLIENT_ID,
  listGists,
  loadGist,
  pollDeviceToken,
  saveGist,
  startDeviceFlow,
  storeAuth,
  type DeviceFlow,
  type GhGist,
  type GhUser,
} from './lib/github'

const MODES: Array<{ id: ViewMode; label: string; hint: string }> = [
  { id: 'whole', label: 'Целый', hint: 'Живая ягода целиком' },
  { id: 'cut', label: 'Разрез', hint: 'Плоскость разреза и анатомия' },
  { id: 'xray', label: 'Рентген', hint: 'Волокна и внутренние слои' },
  { id: 'layers', label: 'Слои', hint: 'Изоляция анатомических слоёв' },
  { id: 'cells', label: 'Клетки', hint: 'Клеточный LOD на разрезе' },
  { id: 'graph', label: 'Граф', hint: 'Процедурный граф нод' },
]

const STAGE_LABELS: Array<[number, string]> = [
  [0.25, 'незрелая'],
  [0.5, 'зелёная'],
  [0.75, 'спелая'],
  [0.93, 'полностью спелая'],
  [1.01, 'переспелая'],
]

function stageLabel(r: number) {
  for (const [t, l] of STAGE_LABELS) if (r < t) return l
  return 'переспелая'
}

function initialParams(): FruitParams {
  const hash = window.location.hash
  if (hash.startsWith('#p=')) {
    const decoded = decodeParams(hash.slice(3))
    if (decoded) return decoded
  }
  const stored = localStorage.getItem('slc_last_params')
  if (stored) {
    try {
      const obj = JSON.parse(stored)
      const base = defaultFor(obj.kind === 'watermelon' ? 'watermelon' : 'strawberry')
      return { ...base, ...obj, layers: { ...base.layers, ...(obj.layers || {}) } }
    } catch {}
  }
  return defaultFor('strawberry')
}

function downloadBlob(blob: Blob, name: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}

function downloadDataUrl(url: string, name: string) {
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
}

function Range({
  label,
  value,
  min,
  max,
  step,
  onChange,
  format,
}: {
  label: string
  value: number
  min: number
  max: number
  step: number
  onChange: (v: number) => void
  format?: (v: number) => string
}) {
  const pct = ((value - min) / (max - min)) * 100
  return (
    <label className="range-row">
      <div className="range-head">
        <span>{label}</span>
        <b>{format ? format(value) : Number.isInteger(step) ? value : value.toFixed(step < 0.01 ? 3 : 2)}</b>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        style={{ ['--pct' as any]: `${pct}%` }}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
    </label>
  )
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button type="button" className={`toggle ${checked ? 'on' : ''}`} onClick={() => onChange(!checked)}>
      <span className="toggle-dot" />
      {label}
    </button>
  )
}

function GraphPanel({ graph }: { graph: FruitGraph }) {
  const groups = Object.entries(graph.groups).sort((a, b) => b[1] - a[1])
  const max = Math.max(...groups.map((g) => g[1]), 1)
  const colors = ['#ff6b5e', '#ffb454', '#9ad86b', '#67c7ff', '#c79bff', '#ff8fb8', '#7be0c3', '#d6d6d6', '#f4d35e']
  return (
    <div className="graph-panel">
      <div className="graph-head">
        <div>
          <div className="eyebrow">PROCEDURAL GEOMETRY GRAPH</div>
          <h3>{graph.deep ? 'Deep graph · 1000+ нод' : 'Balanced graph'}</h3>
        </div>
        <div className="graph-big">
          <b>{graph.nodes.length}</b>
          <span>нод</span>
          <b>{graph.edges.length}</b>
          <span>связей</span>
        </div>
      </div>
      <svg viewBox="0 0 560 150" className="graph-svg" aria-label="Схема процедурного графа">
        <defs>
          <linearGradient id="gl" x1="0" x2="1">
            <stop offset="0" stopColor="#ff6558" />
            <stop offset="1" stopColor="#ffc47d" />
          </linearGradient>
        </defs>
        {groups.slice(0, 9).map(([name, count], i) => {
          const x = 28 + i * 62
          const h = 24 + (count / max) * 90
          return (
            <g key={name}>
              {i < 8 && <line x1={x + 12} y1={70} x2={x + 62} y2={70} stroke="rgba(255,255,255,.14)" strokeWidth="1" />}
              <rect x={x} y={140 - h} width="22" height={h} rx="6" fill={colors[i % colors.length]} opacity="0.85" />
              <text x={x + 11} y={148} textAnchor="middle" fontSize="7" fill="rgba(255,255,255,.55)">
                {name.slice(0, 7)}
              </text>
              <text x={x + 11} y={134 - h} textAnchor="middle" fontSize="9" fill="#fff" fontWeight="600">
                {count}
              </text>
            </g>
          )
        })}
      </svg>
      <div className="graph-groups">
        {groups.map(([name, count]) => (
          <div key={name} className="graph-chip">
            <span>{name}</span>
            <b>{count}</b>
          </div>
        ))}
      </div>
      <p className="graph-note">
        {graph.deep
          ? 'Каждая семянка, ветвь волокна и клеточный кластер раскрываются в отдельные связанные ноды. Генерация занимает чуть больше времени, зато граф полностью раскрыт.'
          : 'Компактный граф подсистем: быстро реагирует на параметры. Включите Deep graph в разделе «Срез и LOD», чтобы раскрыть тысячи нод.'}
      </p>
    </div>
  )
}

function GithubModal({
  open,
  onClose,
  user,
  token,
  params,
  onLogin,
  onLogout,
  onLoadProject,
  toast,
}: {
  open: boolean
  onClose: () => void
  user: GhUser | null
  token: string | null
  params: FruitParams
  onLogin: (token: string, user: GhUser) => void
  onLogout: () => void
  onLoadProject: (p: FruitParams) => void
  toast: (msg: string) => void
}) {
  const [device, setDevice] = useState<DeviceFlow | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [pat, setPat] = useState('')
  const [showPat, setShowPat] = useState(!GITHUB_CLIENT_ID)
  const [gists, setGists] = useState<GhGist[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const refreshGists = useCallback(async (tok: string) => {
    try {
      const list = await listGists(tok)
      setGists(list)
    } catch (e: any) {
      toast(e.message || 'Ошибка загрузки проектов')
    }
  }, [toast])

  useEffect(() => {
    if (open && token) refreshGists(token)
  }, [open, token, refreshGists])

  useEffect(() => () => abortRef.current?.abort(), [])

  if (!open) return null

  const startDevice = async () => {
    setError('')
    setBusy(true)
    try {
      const d = await startDeviceFlow(GITHUB_CLIENT_ID)
      setDevice(d)
      window.open(d.verification_uri, '_blank', 'noopener')
      abortRef.current = new AbortController()
      const tok = await pollDeviceToken(GITHUB_CLIENT_ID, d.device_code, d.interval, abortRef.current.signal)
      const u = await fetchUser(tok)
      storeAuth(tok, u)
      onLogin(tok, u)
      setDevice(null)
      toast(`Вход выполнен: @${u.login}`)
    } catch (e: any) {
      setError(e.message || 'Ошибка входа')
    } finally {
      setBusy(false)
    }
  }

  const loginPat = async () => {
    setError('')
    if (!pat.trim()) return
    setBusy(true)
    try {
      const u = await fetchUser(pat.trim())
      storeAuth(pat.trim(), u)
      onLogin(pat.trim(), u)
      setPat('')
      toast(`Вход выполнен: @${u.login}`)
    } catch (e: any) {
      setError(e.message || 'Токен не подошёл')
    } finally {
      setBusy(false)
    }
  }

  const content = JSON.stringify({ version: 1, app: 'strawberry-like-claude', params }, null, 2)

  const saveProject = async (forceNew = false) => {
    if (!token) return
    try {
      setBusy(true)
      const desc = `Fruit Studio · ${params.kind === 'watermelon' ? 'Арбуз' : 'Клубника'} · seed ${params.seed}`
      const g = await saveGist(token, content, desc, !forceNew && selected ? selected : undefined)
      setSelected(g.id)
      toast('Проект сохранён в GitHub Gist')
      await refreshGists(token)
    } catch (e: any) {
      toast(e.message || 'Не удалось сохранить')
    } finally {
      setBusy(false)
    }
  }

  const openProject = async (id: string) => {
    if (!token) return
    try {
      const raw = await loadGist(token, id)
      const obj = JSON.parse(raw)
      const pr = obj.params || obj
      const base = defaultFor(pr.kind === 'watermelon' ? 'watermelon' : 'strawberry')
      onLoadProject({ ...base, ...pr, layers: { ...base.layers, ...(pr.layers || {}) } })
      setSelected(id)
      toast('Проект загружен')
      onClose()
    } catch (e: any) {
      toast(e.message || 'Не удалось открыть проект')
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div>
            <div className="eyebrow">GITHUB · ПРОЕКТЫ</div>
            <h2>Аккаунт и сохранение</h2>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Закрыть">
            ✕
          </button>
        </div>

        {!user || !token ? (
          <div className="auth-box">
            <p className="muted">
              Войдите через GitHub, чтобы сохранять проекты в приватные Gist и открывать их с любого устройства. Без входа параметры хранятся в браузере и в ссылке.
            </p>
            {GITHUB_CLIENT_ID && (
              <button className="btn primary wide" disabled={busy} onClick={startDevice}>
                {busy ? 'Ожидаем подтверждение…' : 'Войти через GitHub'}
              </button>
            )}
            {device && (
              <div className="device-box">
                <div>Откройте <a href={device.verification_uri} target="_blank" rel="noreferrer">{device.verification_uri}</a> и введите код:</div>
                <div className="device-code">{device.user_code}</div>
                <div className="muted small">Ожидаем подтверждения в GitHub…</div>
              </div>
            )}
            <button className="link-btn" onClick={() => setShowPat((v) => !v)}>
              {showPat ? 'Скрыть вход по токену' : 'Войти с помощью Personal Access Token'}
            </button>
            {showPat && (
              <div className="pat-row">
                <input
                  type="password"
                  placeholder="ghp_… или github_pat_…"
                  value={pat}
                  onChange={(e) => setPat(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && loginPat()}
                />
                <button className="btn" disabled={busy} onClick={loginPat}>
                  Войти
                </button>
              </div>
            )}
            <p className="muted small">
              Нужен токен с правами <code>gist</code> и <code>read:user</code>. Токен хранится только в вашем браузере.
            </p>
            {error && <div className="error">{error}</div>}
          </div>
        ) : (
          <div className="account-box">
            <div className="user-row">
              {user.avatar_url && <img src={user.avatar_url} alt="" />}
              <div>
                <b>{user.name || user.login}</b>
                <div className="muted small">@{user.login}</div>
              </div>
              <button
                className="btn ghost small"
                onClick={() => {
                  clearAuth()
                  onLogout()
                }}
              >
                Выйти
              </button>
            </div>
            <div className="row gap">
              <button className="btn primary" disabled={busy} onClick={() => saveProject(false)}>
                {selected ? 'Перезаписать проект' : 'Сохранить в GitHub'}
              </button>
              <button className="btn" disabled={busy} onClick={() => saveProject(true)}>
                Сохранить как новый
              </button>
            </div>
            <div className="gist-list">
              <div className="section-title">Мои проекты</div>
              {gists.length === 0 && <div className="muted small">Пока нет сохранённых проектов с файлом fruit-project.json.</div>}
              {gists.map((g) => (
                <div key={g.id} className={`gist-row ${selected === g.id ? 'active' : ''}`}>
                  <div>
                    <div className="gist-title">{g.description || 'Без названия'}</div>
                    <div className="muted small">{new Date(g.updated_at).toLocaleString()}</div>
                  </div>
                  <div className="row gap">
                    <button className="btn ghost small" onClick={() => openProject(g.id)}>
                      Открыть
                    </button>
                    <a className="btn ghost small" href={g.html_url} target="_blank" rel="noreferrer">
                      Gist ↗
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export default function App() {
  const viewportRef = useRef<HTMLDivElement>(null)
  const studioRef = useRef<FruitStudio | null>(null)
  const [params, setParams] = useState<FruitParams>(initialParams)
  const [graph, setGraph] = useState<FruitGraph>(() => buildFruitGraph(initialParams()))
  const [stats, setStats] = useState({ ms: 0, verts: 0, tris: 0 })
  const [tab, setTab] = useState<'shape' | 'anatomy' | 'cut' | 'project'>('shape')
  const [toastMsg, setToastMsg] = useState<string | null>(null)
  const toastTimer = useRef<number | null>(null)
  const [ghUser, setGhUser] = useState<GhUser | null>(() => getStoredUser())
  const [ghToken, setGhToken] = useState<string | null>(() => getStoredToken())
  const [showAuth, setShowAuth] = useState(false)
  const [backend, setBackend] = useState(false)
  const [backendBusy, setBackendBusy] = useState(false)
  const [panelOpen, setPanelOpen] = useState(true)
  const [webglError, setWebglError] = useState<string | null>(null)

  const toast = useCallback((msg: string) => {
    setToastMsg(msg)
    if (toastTimer.current) window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToastMsg(null), 3200)
  }, [])

  useEffect(() => {
    if (!viewportRef.current) return
    let studio: FruitStudio | null = null
    let ro: ResizeObserver | null = null
    try {
      studio = new FruitStudio(viewportRef.current)
      studioRef.current = studio
      setWebglError(null)
      ro = new ResizeObserver(() => studio?.resize())
      ro.observe(viewportRef.current)
    } catch (e: any) {
      setWebglError(e?.message || 'WebGL недоступен в этом браузере')
    }
    return () => {
      ro?.disconnect()
      studio?.dispose()
      studioRef.current = null
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      const studio = studioRef.current
      if (!studio) return
      const t0 = performance.now()
      studio.update(params)
      const ms = performance.now() - t0
      const g = buildFruitGraph(params)
      setGraph(g)
      const s = studio.getStats()
      setStats({ ms, verts: s.vertices, tris: s.triangles })
      try {
        localStorage.setItem('slc_last_params', JSON.stringify(params))
      } catch {}
      try {
        history.replaceState(null, '', '#p=' + encodeParams(params))
      } catch {}
    }, 30)
    return () => window.clearTimeout(id)
  }, [params])

  useEffect(() => {
    const ctl = new AbortController()
    const timer = window.setTimeout(() => ctl.abort(), 1500)
    fetch('http://127.0.0.1:8787/health', { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(() => setBackend(true))
      .catch(() => setBackend(false))
      .finally(() => window.clearTimeout(timer))
    return () => {
      window.clearTimeout(timer)
      ctl.abort()
    }
  }, [])

  const patch = (p: Partial<FruitParams>) => setParams((prev) => ({ ...prev, ...p }))
  const patchLayers = (l: Partial<FruitParams['layers']>) => setParams((prev) => ({ ...prev, layers: { ...prev.layers, ...l } }))

  const setKind = (kind: FruitKind) => {
    const base = defaultFor(kind)
    base.viewMode = params.viewMode
    base.cellDetail = params.cellDetail
    base.graphMode = params.graphMode
    base.cutPos = params.cutPos
    base.layers = { ...params.layers }
    setParams(base)
  }

  const applyPreset = (key: string) => {
    const pr = PRESETS[key]
    if (!pr) return
    const base = defaultFor(pr.kind)
    const merged = { ...base, ...pr.overrides, layers: { ...base.layers } } as FruitParams
    merged.viewMode = params.viewMode
    merged.graphMode = params.graphMode
    merged.cellDetail = params.cellDetail
    setParams(merged)
  }

  const setMode = (mode: ViewMode) => {
    patch({ viewMode: mode })
    if (mode === 'cut' || mode === 'cells') {
      setTimeout(() => studioRef.current?.resetCamera(mode), 40)
    }
  }

  const exportPNG = () => {
    const url = studioRef.current?.exportPNG()
    if (!url) return
    downloadDataUrl(url, `${params.kind}-${params.seed}.png`)
    toast('PNG сохранён')
  }

  const exportGLB = async () => {
    try {
      const blob = await studioRef.current?.exportGLB()
      if (!blob) return
      downloadBlob(blob, `${params.kind}-${params.seed}.glb`)
      toast('GLB сохранён')
    } catch (e: any) {
      toast('GLB: ' + (e.message || 'ошибка экспорта'))
    }
  }

  const exportJSON = () => {
    downloadBlob(new Blob([JSON.stringify(params, null, 2)], { type: 'application/json' }), `${params.kind}-${params.seed}.json`)
    toast('JSON сохранён')
  }

  const shareLink = async () => {
    const url = `${location.origin}${location.pathname}#p=${encodeParams(params)}`
    try {
      await navigator.clipboard.writeText(url)
      toast('Ссылка скопирована')
    } catch {
      window.prompt('Скопируйте ссылку', url)
    }
  }

  const cyclesRender = async () => {
    try {
      setBackendBusy(true)
      const res = await fetch('http://127.0.0.1:8787/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ params }),
      })
      if (!res.ok) throw new Error(`${res.status}`)
      const data = await res.json()
      if (data.image_base64) {
        downloadDataUrl(`data:image/png;base64,${data.image_base64}`, `${params.kind}-${params.seed}-cycles.png`)
        toast('Cycles-рендер готов')
      } else if (data.blend_url) {
        window.open(data.blend_url, '_blank')
      } else {
        toast('Готово')
      }
    } catch (e: any) {
      toast('Blender-бэкенд: ' + (e.message || 'недоступен'))
    } finally {
      setBackendBusy(false)
    }
  }

  const copyPresetLink = (key: string) => {
    const pr = PRESETS[key]
    const base = defaultFor(pr.kind)
    const merged = { ...base, ...pr.overrides, layers: { ...base.layers } } as FruitParams
    merged.viewMode = params.viewMode
    const url = `${location.origin}${location.pathname}#p=${encodeParams(merged)}`
    navigator.clipboard.writeText(url).then(
      () => toast(`Ссылка на пресет «${pr.label}» скопирована`),
      () => window.prompt('Ссылка', url),
    )
  }

  const presetsForKind = useMemo(
    () => Object.entries(PRESETS).filter(([, v]) => v.kind === params.kind),
    [params.kind],
  )

  const activeMode = params.viewMode
  const isCut = activeMode === 'cut' || activeMode === 'cells'
  const isMelon = params.kind === 'watermelon'

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <svg viewBox="0 0 32 32" width="26" height="26">
              <path fill="#ff5b4f" d="M16 29C7 26 3.5 17 5.5 11 7.4 5.6 12.5 7 16 9.4 19.5 7 24.6 5.6 26.5 11 28.5 17 25 26 16 29Z" />
              <path fill="#8bd47c" d="M16 10c-3.5-4.5-8-4-10-2 3 .5 5 2 6.5 4.5-3.5-1-6.5 0-8 2 3-.5 5.5 0 8 1.5-2.5 1-4 2.5-4.5 4.5 2.5-2 5-2.5 8-2.5s5.5.5 8 2.5c-.5-2-2-3.5-4.5-4.5 2.5-1.5 5-2 8-1.5-1.5-2-4.5-3-8-2 1.5-2.5 3.5-4 6.5-4.5-2-2-6.5-2.5-10 2Z" />
            </svg>
          </div>
          <div className="brand-text">
            <b>Клубника как у Claude</b>
            <span>procedural fruit anatomy studio</span>
          </div>
        </div>

        <nav className="mode-tabs" aria-label="Режим просмотра">
          {MODES.map((m) => (
            <button key={m.id} className={activeMode === m.id ? 'active' : ''} onClick={() => setMode(m.id)} title={m.hint}>
              {m.label}
            </button>
          ))}
        </nav>

        <div className="top-actions">
          <button className="btn ghost compact" onClick={exportPNG} title="Скачать PNG">
            PNG
          </button>
          <button className="btn ghost compact" onClick={exportGLB} title="Экспорт GLB">
            GLB
          </button>
          <button className="btn ghost compact" onClick={exportJSON} title="Скачать JSON-пресет">
            JSON
          </button>
          <button className="btn accent compact" onClick={() => setShowAuth(true)}>
            {ghUser ? `@${ghUser.login}` : 'Войти'}
          </button>
        </div>
      </header>

      <main className="workspace">
        <aside className={`panel ${panelOpen ? '' : 'collapsed'}`}>
          <div className="panel-top">
            <div className="fruit-switch">
              <button className={!isMelon ? 'active' : ''} onClick={() => setKind('strawberry')}>
                🍓 Клубника
              </button>
              <button className={isMelon ? 'active' : ''} onClick={() => setKind('watermelon')}>
                🍉 Арбуз
              </button>
            </div>
            <button className="panel-toggle icon-btn" onClick={() => setPanelOpen((v) => !v)} title="Свернуть панель">
              {panelOpen ? '‹' : '›'}
            </button>
          </div>

          {panelOpen && (
            <>
              <div className="preset-row">
                {presetsForKind.map(([key, pr]) => (
                  <button key={key} className="preset-chip" onClick={() => applyPreset(key)} onContextMenu={(e) => { e.preventDefault(); copyPresetLink(key) }} title="Применить пресет (ПКМ — скопировать ссылку)">
                    {pr.label}
                  </button>
                ))}
              </div>

              <div className="panel-tabs">
                <button className={tab === 'shape' ? 'active' : ''} onClick={() => setTab('shape')}>Форма</button>
                <button className={tab === 'anatomy' ? 'active' : ''} onClick={() => setTab('anatomy')}>Анатомия</button>
                <button className={tab === 'cut' ? 'active' : ''} onClick={() => setTab('cut')}>Срез и LOD</button>
                <button className={tab === 'project' ? 'active' : ''} onClick={() => setTab('project')}>Проект</button>
              </div>

              <div className="panel-body">
                {tab === 'shape' && (
                  <>
                    <div className="section-title">Макроформа</div>
                    <Range label="Созревание" value={params.ripeness} min={0.05} max={1} step={0.01} onChange={(v) => patch({ ripeness: v })} format={(v) => `${Math.round(v * 100)}% · ${stageLabel(v)}`} />
                    <Range label="Высота" value={params.height} min={1.7} max={2.8} step={0.01} onChange={(v) => patch({ height: v })} />
                    <Range label="Ширина" value={params.width} min={1.25} max={2.3} step={0.01} onChange={(v) => patch({ width: v })} />
                    <Range label="Глубина" value={params.depthRatio} min={0.78} max={1.08} step={0.01} onChange={(v) => patch({ depthRatio: v })} />
                    <Range label="Плечики" value={params.shoulder} min={0.15} max={0.95} step={0.01} onChange={(v) => patch({ shoulder: v })} />
                    <Range label="Конусность" value={params.taper} min={0.05} max={isMelon ? 0.4 : 0.9} step={0.01} onChange={(v) => patch({ taper: v })} />
                    <Range label="Асимметрия" value={params.asymmetry} min={0} max={0.08} step={0.001} onChange={(v) => patch({ asymmetry: v })} />
                    <Range label="Изгиб X" value={params.bendX} min={-0.16} max={0.16} step={0.005} onChange={(v) => patch({ bendX: v })} />
                    <Range label="Изгиб Z" value={params.bendY} min={-0.12} max={0.12} step={0.005} onChange={(v) => patch({ bendY: v })} />
                    <Range label="Рёбра" value={params.ribs} min={0} max={1} step={0.01} onChange={(v) => patch({ ribs: v })} />
                    <div className="seed-row">
                      <div>
                        <div className="section-title inline">Вариация</div>
                        <div className="muted small">seed {params.seed} · вариант {params.variation}</div>
                      </div>
                      <button className="btn primary" onClick={() => setParams((prev) => randomizeParams(prev))}>
                        🎲 Другая ягода
                      </button>
                    </div>
                  </>
                )}

                {tab === 'anatomy' && (
                  <>
                    {isMelon ? (
                      <>
                        <div className="section-title">Корка и мякоть арбуза</div>
                        <Range label="Толщина корки" value={params.rindThickness} min={0.06} max={0.24} step={0.005} onChange={(v) => patch({ rindThickness: v })} />
                        <Range label="Число полос" value={params.stripeCount} min={4} max={14} step={1} onChange={(v) => patch({ stripeCount: v })} />
                        <Range label="Ширина полос" value={params.stripeWidth} min={0.15} max={0.7} step={0.01} onChange={(v) => patch({ stripeWidth: v })} />
                        <Range label="Семян" value={params.seedCount} min={0} max={320} step={5} onChange={(v) => patch({ seedCount: v })} />
                        <Range label="Размер семян" value={params.seedSize} min={0.7} max={1.3} step={0.01} onChange={(v) => patch({ seedSize: v })} />
                      </>
                    ) : (
                      <>
                        <div className="section-title">Кожица и семена</div>
                        <Range label="Семян" value={params.seedCount} min={200} max={700} step={5} onChange={(v) => patch({ seedCount: v })} />
                        <Range label="Размер семян" value={params.seedSize} min={0.7} max={1.3} step={0.01} onChange={(v) => patch({ seedSize: v })} />
                        <Range label="Глубина впадин" value={params.dimpleDepth} min={0} max={0.045} step={0.001} onChange={(v) => patch({ dimpleDepth: v })} />
                        <Range label="Радиус впадин" value={params.dimpleRadius} min={0.035} max={0.085} step={0.001} onChange={(v) => patch({ dimpleRadius: v })} />
                        <Range label="Сердцевина" value={params.coreSize} min={0.1} max={0.42} step={0.005} onChange={(v) => patch({ coreSize: v })} />
                        <Range label="Полость" value={params.cavitySize} min={0} max={1} step={0.01} onChange={(v) => patch({ cavitySize: v })} />
                      </>
                    )}
                    <div className="section-title">Сосудистый скелет</div>
                    <Range label="Плотность волокон" value={params.fiberDensity} min={0.1} max={1} step={0.01} onChange={(v) => patch({ fiberDensity: v })} />
                    <Range label="Разброс волокон" value={params.fiberSpread} min={0.1} max={1} step={0.01} onChange={(v) => patch({ fiberSpread: v })} />
                    <div className="section-title">Чашечка</div>
                    <Range label="Размер чашечки" value={params.calyxSize} min={0.5} max={1.4} step={0.01} onChange={(v) => patch({ calyxSize: v })} />
                    <Range label="Листьев" value={params.calyxLeaves} min={isMelon ? 2 : 4} max={isMelon ? 5 : 12} step={1} onChange={(v) => patch({ calyxLeaves: v })} />
                    <div className="section-title">Слои</div>
                    <div className="layer-grid">
                      <Toggle label="Кожица" checked={params.layers.skin} onChange={(v) => patchLayers({ skin: v })} />
                      <Toggle label="Мякоть" checked={params.layers.flesh} onChange={(v) => patchLayers({ flesh: v })} />
                      <Toggle label="Семена" checked={params.layers.seeds} onChange={(v) => patchLayers({ seeds: v })} />
                      <Toggle label="Волокна" checked={params.layers.fibers} onChange={(v) => patchLayers({ fibers: v })} />
                      <Toggle label="Сердцевина" checked={params.layers.core} onChange={(v) => patchLayers({ core: v })} />
                      <Toggle label="Чашечка" checked={params.layers.calyx} onChange={(v) => patchLayers({ calyx: v })} />
                    </div>
                  </>
                )}

                {tab === 'cut' && (
                  <>
                    <div className="section-title">Плоскость разреза</div>
                    <p className="muted small">
                      Включите режим «Разрез» или «Клетки» сверху. Плоскость срезает ягоду, а крышка разреза строится из того же анатомического поля.
                    </p>
                    <Range label="Положение среза" value={params.cutPos} min={-0.82} max={0.82} step={0.01} onChange={(v) => patch({ cutPos: v })} format={(v) => `${Math.round(v * 100)}%`} />

                    <div className="section-title">Клеточный LOD</div>
                    <div className="segmented">
                      {(['off', 'shader', 'cut', 'closeup'] as CellDetail[]).map((c) => (
                        <button key={c} className={params.cellDetail === c ? 'active' : ''} onClick={() => patch({ cellDetail: c })}>
                          {c === 'off' ? 'Off' : c === 'shader' ? 'Shader' : c === 'cut' ? 'Cut cells' : 'Close-up'}
                        </button>
                      ))}
                    </div>
                    <p className="muted small">Гибридный LOD: клеточные мембраны на разрезе и в close-up, процедурный клеточный шейдер на остальной поверхности.</p>

                    <div className="section-title">Граф геометрии</div>
                    <div className="segmented">
                      {(['balanced', 'deep'] as GraphMode[]).map((g) => (
                        <button key={g} className={params.graphMode === g ? 'active' : ''} onClick={() => patch({ graphMode: g })}>
                          {g === 'balanced' ? 'Balanced' : 'Deep graph 1000+'}
                        </button>
                      ))}
                    </div>
                    <div className="graph-inline">
                      <div><b>{graph.nodes.length}</b><span>нод</span></div>
                      <div><b>{graph.edges.length}</b><span>связей</span></div>
                      <div><b>{Object.keys(graph.groups).length}</b><span>подсистем</span></div>
                    </div>
                    <p className="muted small">Deep graph раскрывает отдельные ноды на каждую семянку, ветвь волокна и клеточный кластер.</p>
                  </>
                )}

                {tab === 'project' && (
                  <>
                    <div className="section-title">Ссылка и сохранение</div>
                    <div className="stack">
                      <button className="btn primary wide" onClick={shareLink}>🔗 Скопировать ссылку на конфигурацию</button>
                      <button className="btn wide" onClick={() => setShowAuth(true)}>
                        {ghUser ? `☁ Сохранить в GitHub (@${ghUser.login})` : '☁ Войти и сохранить в GitHub'}
                      </button>
                      <button
                        className="btn wide"
                        onClick={() => {
                          try {
                            localStorage.setItem('slc_saved_' + params.kind + '_' + params.seed, JSON.stringify(params))
                            toast('Сохранено локально в браузере')
                          } catch {
                            toast('Не удалось сохранить локально')
                          }
                        }}
                      >
                        💾 Сохранить локально
                      </button>
                    </div>
                    <div className="section-title">Экспорт</div>
                    <div className="grid2">
                      <button className="btn" onClick={exportPNG}>PNG-снимок</button>
                      <button className="btn" onClick={exportGLB}>GLB-модель</button>
                      <button className="btn" onClick={exportJSON}>JSON-пресет</button>
                      <button className="btn" disabled={!backend || backendBusy} onClick={cyclesRender} title={backend ? 'Blender Cycles' : 'Запустите локальный server/ (FastAPI) и Blender'}>
                        {backendBusy ? 'Cycles…' : backend ? 'Cycles-рендер' : 'Cycles (нет backend)'}
                      </button>
                    </div>
                    <div className={`backend-status ${backend ? 'ok' : ''}`}>
                      <span className="dot" />
                      {backend ? 'Локальный Blender-бэкенд найден на 127.0.0.1:8787' : 'Опциональный Blender-бэкенд не запущен (сайт работает в WebGL)'}
                    </div>
                    <div className="section-title">Подсказки</div>
                    <ul className="tips">
                      <li>ЛКМ — вращение, колесо — масштаб, ПКМ — сдвиг камеры.</li>
                      <li>В режиме «Разрез» двигайте ползунок положения среза.</li>
                      <li>Режим «Рентген» показывает сосудистый скелет и сердцевину.</li>
                      <li>ПКМ по пресету копирует ссылку на него.</li>
                      <li>Кликните по ползунку созревания и меняйте стадию — клубника меняет цвет, SSS и семена.</li>
                    </ul>
                  </>
                )}
              </div>
            </>
          )}
        </aside>

        <section className="viewport-wrap">
          <div ref={viewportRef} className="viewport" />
          {webglError && (
            <div className="webgl-fallback">
              <b>WebGL недоступен</b>
              <span>Включите аппаратное/программное ускорение WebGL2 в браузере или откройте сайт в Chrome/Firefox с поддержкой WebGL2.</span>
              <code>{webglError}</code>
            </div>
          )}

          <div className="hud top-left">
            <div className="hud-badge">
              <span className={`fruit-dot ${isMelon ? 'melon' : ''}`} />
              {isMelon ? 'Арбуз' : 'Клубника'} · seed {params.seed}
            </div>
            <div className="hud-stats">
              <span>{stats.verts.toLocaleString('ru-RU')} вершин</span>
              <span>{stats.tris.toLocaleString('ru-RU')} треуг.</span>
              <span>{graph.nodes.length} нод</span>
              <span>{stats.ms.toFixed(0)} мс</span>
            </div>
          </div>

          <div className="hud top-right">
            <div className="hud-mode">
              <b>{MODES.find((m) => m.id === activeMode)?.label}</b>
              <span>{MODES.find((m) => m.id === activeMode)?.hint}</span>
            </div>
            <button className="btn ghost compact" onClick={() => studioRef.current?.resetCamera(activeMode)}>
              ⟲ Камера
            </button>
          </div>

          {activeMode === 'graph' && <GraphPanel graph={graph} />}

          {isCut && (
            <div className="hud bottom-left cut-hint">
              <span>Срез: {Math.round(params.cutPos * 100)}%</span>
              <span className="dot-sep">·</span>
              <span>крышка: кожица, мякоть, сердцевина, волокна, полость</span>
            </div>
          )}

          {!isCut && (
            <div className="hud bottom-left hint">
              <span>ЛКМ — вращать</span>
              <span>Колесо — масштаб</span>
              <span>ПКМ — сдвиг</span>
            </div>
          )}

          {toastMsg && <div className="toast">{toastMsg}</div>}
        </section>
      </main>

      <GithubModal
        open={showAuth}
        onClose={() => setShowAuth(false)}
        user={ghUser}
        token={ghToken}
        params={params}
        onLogin={(tok, u) => {
          setGhToken(tok)
          setGhUser(u)
        }}
        onLogout={() => {
          setGhToken(null)
          setGhUser(null)
        }}
        onLoadProject={(p) => setParams(p)}
        toast={toast}
      />
    </div>
  )
}
