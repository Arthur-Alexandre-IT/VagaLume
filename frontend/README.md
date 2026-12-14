# Vagalume — frontend

Interface web do Vagalume: React 19 + Mantine 9 + TanStack Query, empacotada com Vite.
Consome a API REST do backend em `/api` (em dev, o Vite faz proxy para
`http://localhost:8000`; em produção, o nginx do `Dockerfile`).

## Comandos

```bash
npm ci            # instala as dependências (Node 22+)
npm run dev       # http://localhost:5173
npm run lint      # oxlint
npm test          # Vitest
npm run build     # checagem de tipos + build de produção em dist/
```

Para apontar o proxy de dev para outro backend: `VITE_API_URL=http://host:8000 npm run dev`.

## Estrutura

```
src/
  api/          cliente HTTP (token de acesso, 401, polling da execução) e hooks
  components/   AuthGate (pede o API_TOKEN quando o backend exige)
  pages/        Buscas, Formulário de busca, Histórico, Configurações
  lib/          rótulos e formatação
```

Para criar uma tela nova: adicione o item em `NAV_ITEMS` e a `<Route>` em `src/App.tsx`
(com `lazy()`, para virar um chunk próprio).
