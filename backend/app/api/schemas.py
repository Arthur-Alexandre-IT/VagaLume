from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SearchFilters(BaseModel):
    """Extensível: campos novos (faixa salarial, idioma…) entram aqui sem
    quebrar clientes antigos, pois o armazenamento é JSON."""

    model_config = ConfigDict(extra="allow")

    work_models: list[str] = Field(default_factory=list)  # onsite | hybrid | remote
    location: str = "both"  # brazil | global | both
    seniorities: list[str] = Field(default_factory=list)  # junior | pleno | senior | staff

    # Filtro geográfico para vagas presenciais/híbridas: cidade central e raio
    # em km (inclui municípios vizinhos dentro do raio). Ignorado quando a
    # busca é somente home office.
    city: str | None = Field(default=None, max_length=120)
    radius_km: int | None = Field(default=None, ge=1, le=300)


class SearchBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    query: str = Field(min_length=2, max_length=500)
    keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    schedule_type: str = "none"  # none | interval | cron
    schedule_value: str | None = None
    is_active: bool = True
    notify_when_empty: bool = False


class SearchCreate(SearchBase):
    pass


class SearchUpdate(SearchBase):
    pass


class SearchOut(SearchBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
    last_run_at: datetime | None


class RunResultOut(BaseModel):
    run_id: int
    status: str
    total_found: int
    new_jobs: int
    errors: list[str]


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trigger: str
    status: str
    total_found: int
    new_jobs: int
    errors: list[str]
    started_at: datetime
    finished_at: datetime | None


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    search_id: int | None
    title: str
    company: str
    url: str
    description_summary: str
    source: str
    location: str | None
    found_at: datetime
    notified_at: datetime | None
    clicked_at: datetime | None = None
    profile_match: bool = False
    matched_skills: list[str] = Field(default_factory=list)

    @field_validator("matched_skills", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return v or []


class JobsPage(BaseModel):
    items: list[JobOut]
    total: int


class SettingsIn(BaseModel):
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    telegram_enabled: bool = False
    discord_webhook_url: str | None = None
    discord_enabled: bool = False
    # Hard skills do perfil (ex.: ["python", "spark", "bigquery"])
    hard_skills: list[str] = Field(default_factory=list)

    @field_validator("hard_skills", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return v or []


class SettingsOut(SettingsIn):
    model_config = ConfigDict(from_attributes=True)


class TestNotificationResult(BaseModel):
    telegram: bool | None = None  # None = canal não configurado
    discord: bool | None = None
