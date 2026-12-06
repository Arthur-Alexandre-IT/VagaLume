import { useState } from 'react'
import {
  Anchor,
  Badge,
  Card,
  Center,
  Chip,
  Group,
  Loader,
  Pagination,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
  Tooltip,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import {
  IconBuilding,
  IconCheck,
  IconExternalLink,
  IconMapPin,
  IconSearch,
  IconStar,
} from '@tabler/icons-react'

import { useJobs, useJobSources, useMarkClicked, useSearches } from '../api/hooks'
import type { Job } from '../api/types'
import { formatDateTime, sourceLabel } from '../lib/labels'

const PAGE_SIZE = 20

function JobCard({ job }: { job: Job }) {
  const markClicked = useMarkClicked()
  const isClicked = job.clicked_at !== null
  return (
    <Card withBorder radius="md" padding="md" style={isClicked ? { opacity: 0.75 } : undefined}>
      <Stack gap={6}>
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <Anchor
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            fw={700}
            size="md"
            c={isClicked ? 'dimmed' : undefined}
            onClick={() => {
              if (!isClicked) markClicked.mutate(job.id)
            }}
          >
            <Group gap={6} wrap="nowrap">
              <span>{job.title}</span>
              <IconExternalLink size={14} style={{ flexShrink: 0 }} />
            </Group>
          </Anchor>
          <Group gap={6} wrap="nowrap" style={{ flexShrink: 0 }}>
            {isClicked && (
              <Tooltip label={`Vista em ${formatDateTime(job.clicked_at)}`}>
                <Badge variant="light" color="gray" leftSection={<IconCheck size={12} />}>
                  Vista
                </Badge>
              </Tooltip>
            )}
            {job.profile_match && (
              <Tooltip
                label={
                  job.matched_skills.length
                    ? `Skills em comum: ${job.matched_skills.join(', ')}`
                    : 'Combina com as hard skills do seu perfil'
                }
              >
                <Badge variant="light" color="lime" leftSection={<IconStar size={12} />}>
                  Seu perfil
                </Badge>
              </Tooltip>
            )}
            <Badge variant="light" color="blue">
              {sourceLabel(job.source)}
            </Badge>
          </Group>
        </Group>
        <Group gap="md">
          <Group gap={4}>
            <IconBuilding size={14} color="var(--mantine-color-dimmed)" />
            <Text size="sm" c="dimmed">
              {job.company}
            </Text>
          </Group>
          {job.location && (
            <Group gap={4}>
              <IconMapPin size={14} color="var(--mantine-color-dimmed)" />
              <Text size="sm" c="dimmed">
                {job.location}
              </Text>
            </Group>
          )}
        </Group>
        {job.description_summary && (
          <Text size="sm" lineClamp={3}>
            {job.description_summary}
          </Text>
        )}
        <Text size="xs" c="dimmed">
          Encontrada em {formatDateTime(job.found_at)}
          {job.notified_at && ' · notificada'}
        </Text>
      </Stack>
    </Card>
  )
}

export default function HistoryPage() {
  const [text, setText] = useState('')
  const [debouncedText] = useDebouncedValue(text, 300)
  const [source, setSource] = useState<string | null>(null)
  const [searchId, setSearchId] = useState<string | null>(null)
  const [days, setDays] = useState<string | null>(null)
  const [profileOnly, setProfileOnly] = useState(false)
  const [clickedFilter, setClickedFilter] = useState<string | null>(null)
  const [page, setPage] = useState(1)

  const { data: sources } = useJobSources()
  const { data: searches } = useSearches()
  const { data, isLoading } = useJobs({
    q: debouncedText || undefined,
    source: source ?? undefined,
    search_id: searchId ? Number(searchId) : undefined,
    days: days ? Number(days) : undefined,
    profile: profileOnly || undefined,
    clicked: clickedFilter === null ? undefined : clickedFilter === 'seen',
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  })

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE))
  const resetPage = () => setPage(1)

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>Histórico de vagas</Title>
        <Text c="dimmed" size="sm">
          {data ? `${data.total} vaga(s)` : ''}
        </Text>
      </Group>

      <Group gap="sm" wrap="wrap">
        <TextInput
          placeholder="Buscar por título, empresa ou descrição…"
          leftSection={<IconSearch size={16} />}
          value={text}
          onChange={(e) => {
            setText(e.currentTarget.value)
            resetPage()
          }}
          style={{ flexGrow: 1, minWidth: 220 }}
        />
        <Select
          placeholder="Busca"
          clearable
          data={searches?.map((s) => ({ value: String(s.id), label: s.name })) ?? []}
          value={searchId}
          onChange={(v) => {
            setSearchId(v)
            resetPage()
          }}
        />
        <Select
          placeholder="Fonte"
          clearable
          data={sources?.map((s) => ({ value: s, label: sourceLabel(s) })) ?? []}
          value={source}
          onChange={(v) => {
            setSource(v)
            resetPage()
          }}
        />
        <Select
          placeholder="Período"
          clearable
          data={[
            { value: '1', label: 'Últimas 24h' },
            { value: '7', label: 'Últimos 7 dias' },
            { value: '30', label: 'Últimos 30 dias' },
          ]}
          value={days}
          onChange={(v) => {
            setDays(v)
            resetPage()
          }}
        />
        <Select
          placeholder="Vistas?"
          clearable
          data={[
            { value: 'unseen', label: 'Não vistas' },
            { value: 'seen', label: 'Já vistas' },
          ]}
          value={clickedFilter}
          onChange={(v) => {
            setClickedFilter(v)
            resetPage()
          }}
          w={130}
        />
        <Chip
          checked={profileOnly}
          onChange={(checked) => {
            setProfileOnly(checked)
            resetPage()
          }}
          variant="light"
          color="lime"
          icon={<IconStar size={12} />}
        >
          Só meu perfil
        </Chip>
      </Group>

      {isLoading && (
        <Center py="xl">
          <Loader />
        </Center>
      )}

      {!isLoading && data?.items.length === 0 && (
        <Card withBorder radius="md" padding="xl">
          <Text ta="center" c="dimmed">
            Nenhuma vaga encontrada com esses filtros. Rode uma busca na aba “Buscas” para
            começar a preencher o histórico.
          </Text>
        </Card>
      )}

      <Stack gap="sm">{data?.items.map((job) => <JobCard key={job.id} job={job} />)}</Stack>

      {totalPages > 1 && (
        <Group justify="center">
          <Pagination total={totalPages} value={page} onChange={setPage} />
        </Group>
      )}
    </Stack>
  )
}
