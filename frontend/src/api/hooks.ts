import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { notifications } from '@mantine/notifications'
import { api, apiErrorMessage, runSearchAndWait, type JobsQuery } from './client'
import type { SearchPayload, SettingsPayload } from './types'

function notifyError(error: unknown) {
  notifications.show({ color: 'red', title: 'Erro', message: apiErrorMessage(error) })
}

export function useSearches() {
  return useQuery({ queryKey: ['searches'], queryFn: api.listSearches })
}

export function useSearch(id: number | undefined) {
  return useQuery({
    queryKey: ['searches', id],
    queryFn: () => api.getSearch(id!),
    enabled: id !== undefined,
  })
}

export function useSaveSearch(id?: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: SearchPayload) =>
      id === undefined ? api.createSearch(payload) : api.updateSearch(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['searches'] })
      notifications.show({ color: 'lime', title: 'Salvo', message: 'Busca salva com sucesso' })
    },
    onError: notifyError,
  })
}

export function useDeleteSearch() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.deleteSearch(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['searches'] })
      notifications.show({ color: 'gray', title: 'Removida', message: 'Busca removida' })
    },
    onError: notifyError,
  })
}

export function useToggleSearch() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.toggleSearch(id),
    onSuccess: (search) => {
      queryClient.invalidateQueries({ queryKey: ['searches'] })
      notifications.show({
        color: search.is_active ? 'lime' : 'yellow',
        title: search.is_active ? 'Agendamento ativado' : 'Agendamento pausado',
        message: search.name,
      })
    },
    onError: notifyError,
  })
}

export function useRunSearch() {
  const queryClient = useQueryClient()
  return useMutation({
    // A API roda a busca em segundo plano; aqui acompanhamos até terminar
    mutationFn: (id: number) => runSearchAndWait(id),
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ['searches'] })
      queryClient.invalidateQueries({ queryKey: ['runs'] })
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
      queryClient.invalidateQueries({ queryKey: ['usage'] })
      const message =
        result.new_jobs > 0
          ? `${result.new_jobs} vaga(s) nova(s) de ${result.total_found} encontrada(s)`
          : `Nenhuma vaga nova (${result.total_found} encontradas, todas já vistas)`
      notifications.show({
        color: result.status === 'success' ? 'lime' : result.status === 'partial' ? 'yellow' : 'red',
        title: 'Busca executada',
        message: result.errors.length ? `${message} — erros: ${result.errors.join('; ')}` : message,
      })
    },
    onError: notifyError,
  })
}

export function useRuns(searchId: number | undefined) {
  return useQuery({
    queryKey: ['runs', searchId],
    queryFn: () => api.listRuns(searchId!),
    enabled: searchId !== undefined,
    // Enquanto houver execução em andamento, atualiza sozinho
    refetchInterval: (query) => (query.state.data?.some((run) => run.status === 'running') ? 3000 : false),
  })
}

export function useJobs(query: JobsQuery) {
  return useQuery({ queryKey: ['jobs', query], queryFn: () => api.listJobs(query), placeholderData: (d) => d })
}

export function useJobSources() {
  return useQuery({ queryKey: ['jobs', 'sources'], queryFn: api.listJobSources })
}

export function useMarkClicked() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.clickJob(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
    // silencioso: falha em marcar clique não deve incomodar o usuário
    onError: () => {},
  })
}

export function useSettings() {
  return useQuery({ queryKey: ['settings'], queryFn: api.getSettings })
}

export function useSaveSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: SettingsPayload) => api.updateSettings(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['settings'] })
      notifications.show({ color: 'lime', title: 'Salvo', message: 'Configurações atualizadas' })
    },
    onError: notifyError,
  })
}

export function useSerpApiUsage() {
  return useQuery({ queryKey: ['usage'], queryFn: api.getUsage })
}

export function useTestNotifications() {
  return useMutation({
    mutationFn: api.testNotifications,
    onSuccess: (result) => {
      const parts: string[] = []
      if (result.telegram !== null) parts.push(`Telegram: ${result.telegram ? 'ok ✅' : 'falhou ❌'}`)
      if (result.discord !== null) parts.push(`Discord: ${result.discord ? 'ok ✅' : 'falhou ❌'}`)
      notifications.show({
        color: parts.length === 0 ? 'yellow' : 'blue',
        title: 'Teste de notificação',
        message: parts.length ? parts.join(' · ') : 'Nenhum canal configurado ainda',
      })
    },
    onError: notifyError,
  })
}
