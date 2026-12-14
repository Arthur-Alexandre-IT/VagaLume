import { lazy, Suspense } from 'react'
import { NavLink as RouterNavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import {
  ActionIcon,
  AppShell,
  Burger,
  Center,
  Group,
  Loader,
  NavLink,
  Text,
  Tooltip,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconBug,
  IconHistory,
  IconMoon,
  IconSearch,
  IconSettings,
  IconSun,
} from '@tabler/icons-react'

// Cada tela vira um chunk próprio, carregado sob demanda (bundle inicial menor)
const SearchesPage = lazy(() => import('./pages/SearchesPage'))
const SearchFormPage = lazy(() => import('./pages/SearchFormPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))

// Estrutura de rotas extensível: para uma tela nova, adicione um item aqui
// e uma <Route> abaixo — o layout e a navegação se ajustam sozinhos.
const NAV_ITEMS = [
  { to: '/buscas', label: 'Buscas', icon: IconSearch },
  { to: '/historico', label: 'Histórico', icon: IconHistory },
  { to: '/configuracoes', label: 'Configurações', icon: IconSettings },
]

export default function App() {
  const [opened, { toggle, close }] = useDisclosure()
  const { colorScheme, toggleColorScheme } = useMantineColorScheme()
  const location = useLocation()

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{ width: 240, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="lg"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <IconBug size={28} color="var(--mantine-color-firefly-5)" />
            <Text size="xl" fw={800}>
              Vaga<Text span c="firefly.5" inherit>lume</Text>
            </Text>
          </Group>
          <Tooltip label={colorScheme === 'dark' ? 'Tema claro' : 'Tema escuro'}>
            <ActionIcon variant="subtle" color="gray" size="lg" onClick={toggleColorScheme}>
              {colorScheme === 'dark' ? <IconSun size={20} /> : <IconMoon size={20} />}
            </ActionIcon>
          </Tooltip>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            component={RouterNavLink}
            to={item.to}
            label={item.label}
            leftSection={<item.icon size={18} />}
            active={location.pathname.startsWith(item.to)}
            onClick={close}
            variant="light"
            style={{ borderRadius: 'var(--mantine-radius-md)' }}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>
        <Suspense
          fallback={
            <Center py="xl">
              <Loader />
            </Center>
          }
        >
          <Routes>
          <Route path="/" element={<Navigate to="/buscas" replace />} />
          <Route path="/buscas" element={<SearchesPage />} />
          <Route path="/buscas/nova" element={<SearchFormPage />} />
          <Route path="/buscas/:id/editar" element={<SearchFormPage />} />
          <Route path="/historico" element={<HistoryPage />} />
          <Route path="/configuracoes" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/buscas" replace />} />
          </Routes>
        </Suspense>
      </AppShell.Main>
    </AppShell>
  )
}
