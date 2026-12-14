import { useEffect } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Chip,
  Group,
  Loader,
  NumberInput,
  SegmentedControl,
  Stack,
  Switch,
  Table,
  TagsInput,
  Text,
  TextInput,
  Title,
  Tooltip,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconArrowLeft, IconClock, IconDeviceFloppy, IconInfoCircle } from '@tabler/icons-react'

import { useRuns, useSaveSearch, useSearch } from '../api/hooks'
import type { ScheduleType, SearchPayload } from '../api/types'
import { formatDateTime, LOCATION_OPTIONS, SENIORITY_OPTIONS, WORK_MODEL_OPTIONS } from '../lib/labels'

interface FormValues {
  name: string
  query: string
  keywords: string[]
  exclude_keywords: string[]
  work_models: string[]
  location: string
  seniorities: string[]
  city: string
  radius_km: number | ''
  schedule_type: ScheduleType
  interval_minutes: number
  cron_expression: string
  notify_when_empty: boolean
}

const DEFAULT_VALUES: FormValues = {
  name: '',
  query: '',
  keywords: [],
  exclude_keywords: [],
  work_models: [],
  location: 'both',
  seniorities: [],
  city: '',
  radius_km: '',
  schedule_type: 'none',
  interval_minutes: 60,
  cron_expression: '0 9 * * 1-5',
  notify_when_empty: false,
}

// O filtro de cidade/raio só faz sentido quando vagas presenciais/híbridas
// podem entrar no resultado (seleção vazia = sem restrição = podem entrar)
function cityFilterApplies(workModels: string[]): boolean {
  return workModels.length === 0 || workModels.some((m) => m === 'onsite' || m === 'hybrid')
}

function toPayload(values: FormValues, isActive: boolean): SearchPayload {
  return {
    name: values.name.trim(),
    query: values.query.trim(),
    keywords: values.keywords,
    exclude_keywords: values.exclude_keywords,
    filters: {
      work_models: values.work_models as SearchPayload['filters']['work_models'],
      location: values.location as SearchPayload['filters']['location'],
      seniorities: values.seniorities as SearchPayload['filters']['seniorities'],
      city: cityFilterApplies(values.work_models) && values.city.trim() ? values.city.trim() : null,
      radius_km:
        cityFilterApplies(values.work_models) && values.city.trim() && values.radius_km !== ''
          ? Number(values.radius_km)
          : null,
    },
    schedule_type: values.schedule_type,
    schedule_value:
      values.schedule_type === 'interval'
        ? String(values.interval_minutes)
        : values.schedule_type === 'cron'
          ? values.cron_expression.trim()
          : null,
    is_active: isActive,
    notify_when_empty: values.notify_when_empty,
  }
}

