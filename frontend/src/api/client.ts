import axios from 'axios'
import type {
  Health,
  Job,
  JobsPage,
  Run,
  Search,
  SearchPayload,
  SerpApiUsage,
  Settings,
  SettingsPayload,
  TestNotificationResult,
} from './types'

export const http = axios.create({ baseURL: '/api' })

// ---------- Token de acesso (API_TOKEN do backend) ----------
// Guardado no navegador; enviado como "Authorization: Bearer" em toda chamada.
const TOKEN_KEY = 'vagalume_token'
export const UNAUTHORIZED_EVENT = 'vagalume:unauthorized'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (token: string) => localStorage.setItem(TOKEN_KEY, token)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    // Token ausente/inválido/trocado no servidor: volta para a tela de acesso
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      clearToken()
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    }
    return Promise.reject(error)
  },
)

export interface JobsQuery {
  search_id?: number
  source?: string
  q?: string
  days?: number
  profile?: boolean
  clicked?: boolean
  limit?: number
  offset?: number
}

export const api = {
  health: () => http.get<Health>('/health').then((r) => r.data),
  /** Valida um token antes de salvá-lo (não usa o token guardado). */
  checkToken: (token: string) =>
    axios.get('/api/auth/check', { headers: { Authorization: `Bearer ${token}` } }).then(() => true),

  listSearches: () => http.get<Search[]>('/searches').then((r) => r.data),
  getSearch: (id: number) => http.get<Search>(`/searches/${id}`).then((r) => r.data),
  createSearch: (payload: SearchPayload) => http.post<Search>('/searches', payload).then((r) => r.data),
  updateSearch: (id: number, payload: SearchPayload) =>
    http.put<Search>(`/searches/${id}`, payload).then((r) => r.data),
  deleteSearch: (id: number) => http.delete(`/searches/${id}`),
  toggleSearch: (id: number) => http.post<Search>(`/searches/${id}/toggle`).then((r) => r.data),
  /** Dispara em segundo plano; a execução volta com status "running". */
  runSearch: (id: number) => http.post<Run>(`/searches/${id}/run`).then((r) => r.data),
  getRun: (searchId: number, runId: number) =>
    http.get<Run>(`/searches/${searchId}/runs/${runId}`).then((r) => r.data),
  listRuns: (id: number) => http.get<Run[]>(`/searches/${id}/runs`).then((r) => r.data),

  listJobs: (query: JobsQuery) => http.get<JobsPage>('/jobs', { params: query }).then((r) => r.data),
  listJobSources: () => http.get<string[]>('/jobs/sources').then((r) => r.data),
  clickJob: (id: number) => http.post<Job>(`/jobs/${id}/click`).then((r) => r.data),

  getSettings: () => http.get<Settings>('/settings').then((r) => r.data),
  updateSettings: (payload: SettingsPayload) => http.put<Settings>('/settings', payload).then((r) => r.data),
  getUsage: () => http.get<SerpApiUsage>('/settings/usage').then((r) => r.data),
  testNotifications: () => http.post<TestNotificationResult>('/settings/test').then((r) => r.data),
}

export type { Job, JobsPage, Run, Search, SearchPayload, SerpApiUsage, Settings, SettingsPayload }

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return detail.map((d) => d.msg ?? String(d)).join('; ')
  } else if (error instanceof Error && error.message) {
    return error.message
  }
  return 'Erro inesperado ao falar com o servidor'
}

const POLL_INTERVAL_MS = 2000
const POLL_TIMEOUT_MS = 10 * 60 * 1000

/** Dispara a busca e acompanha a execução até terminar. */
export async function runSearchAndWait(
  searchId: number,
  { intervalMs = POLL_INTERVAL_MS, timeoutMs = POLL_TIMEOUT_MS } = {},
): Promise<Run> {
  let run = await api.runSearch(searchId)
  const deadline = Date.now() + timeoutMs
  while (run.status === 'running') {
    if (Date.now() > deadline) {
      throw new Error('A busca está demorando; confira o resultado no histórico de execuções.')
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
    run = await api.getRun(searchId, run.id)
  }
  return run
}
