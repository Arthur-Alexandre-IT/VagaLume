import axios from 'axios'
import type {
  Job,
  JobsPage,
  Run,
  RunResult,
  Search,
  SearchPayload,
  Settings,
  TestNotificationResult,
} from './types'

const http = axios.create({ baseURL: '/api' })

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
  listSearches: () => http.get<Search[]>('/searches').then((r) => r.data),
  getSearch: (id: number) => http.get<Search>(`/searches/${id}`).then((r) => r.data),
  createSearch: (payload: SearchPayload) => http.post<Search>('/searches', payload).then((r) => r.data),
  updateSearch: (id: number, payload: SearchPayload) =>
    http.put<Search>(`/searches/${id}`, payload).then((r) => r.data),
  deleteSearch: (id: number) => http.delete(`/searches/${id}`),
  toggleSearch: (id: number) => http.post<Search>(`/searches/${id}/toggle`).then((r) => r.data),
  runSearch: (id: number) => http.post<RunResult>(`/searches/${id}/run`).then((r) => r.data),
  listRuns: (id: number) => http.get<Run[]>(`/searches/${id}/runs`).then((r) => r.data),

  listJobs: (query: JobsQuery) => http.get<JobsPage>('/jobs', { params: query }).then((r) => r.data),
  listJobSources: () => http.get<string[]>('/jobs/sources').then((r) => r.data),
  clickJob: (id: number) => http.post<Job>(`/jobs/${id}/click`).then((r) => r.data),

  getSettings: () => http.get<Settings>('/settings').then((r) => r.data),
  updateSettings: (payload: Settings) => http.put<Settings>('/settings', payload).then((r) => r.data),
  testNotifications: () => http.post<TestNotificationResult>('/settings/test').then((r) => r.data),
}

export type { Job, JobsPage, Run, RunResult, Search, SearchPayload, Settings }

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return detail.map((d) => d.msg ?? String(d)).join('; ')
  }
  return 'Erro inesperado ao falar com o servidor'
}
