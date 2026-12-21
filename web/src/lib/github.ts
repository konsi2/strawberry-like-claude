export interface GhUser {
  login: string
  name?: string | null
  avatar_url?: string
}

export interface GhGist {
  id: string
  description: string
  html_url: string
  updated_at: string
  files: Record<string, { filename: string; size: number }>
}

export const GH_TOKEN_KEY = 'slc_github_token'
export const GH_USER_KEY = 'slc_github_user'

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(GH_TOKEN_KEY)
  } catch {
    return null
  }
}

export function getStoredUser(): GhUser | null {
  try {
    const raw = localStorage.getItem(GH_USER_KEY)
    return raw ? (JSON.parse(raw) as GhUser) : null
  } catch {
    return null
  }
}

export function storeAuth(token: string, user: GhUser) {
  localStorage.setItem(GH_TOKEN_KEY, token)
  localStorage.setItem(GH_USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  localStorage.removeItem(GH_TOKEN_KEY)
  localStorage.removeItem(GH_USER_KEY)
}

export async function fetchUser(token: string): Promise<GhUser> {
  const res = await fetch('https://api.github.com/user', {
    headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`, 'X-GitHub-Api-Version': '2022-11-28' },
  })
  if (!res.ok) throw new Error(`GitHub API: ${res.status} ${res.statusText}`)
  return (await res.json()) as GhUser
}

export interface DeviceFlow {
  device_code: string
  user_code: string
  verification_uri: string
  expires_in: number
  interval: number
}

export async function startDeviceFlow(clientId: string): Promise<DeviceFlow> {
  const res = await fetch('https://github.com/login/device/code', {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ client_id: clientId, scope: 'gist read:user' }),
  })
  if (!res.ok) throw new Error(`Device flow: ${res.status}`)
  const data = await res.json()
  if (!data.device_code) throw new Error(data.error_description || data.error || 'Не удалось начать вход')
  return {
    device_code: data.device_code,
    user_code: data.user_code,
    verification_uri: data.verification_uri,
    expires_in: data.expires_in,
    interval: data.interval || 5,
  }
}

export async function pollDeviceToken(clientId: string, deviceCode: string, intervalSec: number, signal?: AbortSignal): Promise<string> {
  let interval = Math.max(2, intervalSec) * 1000
  const started = Date.now()
  while (!signal?.aborted) {
    if (Date.now() - started > 15 * 60 * 1000) throw new Error('Код истёк, попробуйте снова')
    const res = await fetch('https://github.com/login/oauth/access_token', {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ client_id: clientId, device_code: deviceCode, grant_type: 'urn:ietf:params:oauth:grant-type:device_code' }),
    })
    const data = await res.json()
    if (data.access_token) return data.access_token as string
    if (data.error === 'authorization_pending') {
      await new Promise((r) => setTimeout(r, interval))
      continue
    }
    if (data.error === 'slow_down') {
      interval += 2000
      await new Promise((r) => setTimeout(r, interval))
      continue
    }
    if (data.error === 'expired_token') throw new Error('Код истёк')
    if (data.error === 'access_denied') throw new Error('Доступ отклонён')
    throw new Error(data.error_description || data.error || 'Ошибка входа')
  }
  throw new Error('Вход отменён')
}

export async function listGists(token: string): Promise<GhGist[]> {
  const res = await fetch('https://api.github.com/gists?per_page=100', {
    headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`, 'X-GitHub-Api-Version': '2022-11-28' },
  })
  if (!res.ok) throw new Error(`Не удалось получить проекты: ${res.status}`)
  const arr = (await res.json()) as GhGist[]
  return arr.filter((g) => g.files && g.files['fruit-project.json'])
}

export async function saveGist(token: string, content: string, description: string, id?: string): Promise<GhGist> {
  const body = JSON.stringify({
    description,
    public: false,
    files: {
      'fruit-project.json': { content },
    },
  })
  const res = await fetch(id ? `https://api.github.com/gists/${id}` : 'https://api.github.com/gists', {
    method: id ? 'PATCH' : 'POST',
    headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`, 'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json' },
    body,
  })
  if (!res.ok) throw new Error(`Не удалось сохранить: ${res.status}`)
  return (await res.json()) as GhGist
}

export async function loadGist(token: string, id: string): Promise<string> {
  const res = await fetch(`https://api.github.com/gists/${id}`, {
    headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`, 'X-GitHub-Api-Version': '2022-11-28' },
  })
  if (!res.ok) throw new Error(`Не удалось открыть проект: ${res.status}`)
  const g = (await res.json()) as any
  const file = g.files?.['fruit-project.json']
  if (file?.truncated && file.raw_url) {
    const raw = await fetch(file.raw_url)
    return await raw.text()
  }
  return file?.content ?? ''
}

export const GITHUB_CLIENT_ID = (import.meta.env.VITE_GITHUB_CLIENT_ID as string | undefined) || ''
