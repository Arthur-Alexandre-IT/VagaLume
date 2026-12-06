import { Link } from 'react-router-dom'
import {
  ActionIcon,
  Badge,
  Button,
  Card,
  Center,
  Group,
  Loader,
  Menu,
  Stack,
  Text,
  Title,
  Tooltip,
} from '@mantine/core'
import { modals } from '@mantine/modals'
import {
  IconDots,
  IconEdit,
  IconPlayerPause,
  IconPlayerPlay,
  IconPlus,
  IconRocket,
  IconTrash,
} from '@tabler/icons-react'

import { useDeleteSearch, useRunSearch, useSearches, useToggleSearch } from '../api/hooks'
import type { Search } from '../api/types'
import { formatDateTime, scheduleBadge } from '../lib/labels'

function SearchCard({ search }: { search: Search }) {
  const runSearch = useRunSearch()
  const toggleSearch = useToggleSearch()
  const deleteSearch = useDeleteSearch()
  const badge = scheduleBadge(search)
  const isRunning = runSearch.isPending && runSearch.variables === search.id

  const confirmDelete = () =>
    modals.openConfirmModal({
      title: 'Remover busca',
      children: (
        <Text size="sm">
          Remover a busca <b>{search.name}</b>? O histórico de vagas já encontradas será mantido.
        </Text>
      ),
      labels: { confirm: 'Remover', cancel: 'Cancelar' },
      confirmProps: { color: 'red' },
      onConfirm: () => deleteSearch.mutate(search.id),
    })

  return (
    <Card withBorder radius="md" padding="lg">
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Stack gap={6} style={{ minWidth: 0 }}>
          <Group gap="sm" wrap="wrap">
            <Text fw={700} size="lg" truncate>
              {search.name}
            </Text>
            <Badge color={badge.color} variant="light">
              {badge.label}
            </Badge>
          </Group>
          <Text c="dimmed" size="sm" truncate>
            “{search.query}”
            {search.keywords.length > 0 && ` + ${search.keywords.join(', ')}`}
          </Text>
          <Text c="dimmed" size="xs">
            Última execução: {formatDateTime(search.last_run_at)}
          </Text>
        </Stack>

        <Group gap="xs" wrap="nowrap">
          <Tooltip label="Rodar agora">
            <Button
              size="xs"
              variant="light"
              leftSection={isRunning ? <Loader size={14} /> : <IconRocket size={16} />}
              onClick={() => runSearch.mutate(search.id)}
              disabled={runSearch.isPending}
            >
              Rodar
            </Button>
          </Tooltip>
          {search.schedule_type !== 'none' && (
            <Tooltip label={search.is_active ? 'Pausar agendamento' : 'Ativar agendamento'}>
              <ActionIcon
                variant="light"
                color={search.is_active ? 'yellow' : 'lime'}
                onClick={() => toggleSearch.mutate(search.id)}
                disabled={toggleSearch.isPending}
              >
                {search.is_active ? <IconPlayerPause size={16} /> : <IconPlayerPlay size={16} />}
              </ActionIcon>
            </Tooltip>
          )}
          <Menu position="bottom-end" withArrow>
            <Menu.Target>
              <ActionIcon variant="subtle" color="gray">
                <IconDots size={18} />
              </ActionIcon>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item component={Link} to={`/buscas/${search.id}/editar`} leftSection={<IconEdit size={16} />}>
                Editar
              </Menu.Item>
              <Menu.Item color="red" leftSection={<IconTrash size={16} />} onClick={confirmDelete}>
                Remover
              </Menu.Item>
            </Menu.Dropdown>
          </Menu>
        </Group>
      </Group>
    </Card>
  )
}

export default function SearchesPage() {
  const { data: searches, isLoading } = useSearches()

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>Minhas buscas</Title>
        <Button component={Link} to="/buscas/nova" leftSection={<IconPlus size={18} />}>
          Nova busca
        </Button>
      </Group>

      {isLoading && (
        <Center py="xl">
          <Loader />
        </Center>
      )}

      {!isLoading && (searches?.length ?? 0) === 0 && (
        <Card withBorder radius="md" padding="xl">
          <Stack align="center" gap="sm">
            <Text size="lg" fw={600}>
              Nenhuma busca criada ainda
            </Text>
            <Text c="dimmed" size="sm" ta="center">
              Crie sua primeira busca para começar a garimpar vagas. Você pode rodá-la manualmente
              ou agendar execuções recorrentes com notificação no Telegram e Discord.
            </Text>
            <Button component={Link} to="/buscas/nova" leftSection={<IconPlus size={18} />}>
              Criar busca
            </Button>
          </Stack>
        </Card>
      )}

      <Stack gap="sm">
        {searches?.map((search) => <SearchCard key={search.id} search={search} />)}
      </Stack>
    </Stack>
  )
}
