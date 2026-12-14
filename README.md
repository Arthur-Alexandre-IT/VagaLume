# 🪲 Vagalume

Buscador de vagas de tecnologia com interface web. Crie buscas com parâmetros e filtros,
rode sob demanda ou agende execuções recorrentes, e receba **apenas as vagas novas** no
Telegram e no Discord — nunca a mesma vaga duas vezes.

## Arquitetura

```
frontend (React + Mantine)  ──HTTP──▶  API REST (FastAPI)
                                           │
                                    camada de serviço
                              (busca, filtros, dedup, notificação)
                                    ▲              │
                              APScheduler          ├─▶ fontes plugáveis
                            (buscas agendadas)     │   (SerpAPI/LinkedIn, Adzuna, Jooble, RSS)
                                                   ├─▶ notificadores (Telegram, Discord)
                                                   └─▶ Supabase Postgres (SQLAlchemy + Alembic)
```

- **Modos manual e agendado compartilham o mesmo fluxo** (`search_service.run_search`):
  buscar → filtrar → deduplicar → salvar → notificar. O agendador apenas invoca essa função.
- **Deduplicação**: cada vaga tem um ID estável — `sha256(empresa + título + URL normalizada)` —
  com constraint UNIQUE no banco. URLs com parâmetros de tracking (utm_*, ref…) normalizam
  para o mesmo hash.
- **Agendamentos sobrevivem a reinícios**: a configuração fica na tabela `saved_searches`
  e os jobs são reconstruídos no startup.
- **Fontes plugáveis**: implementar `JobSource` + registrar em `sources/registry.py`.
  Cada fonte é ativada automaticamente quando sua chave de API existe no ambiente.
- **LinkedIn**: acessado como "melhor esforço" via SerpAPI (Google Jobs + `site:linkedin.com/jobs`).
  Scraping direto do LinkedIn é instável e contra os Termos de Serviço; via índice do Google
  é o caminho estável.

## Requisitos

