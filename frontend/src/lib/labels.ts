import type { ScheduleType, Search } from '../api/types'

export const WORK_MODEL_OPTIONS = [
  { value: 'remote', label: 'Home office' },
  { value: 'hybrid', label: 'Híbrido' },
  { value: 'onsite', label: 'Presencial' },
]

export const LOCATION_OPTIONS = [
  { value: 'brazil', label: 'Brasil' },
  { value: 'global', label: 'Global' },
  { value: 'both', label: 'Ambos' },
]

export const SENIORITY_OPTIONS = [
  { value: 'junior', label: 'Júnior' },
  { value: 'pleno', label: 'Pleno' },
  { value: 'senior', label: 'Sênior' },
  { value: 'staff', label: 'Staff / Principal' },
]

export const SOURCE_LABELS: Record<string, string> = {
  google_jobs: 'Google Jobs',
  linkedin: 'LinkedIn',
  adzuna: 'Adzuna',
  jooble: 'Jooble',
  rss: 'RSS',
}

export function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? source
}

export function scheduleLabel(type: ScheduleType, value: string | null): string {
  if (type === 'none' || !value) return 'Sem agendamento'
  if (type === 'interval') {
    const minutes = Number(value)
    if (minutes % 1440 === 0) return `A cada ${minutes / 1440} dia(s)`
    if (minutes % 60 === 0) return `A cada ${minutes / 60} hora(s)`
    return `A cada ${minutes} min`
  }
  return `Cron: ${value}`
}

export function scheduleBadge(search: Search): { label: string; color: string } {
  if (search.schedule_type === 'none') return { label: 'Manual', color: 'gray' }
  if (!search.is_active) return { label: 'Pausada', color: 'yellow' }
  return { label: scheduleLabel(search.schedule_type, search.schedule_value), color: 'lime' }
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}
