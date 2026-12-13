export type WorkModel = 'onsite' | 'hybrid' | 'remote'
export type LocationFilter = 'brazil' | 'global' | 'both'
export type Seniority = 'junior' | 'pleno' | 'senior' | 'staff'
export type ScheduleType = 'none' | 'interval' | 'cron'

export interface SearchFilters {
  work_models: WorkModel[]
  location: LocationFilter
  seniorities: Seniority[]
  /** Cidade central do filtro geográfico (vagas presenciais/híbridas) */
  city?: string | null
  /** Raio em km ao redor da cidade; inclui municípios vizinhos */
  radius_km?: number | null
}

export interface SearchPayload {
  name: string
  query: string
  keywords: string[]
  exclude_keywords: string[]
  filters: SearchFilters
  schedule_type: ScheduleType
  schedule_value: string | null
  is_active: boolean
  notify_when_empty: boolean
}

export interface Search extends SearchPayload {
  id: number
  created_at: string
  updated_at: string
  last_run_at: string | null
}

export interface RunResult {
  run_id: number
  status: 'success' | 'partial' | 'error'
  total_found: number
  new_jobs: number
  errors: string[]
}

export interface Run {
  id: number
  trigger: 'manual' | 'scheduled'
  status: string
  total_found: number
  new_jobs: number
  errors: string[]
  started_at: string
  finished_at: string | null
}

export interface Job {
  id: number
  search_id: number | null
  title: string
  company: string
  url: string
  description_summary: string
  source: string
  location: string | null
  found_at: string
  notified_at: string | null
  /** quando o usuário abriu a vaga (histórico ou notificação); null = não vista */
  clicked_at: string | null
  /** true quando as hard skills da vaga combinam com o perfil do usuário */
  profile_match: boolean
  matched_skills: string[]
}

export interface JobsPage {
  items: Job[]
  total: number
}

/** Como a API devolve as configurações: segredos vêm MASCARADOS (••••últimos4). */
export interface Settings {
  telegram_bot_token: string | null
  telegram_bot_token_set: boolean
  telegram_chat_id: string | null
  telegram_enabled: boolean
  discord_webhook_url: string | null
  discord_webhook_url_set: boolean
  discord_enabled: boolean
  /** Hard skills do perfil (ex.: python, javascript, bigquery) */
  hard_skills: string[]
}

/** Escrita: nos segredos, null = manter o valor salvo; "" = remover. */
export interface SettingsPayload {
  telegram_bot_token: string | null
  telegram_chat_id: string | null
  telegram_enabled: boolean
  discord_webhook_url: string | null
  discord_enabled: boolean
  hard_skills: string[]
}

export interface SerpApiUsage {
  month_start: string
  credits_used: number
  /** 0 = sem limite */
  monthly_budget: number
  scheduled_max_pages: number
  manual_max_pages: number
}

export interface Health {
  status: string
  auth_required: boolean
}

export interface TestNotificationResult {
  telegram: boolean | null
  discord: boolean | null
}