function RunHistory({ searchId }: { searchId: number }) {
  const { data: runs } = useRuns(searchId)
  if (!runs?.length) return null
  const statusColor: Record<string, string> = { success: 'lime', partial: 'yellow', error: 'red', running: 'blue' }
  const statusLabel: Record<string, string> = {
    success: 'ok',
    partial: 'parcial',
    error: 'erro',
    running: 'rodando',
  }
  return (
    <Card withBorder radius="md" padding="lg">
      <Title order={4} mb="sm">
        <Group gap="xs">
          <IconClock size={18} /> Últimas execuções
        </Group>
      </Title>
      <Table.ScrollContainer minWidth={500}>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Quando</Table.Th>
              <Table.Th>Modo</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Encontradas</Table.Th>
              <Table.Th>Novas</Table.Th>
              <Table.Th>SerpAPI</Table.Th>
              <Table.Th>Erros</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {runs.map((run) => (
              <Table.Tr key={run.id}>
                <Table.Td>{formatDateTime(run.started_at)}</Table.Td>
                <Table.Td>{run.trigger === 'manual' ? 'Manual' : 'Agendada'}</Table.Td>
                <Table.Td>
                  <Badge size="sm" variant="light" color={statusColor[run.status] ?? 'gray'}>
                    {statusLabel[run.status] ?? run.status}
                  </Badge>
                </Table.Td>
                <Table.Td>{run.total_found}</Table.Td>
                <Table.Td>{run.new_jobs}</Table.Td>
                <Table.Td>{run.serpapi_credits}</Table.Td>
                <Table.Td>
                  {run.errors.length === 0 ? (
                    <Text size="sm" c="dimmed">
                      —
                    </Text>
                  ) : (
                    <Tooltip
                      multiline
                      w={360}
                      withArrow
                      label={
                        <Stack gap={4}>
                          {run.errors.map((error, i) => (
                            <Text key={i} size="xs">
                              {error}
                            </Text>
                          ))}
                        </Stack>
                      }
                    >
                      <Badge size="sm" variant="light" color="red" style={{ cursor: 'help' }}>
                        {run.errors.length}
                      </Badge>
                    </Tooltip>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Card>
  )
}

export default function SearchFormPage() {
  const { id } = useParams()
  const searchId = id ? Number(id) : undefined
  const isEditing = searchId !== undefined
  const navigate = useNavigate()

  const { data: existing, isLoading } = useSearch(searchId)
  const saveSearch = useSaveSearch(searchId)

  const form = useForm<FormValues>({
    initialValues: DEFAULT_VALUES,
    validate: {
      name: (v) => (v.trim().length === 0 ? 'Dê um nome à busca' : null),
      query: (v) => (v.trim().length < 2 ? 'Informe o cargo ou stack desejada' : null),
      interval_minutes: (v, values) =>
        values.schedule_type === 'interval' && (!v || v < 5) ? 'Intervalo mínimo: 5 minutos' : null,
      cron_expression: (v, values) =>
        values.schedule_type === 'cron' && v.trim().split(/\s+/).length !== 5
          ? 'Expressão cron de 5 campos (ex.: 0 9 * * 1-5)'
          : null,
    },
  })

  useEffect(() => {
    if (existing) {
      form.setValues({
        name: existing.name,
        query: existing.query,
        keywords: existing.keywords,
        exclude_keywords: existing.exclude_keywords,
        work_models: existing.filters.work_models ?? [],
        location: existing.filters.location ?? 'both',
        seniorities: existing.filters.seniorities ?? [],
        city: existing.filters.city ?? '',
        radius_km: existing.filters.radius_km ?? '',
        schedule_type: existing.schedule_type,
        interval_minutes:
          existing.schedule_type === 'interval' ? Number(existing.schedule_value) || 60 : 60,
        cron_expression:
          existing.schedule_type === 'cron' ? (existing.schedule_value ?? '') : '0 9 * * 1-5',
        notify_when_empty: existing.notify_when_empty,
      })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing])

  const handleSubmit = form.onSubmit((values) => {
    saveSearch.mutate(toPayload(values, existing?.is_active ?? true), {
      onSuccess: () => navigate('/buscas'),
    })
  })

  if (isEditing && isLoading) {
    return (
      <Group justify="center" py="xl">
        <Loader />
      </Group>
    )
  }

  return (
    <Stack gap="lg" maw={860}>
      <Group>
        <Button variant="subtle" color="gray" leftSection={<IconArrowLeft size={16} />} onClick={() => navigate('/buscas')}>
          Voltar
        </Button>
        <Title order={2}>{isEditing ? 'Editar busca' : 'Nova busca'}</Title>
      </Group>

      <form onSubmit={handleSubmit}>
        <Stack gap="lg">
          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Title order={4}>O que buscar</Title>
              <TextInput
                label="Nome da busca"
                placeholder="Ex.: Engenharia de Dados — remoto"
                {...form.getInputProps('name')}
              />
              <TextInput
                label="Cargo / stack"
                description="Texto livre usado como termo principal nas fontes"
                placeholder='Ex.: "Engenheiro de Dados", "Desenvolvedor Backend Node.js"'
                {...form.getInputProps('query')}
              />
              <Group grow align="flex-start">
                <TagsInput
                  label="Palavras-chave adicionais"
                  description="Pressione Enter para adicionar"
                  placeholder="python, aws…"
                  {...form.getInputProps('keywords')}
                />
                <TagsInput
                  label="Palavras a excluir"
                  description="Vagas contendo estes termos são descartadas"
                  placeholder="php, estágio…"
                  {...form.getInputProps('exclude_keywords')}
                />
              </Group>
            </Stack>
          </Card>

          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Title order={4}>Filtros</Title>
              <div>
                <Text size="sm" fw={500} mb={6}>
                  Modelo de trabalho
                </Text>
                <Chip.Group multiple {...form.getInputProps('work_models')}>
                  <Group gap="xs">
                    {WORK_MODEL_OPTIONS.map((option) => (
                      <Chip key={option.value} value={option.value} variant="light">
                        {option.label}
                      </Chip>
                    ))}
                  </Group>
                </Chip.Group>
              </div>
              <div>
                <Text size="sm" fw={500} mb={6}>
                  Localização
                </Text>
                <SegmentedControl data={LOCATION_OPTIONS} {...form.getInputProps('location')} />
              </div>
              <div>
                <Text size="sm" fw={500} mb={6}>
                  Senioridade
                </Text>
                <Chip.Group multiple {...form.getInputProps('seniorities')}>
                  <Group gap="xs">
                    {SENIORITY_OPTIONS.map((option) => (
                      <Chip key={option.value} value={option.value} variant="light">
                        {option.label}
                      </Chip>
                    ))}
                  </Group>
                </Chip.Group>
              </div>
              {cityFilterApplies(form.values.work_models) && (
                <div>
                  <Text size="sm" fw={500} mb={6}>
                    Cidade e raio (vagas presenciais/híbridas)
                  </Text>
                  <Group grow align="flex-start">
                    <TextInput
                      placeholder="Ex.: Curitiba ou Curitiba, PR"
                      description="Cidade de referência para vagas com deslocamento"
                      {...form.getInputProps('city')}
                    />
                    <NumberInput
                      placeholder="Ex.: 20"
                      description="Raio em km — inclui cidades vizinhas (região metropolitana)"
                      min={1}
                      max={300}
                      suffix=" km"
                      disabled={!form.values.city.trim()}
                      {...form.getInputProps('radius_km')}
                    />
                  </Group>
                </div>
              )}
              <Alert variant="light" color="blue" icon={<IconInfoCircle size={16} />}>
                Filtros vazios significam “sem restrição”. Vagas cujo texto não permite detectar o
                atributo são mantidas, para não descartar oportunidades boas por falta de informação.
                {cityFilterApplies(form.values.work_models) && form.values.city.trim() && (
                  <> Exceção: com cidade definida, vagas presenciais/híbridas fora da cidade e das
                  vizinhas dentro do raio são descartadas; vagas remotas não são afetadas.</>
                )}
              </Alert>
            </Stack>
          </Card>

          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Title order={4}>Agendamento</Title>
              <SegmentedControl
                data={[
                  { value: 'none', label: 'Somente manual' },
                  { value: 'interval', label: 'Intervalo' },
                  { value: 'cron', label: 'Cron' },
                ]}
                {...form.getInputProps('schedule_type')}
              />
              {form.values.schedule_type === 'interval' && (
                <NumberInput
                  label="Executar a cada (minutos)"
                  description="Mínimo de 5 minutos, para respeitar as cotas das APIs"
                  min={5}
                  {...form.getInputProps('interval_minutes')}
                />
              )}
              {form.values.schedule_type === 'cron' && (
                <TextInput
                  label="Expressão cron"
                  description={
                    <>
                      5 campos: minuto hora dia-do-mês mês dia-da-semana, no horário de Brasília.{' '}
                      <Anchor href="https://crontab.guru" target="_blank" size="xs">
                        Testar no crontab.guru
                      </Anchor>
                    </>
                  }
                  placeholder="0 9 * * 1-5 (dias úteis às 9h)"
                  {...form.getInputProps('cron_expression')}
                />
              )}
              {form.values.schedule_type !== 'none' && (
                <Switch
                  label="Notificar mesmo sem vagas novas (resumo silencioso)"
                  description="Por padrão, execuções agendadas sem novidades não enviam nada"
                  {...form.getInputProps('notify_when_empty', { type: 'checkbox' })}
                />
              )}
            </Stack>
          </Card>

          <Group justify="flex-end">
            <Button variant="default" onClick={() => navigate('/buscas')}>
              Cancelar
            </Button>
            <Button type="submit" leftSection={<IconDeviceFloppy size={18} />} loading={saveSearch.isPending}>
              {isEditing ? 'Salvar alterações' : 'Criar busca'}
            </Button>
          </Group>
        </Stack>
      </form>

      {isEditing && <RunHistory searchId={searchId} />}
    </Stack>
  )
}
