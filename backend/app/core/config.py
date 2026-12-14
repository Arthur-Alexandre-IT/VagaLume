from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Use a URI do "Session Pooler" do Supabase (o host direto e o pooler em modo
    # transação não são compatíveis com conexões persistentes do SQLAlchemy/APScheduler).
    database_url: str = "sqlite+aiosqlite:///./vagalume.db"

    log_level: str = "INFO"

    # Fuso em que as expressões cron das buscas são interpretadas
    timezone: str = "America/Sao_Paulo"

    # Origens extras liberadas no CORS (vírgula), além de localhost:5173.
    # Só é preciso se o frontend for servido de outro domínio.
    cors_origins: str = ""
    api_prefix: str = "/api"

    # Fontes — a fonte só é ativada se a chave correspondente estiver presente
    serpapi_key: str | None = None
    adzuna_app_id: str | None = None
    adzuna_app_key: str | None = None
    jooble_key: str | None = None
    rss_feeds: str = ""  # URLs separadas por vírgula

    # Rate limiting (requisições por minuto, por fonte)
    source_rate_limit_per_minute: int = 20

    # Páginas por consulta no Google Jobs (~10 vagas/página). Cada página
    # consome 1 crédito da SerpAPI — no plano free (100/mês), 3 páginas por
    # execução esgotam rápido com agendamentos frequentes.
    serpapi_max_pages: int = 3

    # Páginas da query principal nas execuções AGENDADAS. Uma busca recorrente
    # só precisa das vagas mais recentes (a 1ª página já vem ordenada por
    # relevância/recência); manual continua usando SERPAPI_MAX_PAGES.
    serpapi_scheduled_max_pages: int = 1

    # Orçamento mensal de créditos da SerpAPI (mês do calendário, UTC). Ao
    # atingir, as fontes SerpAPI param de requisitar até o mês seguinte e a
    # execução registra o aviso. 0 = sem limite. O plano grátis dá ~100/mês.
    serpapi_monthly_budget: int = 100

    # Quantas buscas EXTRAS a expansão de cargo gera além da original
    # (ex.: "Desenvolvedor Python" → +"Engenheiro de Software Python"...).
    # 0 desliga a expansão.
    query_expansion_limit: int = 3

    # URL pública do backend, usada para os links das NOTIFICAÇÕES passarem
    # pelo redirecionador que marca a vaga como clicada
    # (ex.: http://localhost:8000, ou seu domínio/túnel se acessar do celular).
    # Vazio = links diretos nas notificações, sem rastreamento de clique.
    public_base_url: str = "http://localhost:8000"

    # Token de acesso à API. Com ele definido, toda rota /api exige
    # "Authorization: Bearer <token>" (a interface pede o token uma vez e
    # guarda no navegador). Exceções públicas: /api/health e o redirecionador
    # /api/jobs/{id}/go dos links das notificações. Vazio = API aberta
    # (só aceitável rodando em localhost, sem túnel/domínio público).
    api_token: str = ""

    @property
    def async_database_url(self) -> str:
        """Normaliza a URL para o driver async correto."""
        url = self.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("sqlite://"):
            url = url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """URL síncrona equivalente (usada pelo Alembic). psycopg v3 atende sync e async."""
        return self.async_database_url.replace("+aiosqlite", "")

    @property
    def cors_origin_list(self) -> list[str]:
        defaults = ["http://localhost:5173", "http://127.0.0.1:5173"]
        extra = [u.strip().rstrip("/") for u in self.cors_origins.split(",") if u.strip()]
        return defaults + [u for u in extra if u not in defaults]

    @property
    def rss_feed_list(self) -> list[str]:
        return [u.strip() for u in self.rss_feeds.split(",") if u.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
