import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'

import {
  api,
  apiErrorMessage,
  clearToken,
  getToken,
  http,
  runSearchAndWait,
  setToken,
  UNAUTHORIZED_EVENT,
} from './client'
import type { Run } from './types'

function makeRun(status: Run['status'], id = 7): Run {
  return {
    id,
    trigger: 'manual',
    status,
    total_found: 3,
    new_jobs: 1,
    errors: [],
    serpapi_credits: 2,
    started_at: '2026-12-14T10:00:00Z',
    finished_at: status === 'running' ? null : '2026-12-14T10:00:05Z',
  }
}

describe('runSearchAndWait', () => {
  afterEach(() => vi.restoreAllMocks())

  it('acompanha a execução até sair de "running"', async () => {
    vi.spyOn(api, 'runSearch').mockResolvedValue(makeRun('running'))
    const getRun = vi
      .spyOn(api, 'getRun')
      .mockResolvedValueOnce(makeRun('running'))
      .mockResolvedValueOnce(makeRun('success'))

    const run = await runSearchAndWait(1, { intervalMs: 1 })
    expect(run.status).toBe('success')
    expect(getRun).toHaveBeenCalledTimes(2)
    expect(getRun).toHaveBeenCalledWith(1, 7)
  })

  it('não faz polling se a execução já voltou terminada', async () => {
    vi.spyOn(api, 'runSearch').mockResolvedValue(makeRun('partial'))
    const getRun = vi.spyOn(api, 'getRun')
    expect((await runSearchAndWait(1, { intervalMs: 1 })).status).toBe('partial')
    expect(getRun).not.toHaveBeenCalled()
  })

  it('desiste após o timeout com mensagem amigável', async () => {
    vi.spyOn(api, 'runSearch').mockResolvedValue(makeRun('running'))
    vi.spyOn(api, 'getRun').mockResolvedValue(makeRun('running'))
    await expect(runSearchAndWait(1, { intervalMs: 1, timeoutMs: 5 })).rejects.toThrow(/demorando/)
  })
})

describe('token de acesso', () => {
  beforeEach(() => clearToken())

  function fakeAdapter(status: number, seen: { auth?: string }) {
    return async (config: InternalAxiosRequestConfig): Promise<AxiosResponse> => {
      seen.auth = config.headers.Authorization as string | undefined
      const response = { data: {}, status, statusText: '', headers: {}, config }
      if (status >= 400) throw new AxiosError('erro', String(status), config, undefined, response)
      return response
    }
  }

  it('envia o token salvo no header Authorization', async () => {
    setToken('s3gredo')
    const seen: { auth?: string } = {}
    await http.get('/searches', { adapter: fakeAdapter(200, seen) })
    expect(seen.auth).toBe('Bearer s3gredo')
  })

  it('sem token salvo, não envia Authorization', async () => {
    const seen: { auth?: string } = {}
    await http.get('/searches', { adapter: fakeAdapter(200, seen) })
    expect(seen.auth).toBeUndefined()
  })

  it('401 apaga o token e avisa a interface', async () => {
    setToken('velho')
    const listener = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    await expect(http.get('/settings', { adapter: fakeAdapter(401, {}) })).rejects.toThrow()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
    expect(getToken()).toBeNull()
    expect(listener).toHaveBeenCalledOnce()
  })

  it('apiErrorMessage usa o detail da API ou a mensagem do erro', () => {
    const err = new AxiosError('x', '400', undefined, undefined, {
      data: { detail: 'Busca não encontrada' },
      status: 404,
      statusText: '',
      headers: {},
      config: {} as InternalAxiosRequestConfig,
    })
    expect(apiErrorMessage(err)).toBe('Busca não encontrada')
    expect(apiErrorMessage(new Error('demorou'))).toBe('demorou')
    expect(apiErrorMessage(42)).toBe('Erro inesperado ao falar com o servidor')
  })

})