- Docker + Docker Compose
- Um projeto no [Supabase](https://supabase.com) (plano free serve)
- Pelo menos uma chave de fonte de busca (SerpAPI recomendada)

## Instalação

### 1. Banco (Supabase)

1. Crie um projeto em [supabase.com](https://supabase.com).
2. No painel do projeto, clique em **Connect** e abra a aba **Session pooler**.
3. Copie a URI (formato `postgresql://postgres.xxxx:SENHA@aws-0-....pooler.supabase.com:5432/postgres`).

> ⚠️ Use o **Session pooler** (porta 5432). A "Direct connection" é IPv6-only e falha dentro
> de containers na maioria das redes; o "Transaction pooler" (porta 6543) não é compatível
> com conexões persistentes do SQLAlchemy.

### 2. Configuração

```bash
cp .env.example .env
# edite o .env: DATABASE_URL + pelo menos uma chave de fonte
```

Fontes disponíveis:

| Fonte | Variáveis | Onde obter |
|---|---|---|
| SerpAPI (Google Jobs + LinkedIn) | `SERPAPI_KEY` | https://serpapi.com/ (100 buscas/mês grátis) |
| Adzuna | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | https://developer.adzuna.com/ |
| Jooble | `JOOBLE_KEY` | https://jooble.org/api/about |
| Feeds RSS | `RSS_FEEDS` (URLs separadas por vírgula) | ex.: https://weworkremotely.com |

### 3. Proteger a API (recomendado)

Defina `API_TOKEN` no `.env` com um valor aleatório
(`python -c "import secrets; print(secrets.token_urlsafe(32))"`). A interface pede esse
token no primeiro acesso e guarda no navegador. Sem `API_TOKEN` a API fica aberta, o que
só é aceitável rodando em localhost. **Se você expõe o backend por túnel/domínio (para o
`PUBLIC_BASE_URL`), defina o token.** Ficam públicos apenas `/api/health` e o
redirecionador `/api/jobs/{id}/go` dos links das notificações.

### 4. Subir

```bash
docker compose up --build -d
```

- Interface: **http://localhost:5173**
- API/Swagger: http://localhost:8000/docs

As migrations rodam automaticamente no startup do backend.

## Configurando as notificações

### Telegram

1. Fale com o [@BotFather](https://t.me/BotFather) → `/newbot` → copie o **token**.
2. Envie qualquer mensagem para o seu bot (ele não pode iniciar a conversa).
3. Descubra seu **chat ID** falando com o [@userinfobot](https://t.me/userinfobot),
   ou acesse `https://api.telegram.org/bot<TOKEN>/getUpdates` e leia `message.chat.id`.
4. Na interface: **Configurações → Telegram** → cole token e chat ID, ative e salve.
5. Clique em **Enviar teste** para validar.

### Discord

1. No canal desejado: **Configurações do canal → Integrações → Webhooks → Novo webhook** → copie a URL.
2. Na interface: **Configurações → Discord** → cole a URL, ative e salve.
3. **Enviar teste** para validar.

## Usando

1. **Buscas → Nova busca**: informe cargo/stack (ex.: "Engenheiro de Dados"), palavras-chave,
   palavras a excluir e filtros (modelo de trabalho, localização, senioridade).
   - **Cidade + raio (km)**: para vagas presenciais/híbridas, defina uma cidade de referência
     (ex.: "Curitiba" ou "Curitiba, PR") e um raio em km. A busca inclui municípios vizinhos
     dentro do raio (ex.: 20 km de Curitiba cobre São José dos Pinhais, Pinhais, Colombo…),
     usando uma base offline de municípios do IBGE. Vagas presenciais/híbridas fora do raio —
     ou sem cidade identificável — são descartadas; vagas remotas não são afetadas. Se a busca
     é somente home office, o filtro é ignorado.
2. Escolha o agendamento: **somente manual**, **intervalo** (ex.: a cada 60 min) ou
   **cron** (ex.: `0 9 * * 1-5` = dias úteis às 9h no horário de Brasília; o fuso é a variável `TIMEZONE`).
3. **Rodar** dispara a busca em segundo plano; a interface acompanha até terminar e mostra o
   resultado. As vagas ficam na aba **Histórico**, e a tela de edição da busca lista as
   últimas execuções (status, créditos da SerpAPI gastos e erros de cada fonte).
4. Buscas agendadas notificam apenas o que for **novo** desde a última execução. Sem novidades,
   nada é enviado (a menos que você ative o "resumo silencioso" na busca).
5. Pause/reative o agendamento de cada busca com um clique; agendamentos sobrevivem a reinícios.
6. **Expansão de cargo**: além da sua query, o bot roda silenciosamente variações com cargos
   sinônimos ("Desenvolvedor Python" → "Engenheiro de Software Python", "Programador Python"…)
   para capturar vagas com outro nome no título; um pós-filtro de relevância garante que só
   entram vagas do domínio pedido (título compatível ou tecnologias da query na descrição).
7. **Perfil — Hard skills** (Configurações): cadastre suas tecnologias (ex.: python, spark,
   bigquery). Vagas que combinarem fortemente com elas ganham o marcador ⭐ no histórico
   (com filtro "Só meu perfil") e destaque nas notificações do Telegram/Discord.
8. **Vagas vistas**: clicar numa vaga (no histórico ou no link da notificação) marca como
   "Vista" — o card fica esmaecido com badge ✓ e o filtro "Vistas?" separa o que você já
   abriu do que ainda não. Os links das notificações passam por `PUBLIC_BASE_URL/api/jobs/{id}/go`,
   que registra o clique e redireciona para a vaga; se você abre notificações no celular,
   configure `PUBLIC_BASE_URL` com um endereço acessível de fora (túnel/domínio), senão o
   clique não chega ao servidor. Nesse caso, defina também `API_TOKEN`.
9. **Notificações que falharam são reenviadas**: se nenhum canal conseguiu entregar (Telegram
   e Discord fora do ar, token errado…), as vagas ficam pendentes e vão junto na próxima
   execução da mesma busca (até 3 dias depois de encontradas).
10. **Créditos da SerpAPI**: cada página do Google Jobs e cada busca do LinkedIn gastam
    1 crédito. Execuções agendadas buscam `SERPAPI_SCHEDULED_MAX_PAGES` página(s) (padrão 1)
    e as manuais `SERPAPI_MAX_PAGES` (padrão 3). Com `SERPAPI_MONTHLY_BUDGET` (padrão 100),
    as fontes SerpAPI pausam ao atingir o teto do mês e a execução registra o aviso. O
    consumo do mês aparece em **Configurações**. Uma execução manual com localização
    "ambos" e expansão de cargo pode gastar até ~13 créditos; prefira intervalos longos
    (ex.: a cada 6 h) nas buscas agendadas.

## Desenvolvimento (sem Docker)

Backend (requer Python 3.12):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # ou: uv venv && uv pip install -e ".[dev]"
pip install -e ".[dev]"
cp ../.env.example .env   # e edite
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Frontend (requer Node 22+):

```bash
cd frontend
npm install
npm run dev    # http://localhost:5173, com proxy /api → localhost:8000
```

### Testes

```bash
cd backend && .venv/bin/pytest      # backend
cd frontend && npm test             # frontend (Vitest)
```

Backend: deduplicação (hash estável, URLs com tracking, corrida entre execuções),
filtros (modelo de trabalho, senioridade, localização, exclusão), fontes e notificadores
(com HTTP mockado, retry e rate limit), agendamento (validação, fuso, reconciliação, recarga
após reinício), execução em segundo plano, autenticação, reenvio de notificações e cota da
SerpAPI. Frontend: cliente da API (token, 401, acompanhamento da execução) e rótulos.

O GitHub Actions (`.github/workflows/ci.yml`) roda os testes do backend, e o lint, os
testes e o build do frontend em todo push e pull request.

### Rodando com mais de um processo

O agendador roda dentro do processo da API. Com mais de um processo (`uvicorn --workers N`
ou várias réplicas), só um deles agenda: o que obtém um *advisory lock* do Postgres. Os
outros atendem só a API e assumem o agendamento se o líder cair. Edições feitas em qualquer
processo chegam ao líder em até 1 minuto (ele reconcilia os agendamentos com o banco).
No SQLite (desenvolvimento) não há eleição: rode um processo só.

## Estrutura

```
backend/
  app/
    api/        # rotas REST + schemas (FastAPI/Pydantic)
    services/   # lógica de negócio, independente da interface
    sources/    # fontes de busca plugáveis
    notifiers/  # Telegram e Discord
    db/         # modelos, repositórios, sessão (SQLAlchemy)
    core/       # config, logging, rate limiting
  alembic/      # migrations
  tests/
frontend/
  src/
    api/        # cliente HTTP + hooks (TanStack Query)
    pages/      # Buscas, Formulário, Histórico, Configurações
    lib/        # rótulos e formatação
```

## Variáveis de ambiente

| Variável | Obrigatória | Descrição |
|---|---|---|
| `DATABASE_URL` | ✅ | URI do Session Pooler do Supabase |
| `SERPAPI_KEY` | uma fonte | Chave da SerpAPI |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | uma fonte | Credenciais Adzuna |
| `JOOBLE_KEY` | uma fonte | Chave Jooble |
| `RSS_FEEDS` | uma fonte | URLs de feeds RSS separadas por vírgula |
| `LOG_LEVEL` | — | Padrão `INFO` |
| `TIMEZONE` | — | Padrão `America/Sao_Paulo`; fuso das expressões cron |
| `CORS_ORIGINS` | — | Origens extras do CORS (vírgula), se o frontend for servido de outro domínio |
| `SOURCE_RATE_LIMIT_PER_MINUTE` | — | Padrão `20` requisições/min por fonte |
| `SERPAPI_MAX_PAGES` | — | Padrão `3` páginas por consulta no Google Jobs (1 crédito SerpAPI cada) |
| `QUERY_EXPANSION_LIMIT` | — | Padrão `3` buscas extras por expansão de cargo (`0` desliga) |
| `API_TOKEN` | recomendada | Token de acesso à API/interface; vazio = API aberta (só para localhost) |
| `SERPAPI_SCHEDULED_MAX_PAGES` | — | Padrão `1` página por consulta nas execuções agendadas |
| `SERPAPI_MONTHLY_BUDGET` | — | Padrão `100` créditos SerpAPI por mês (UTC); `0` = sem limite |
| `PUBLIC_BASE_URL` | — | Padrão `http://localhost:8000`; base dos links de notificação que marcam a vaga como vista (vazio = links diretos, sem rastreio) |

Tokens do Telegram/Discord **não** vão no `.env` — são configurados pela interface
(ficam no banco, na tabela `user_settings`). A API nunca devolve esses valores em texto
puro: a tela mostra só os 4 últimos caracteres; deixar o campo vazio ao salvar mantém o
valor guardado.
