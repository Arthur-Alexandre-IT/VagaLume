import { useEffect } from 'react'
import {
  Alert,
  Button,
  Card,
  Group,
  Loader,
  PasswordInput,
  Progress,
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
  IconCoins,
  IconDeviceFloppy,
  IconInfoCircle,
  IconUserStar,
} from '@tabler/icons-react'

import { useSaveSettings, useSerpApiUsage, useSettings, useTestNotifications } from '../api/hooks'
import type { SettingsPayload } from '../api/types'

// Os campos de segredo (token do bot, webhook) começam VAZIOS: a API nunca
// devolve o valor salvo, só uma máscara (••••últimos4). Vazio ao salvar =
// manter o que está no servidor; o botão "Remover" apaga.
const EMPTY: SettingsPayload = {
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
  const usage = useSerpApiUsage()

  const form = useForm<SettingsPayload>({ initialValues: EMPTY })

  useEffect(() => {
    if (data) {
      form.setValues({
        telegram_bot_token: '',
        telegram_chat_id: data.telegram_chat_id ?? '',
        telegram_enabled: data.telegram_enabled,
        discord_webhook_url: '',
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

  const toPayload = (values: SettingsPayload): SettingsPayload => ({
    ...values,
    // segredo vazio = null = manter o valor salvo no servidor
    telegram_bot_token: values.telegram_bot_token?.trim() || null,
    telegram_chat_id: values.telegram_chat_id || null,
    discord_webhook_url: values.discord_webhook_url?.trim() || null,
  })

  const handleSubmit = form.onSubmit((values) => saveSettings.mutate(toPayload(values)))

  const removeSecret = (field: 'telegram_bot_token' | 'discord_webhook_url') => {
    const enabledField = field === 'telegram_bot_token' ? 'telegram_enabled' : 'discord_enabled'
    form.setFieldValue(field, '')
    form.setFieldValue(enabledField, false)
    saveSettings.mutate({ ...toPayload(form.getValues()), [field]: '', [enabledField]: false })
  }

  const savedHint = (masked: string | null | undefined) =>
    masked ? `Salvo (${masked}) — deixe vazio para manter` : undefined

  const used = usage.data?.credits_used ?? 0
  const budget = usage.data?.monthly_budget ?? 0
  const usagePct = budget > 0 ? Math.min(100, Math.round((used / budget) * 100)) : 0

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
                placeholder={savedHint(data?.telegram_bot_token) ?? '123456789:ABC-DEF…'}
                {...form.getInputProps('telegram_bot_token')}
              />
              {data?.telegram_bot_token_set && (
                <Group justify="flex-end" mt={-8}>
                  <Button size="compact-xs" variant="subtle" color="red" onClick={() => removeSecret('telegram_bot_token')}>
                    Remover token salvo
                  </Button>
                </Group>
              )}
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
                placeholder={savedHint(data?.discord_webhook_url) ?? 'https://discord.com/api/webhooks/…'}
                {...form.getInputProps('discord_webhook_url')}
              />
              {data?.discord_webhook_url_set && (
                <Group justify="flex-end" mt={-8}>
                  <Button size="compact-xs" variant="subtle" color="red" onClick={() => removeSecret('discord_webhook_url')}>
                    Remover webhook salvo
                  </Button>
                </Group>
              )}
              <Switch
                label="Enviar notificações pelo Discord"
                {...form.getInputProps('discord_enabled', { type: 'checkbox' })}
              />
            </Stack>
          </Card>

          {usage.data && (
            <Card withBorder radius="md" padding="lg">
              <Stack gap="xs">
                <Group gap="xs">
                  <IconCoins size={22} color="var(--mantine-color-firefly-5)" />
                  <Title order={4}>Consumo da SerpAPI (este mês)</Title>
                </Group>
                {budget > 0 ? (
                  <>
                    <Group justify="space-between">
                      <Text size="sm">
                        {used} de {budget} créditos
                      </Text>
                      <Text size="sm" c="dimmed">
                        {usagePct}%
                      </Text>
                    </Group>
                    <Progress value={usagePct} color={usagePct >= 90 ? 'red' : usagePct >= 70 ? 'yellow' : 'lime'} />
                  </>
                ) : (
                  <Text size="sm">{used} créditos usados (sem limite configurado)</Text>
                )}
                <Text size="xs" c="dimmed">
                  Cada página do Google Jobs e cada busca do LinkedIn gastam 1 crédito. Execuções agendadas
                  buscam {usage.data.scheduled_max_pages} página(s) e as manuais {usage.data.manual_max_pages}.
                  Ao atingir o limite (SERPAPI_MONTHLY_BUDGET), Google Jobs e LinkedIn pausam até o mês seguinte.
                </Text>
              </Stack>
            </Card>
          )}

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
