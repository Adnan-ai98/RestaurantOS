import { useAuth } from '@/store/auth'
// Where the API lives. Order: build-time VITE_API_URL, then the page's own origin when served by the Docker nginx
// (it proxies /api and /ws), then the server URL saved in Settings (Electron app), then the local dev default.
const isServedOverHttp = typeof location !== 'undefined' && /^https?:$/.test(location.protocol) && location.port !== '5173'
export const API_BASE: string = (import.meta as any).env?.VITE_API_URL || (isServedOverHttp ? location.origin : '') || localStorage.getItem('ros.server') || 'http://localhost:8000'

export class ApiError extends Error {
  constructor(public status: number, public body: any) { super(typeof body?.detail === 'string' ? body.detail : `Request failed (${status})`) }
}
export interface Page<T> { count: number; next: string | null; previous: string | null; results: T[] }

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; params?: Record<string, any> } = {}): Promise<T> {
  const { token, logout } = useAuth.getState()
  const qs = opts.params ? '?' + new URLSearchParams(Object.entries(opts.params).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => [k, String(v)])) : ''
  const res = await fetch(`${API_BASE}/api/v1${path}${qs}`, { method: opts.method ?? (opts.body ? 'POST' : 'GET'),
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Token ${token}` } : {}) }, body: opts.body ? JSON.stringify(opts.body) : undefined })
  if (res.status === 401 && token) { logout() }
  if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => ({})))
  return res.status === 204 ? (undefined as T) : res.json()
}
export const list = async <T,>(path: string, params?: Record<string, any>) => (await api<Page<T>>(path, { params })).results
export const uid = () => crypto.randomUUID()
