# Vagalume — guia para quem mexe no código

Buscador de vagas de tecnologia: buscas salvas (manual ou agendada) → fontes de vagas →
filtros → deduplicação → histórico → notificação no Telegram/Discord. A especificação
original do produto está em `docs/especificacao-original.md`; o README explica instalação
e uso.

## Arquitetura (resumo)

- `backend/` — FastAPI + SQLAlchemy async + Alembic + APScheduler, Python 3.12.
  - `app/services/search_service.py`: **o único fluxo de execução** (buscar → filtrar →
    deduplicar → salvar → notificar). API ("Rodar agora", em segundo plano) e agendador
    chamam a mesma função. Não duplique esse fluxo.
  - `app/sources/`: fontes plugáveis (`JobSource`) registradas em `registry.py`; cada uma
    liga sozinha quando a chave existe no ambiente. Toda requisição à SerpAPI passa por
    `SearchParams.take_serpapi_credit()` (orçamento mensal).
  - `app/notifiers/`: Telegram e Discord. `send_jobs` nunca levanta exceção; retry só em
    rede/429/5xx (`notifiers/base.py`).
  - `app/services/scheduler_service.py` + `leader.py`: só um processo agenda (advisory lock
    no Postgres) e ele reconcilia os jobs com o banco a cada minuto.
  - `app/db/repositories.py`: todo acesso a dados. Serviços não montam queries.
  - Rotas em `app/api/routes/`; tudo exige `API_TOKEN` quando definido, menos
    `/api/health` e `/api/jobs/{id}/go`.
- `frontend/` — React 19 + Mantine 9 + TanStack Query + Vite, Node 22.
  - `src/api/client.ts`: cliente HTTP (token, 401, `runSearchAndWait`); `hooks.ts`: queries.
  - Telas em `src/pages/`, carregadas sob demanda (`React.lazy` em `App.tsx`).

## Regras que não podem quebrar

- **Dedup**: a mesma vaga nunca é salva nem notificada duas vezes (UNIQUE
  `user_id+dedup_hash` e `user_id+company_title_key`). Vaga reencontrada por outra busca só
  ganha vínculo em `job_searches`.
- Segredos (token do bot, webhook) nunca saem da API em texto puro.
- Mudou modelo? Crie migration nova em `backend/alembic/versions/` (numeração sequencial)
  e teste `alembic upgrade head` e `downgrade`.
- Textos de interface e mensagens em português.

## Comandos

```bash
# backend
cd backend && pip install -e ".[dev]" && pytest -q
DATABASE_URL=sqlite:///./dev.db alembic upgrade head
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm ci && npm run lint && npm test && npm run build
npm run dev   # http://localhost:5173, proxy /api → :8000
```

A CI (`.github/workflows/ci.yml`) roda tudo isso em cada PR.
