import { useEffect } from 'react'
import {
  Alert,
  Button,
  Card,
  Group,
  Loader,
  PasswordInput,
  Stack,
  Switch,
  TagsInput,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import {
  IconBellRinging,
  IconBrandDiscord,
  IconBrandTelegram,
  IconDeviceFloppy,
  IconInfoCircle,
  IconUserStar,
} from '@tabler/icons-react'

import { useSaveSettings, useSettings, useTestNotifications } from '../api/hooks'
import type { Settings } from '../api/types'

const EMPTY: Settings = {
  telegram_bot_token: '',
  telegram_chat_id: '',
  telegram_enabled: false,
  discord_webhook_url: '',
  discord_enabled: false,
  hard_skills: [],
}

export default function SettingsPage() {
  const { data, isLoading } = useSettings()
  const saveSettings = useSaveSettings()
  const testNotifications = useTestNotifications()

  const form = useForm<Settings>({ initialValues: EMPTY })

  useEffect(() => {
    if (data) {
      form.setValues({
        telegram_bot_token: data.telegram_bot_token ?? '',
        telegram_chat_id: data.telegram_chat_id ?? '',
        telegram_enabled: data.telegram_enabled,
        discord_webhook_url: data.discord_webhook_url ?? '',
        discord_enabled: data.discord_enabled,
        hard_skills: data.hard_skills ?? [],
      })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data])

  if (isLoading) {
    return (
      <Group justify="center" py="xl">
        <Loader />
      </Group>
    )
  }

  const handleSubmit = form.onSubmit((values) => {
    saveSettings.mutate({
      ...values,
      telegram_bot_token: values.telegram_bot_token || null,
      telegram_chat_id: values.telegram_chat_id || null,
      discord_webhook_url: values.discord_webhook_url || null,
    })
  })

  return (
    <Stack gap="lg" maw={720}>
      <Title order={2}>Configurações</Title>

      <form onSubmit={handleSubmit}>
        <Stack gap="lg">
          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Group gap="xs">
                <IconUserStar size={22} color="var(--mantine-color-firefly-5)" />
                <Title order={4}>Perfil — Hard skills</Title>
              </Group>
              <TagsInput
                label="Suas tecnologias e ferramentas"
                description="Pressione Enter para adicionar. Vagas que combinarem bastante com essas skills ganham o marcador ⭐ no histórico e nas notificações."
                placeholder="python, javascript, bigquery…"
                {...form.getInputProps('hard_skills')}
              />
            </Stack>
          </Card>

          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Group gap="xs">
                <IconBrandTelegram size={22} color="#26A5E4" />
                <Title order={4}>Telegram</Title>
              </Group>
              <PasswordInput
                label="Token do bot"
                description="Crie um bot com o @BotFather e cole o token aqui"
                placeholder="123456789:ABC-DEF…"
                {...form.getInputProps('telegram_bot_token')}
              />
              <TextInput
                label="Chat ID"
                description="ID do chat/grupo que receberá as vagas (o @userinfobot mostra o seu)"
                placeholder="123456789"
                {...form.getInputProps('telegram_chat_id')}
              />
              <Switch
                label="Enviar notificações pelo Telegram"
                {...form.getInputProps('telegram_enabled', { type: 'checkbox' })}
              />
            </Stack>
          </Card>

          <Card withBorder radius="md" padding="lg">
            <Stack gap="md">
              <Group gap="xs">
                <IconBrandDiscord size={22} color="#5865F2" />
                <Title order={4}>Discord</Title>
              </Group>
              <PasswordInput
                label="URL do webhook"
                description="No canal: Configurações → Integrações → Webhooks → Novo webhook"
                placeholder="https://discord.com/api/webhooks/…"
                {...form.getInputProps('discord_webhook_url')}
              />
              <Switch
                label="Enviar notificações pelo Discord"
                {...form.getInputProps('discord_enabled', { type: 'checkbox' })}
              />
            </Stack>
          </Card>

          <Alert variant="light" color="blue" icon={<IconInfoCircle size={16} />}>
            As chaves das fontes de busca (SerpAPI, Adzuna, Jooble, feeds RSS) são configuradas por
            variáveis de ambiente no servidor — veja o README.
          </Alert>

          <Group justify="flex-end">
            <Button
              variant="light"
              leftSection={<IconBellRinging size={18} />}
              onClick={() => testNotifications.mutate()}
              loading={testNotifications.isPending}
            >
              Enviar teste
            </Button>
            <Button type="submit" leftSection={<IconDeviceFloppy size={18} />} loading={saveSettings.isPending}>
              Salvar
            </Button>
          </Group>
          <Text size="xs" c="dimmed" ta="right">
            Salve antes de testar — o teste usa os valores já salvos.
          </Text>
        </Stack>
      </form>
    </Stack>
  )
}
