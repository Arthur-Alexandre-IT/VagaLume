import { describe, expect, it } from 'vitest'

import { scheduleBadge, scheduleLabel, sourceLabel } from './labels'
import type { Search } from '../api/types'

describe('scheduleLabel', () => {
  it('formata intervalos em min, horas e dias', () => {
    expect(scheduleLabel('interval', '45')).toBe('A cada 45 min')
    expect(scheduleLabel('interval', '120')).toBe('A cada 2 hora(s)')
    expect(scheduleLabel('interval', '2880')).toBe('A cada 2 dia(s)')
  })

  it('mostra cron e ausência de agendamento', () => {
    expect(scheduleLabel('cron', '0 9 * * 1-5')).toBe('Cron: 0 9 * * 1-5')
    expect(scheduleLabel('none', null)).toBe('Sem agendamento')
  })
})

describe('scheduleBadge', () => {
  const base = { schedule_type: 'interval', schedule_value: '60', is_active: true } as Search

  it('distingue manual, pausada e ativa', () => {
    expect(scheduleBadge({ ...base, schedule_type: 'none' }).label).toBe('Manual')
    expect(scheduleBadge({ ...base, is_active: false }).label).toBe('Pausada')
    expect(scheduleBadge(base)).toEqual({ label: 'A cada 1 hora(s)', color: 'lime' })
  })
})

it('sourceLabel cai no nome cru para fontes desconhecidas', () => {
  expect(sourceLabel('linkedin')).toBe('LinkedIn')
  expect(sourceLabel('nova_fonte')).toBe('nova_fonte')
})
