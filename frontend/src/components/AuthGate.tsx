import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Alert, Button, Card, Center, Loader, PasswordInput, Stack, Text, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { IconAlertTriangle, IconLock } from '@tabler/icons-react'

import { api, getToken, setToken, UNAUTHORIZED_EVENT } from '../api/client'

/**
 * Se o backend exige token (API_TOKEN definido), pede o token uma vez e
 * guarda no navegador. Um 401 em qualquer chamada (token trocado no
 * servidor) traz esta tela de volta.
 */
export default function AuthGate({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, staleTime: Infinity })
  const [hasToken, setHasToken] = useState(() => Boolean(getToken()))

  useEffect(() => {
    const onUnauthorized = () => setHasToken(false)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  if (health.isLoading) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }

  // Sem resposta do /health: deixa a app abrir e mostrar os erros normais
  if (!health.data?.auth_required || hasToken) return <>{children}</>

  return (
    <TokenForm
      onSuccess={() => {
        setHasToken(true)
        queryClient.invalidateQueries()
      }}
    />
  )
}

function TokenForm({ onSuccess }: { onSuccess: () => void }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [checking, setChecking] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const token = value.trim()
    if (!token) return
    setChecking(true)
    setError(null)
    try {
      await api.checkToken(token)
      setToken(token)
      onSuccess()
    } catch {
      setError('Token inválido. Use o valor de API_TOKEN do .env do servidor.')
    } finally {
      setChecking(false)
    }
  }

  return (
    <Center h="100vh" p="md">
      <Card withBorder radius="md" padding="xl" w={420}>
        <form onSubmit={submit}>
          <Stack gap="md">
            <Stack gap={4} align="center">
              <IconLock size={32} color="var(--mantine-color-firefly-5)" />
              <Title order={3}>Vagalume</Title>
              <Text size="sm" c="dimmed" ta="center">
                Este servidor exige um token de acesso.
              </Text>
            </Stack>
            <PasswordInput
              label="Token de acesso"
              description="O valor de API_TOKEN no .env do servidor"
              value={value}
              onChange={(e) => setValue(e.currentTarget.value)}
              autoFocus
            />
            {error && (
              <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />}>
                {error}
              </Alert>
            )}
            <Button type="submit" loading={checking} fullWidth>
              Entrar
            </Button>
          </Stack>
        </form>
      </Card>
    </Center>
  )
}
