"""Filtros aplicados sobre as vagas cruas, após a coleta nas fontes.

Filosofia: as fontes já recebem os parâmetros e restringem a busca no que
conseguem; aqui aplicamos uma segunda camada textual. Quando um atributo não
é detectável no texto (ex.: a vaga não diz o modelo de trabalho), a vaga é
MANTIDA — descartar por falta de informação faria perder vagas boas.
Palavras de exclusão, por outro lado, são sempre eliminatórias.
"""

import re
import unicodedata

from app.sources.base import RawJob

_WORK_MODEL_PATTERNS: dict[str, re.Pattern] = {
    "remote": re.compile(r"\b(remoto|remota|remote|home\s*office|anywhere|trabalho\s+a\s+dist[aâ]ncia)\b", re.I),
    "hybrid": re.compile(r"\b(h[ií]brido|h[ií]brida|hybrid)\b", re.I),
    "onsite": re.compile(r"\b(presencial|on[-\s]?site|in[-\s]?office|escrit[oó]rio)\b", re.I),
}

_SENIORITY_PATTERNS: dict[str, re.Pattern] = {
    "junior": re.compile(r"\b(j[uú]nior|jr\.?|entry[-\s]?level|est[aá]gio|estagi[aá]rio|trainee|intern)\b", re.I),
    "pleno": re.compile(r"\b(pleno|pl\.?|mid[-\s]?level|middle|intermedi[aá]rio)\b", re.I),
    "senior": re.compile(r"\b(s[eê]nior|sr\.?|senior)\b", re.I),
    "staff": re.compile(r"\b(staff|principal|especialista|specialist|distinguished)\b", re.I),
}

_BRAZIL_PATTERN = re.compile(
    r"\b(brasil|brazil|s[aã]o\s+paulo|rio\s+de\s+janeiro|belo\s+horizonte|curitiba|porto\s+alegre|"
    r"recife|fortaleza|salvador|bras[ií]lia|florian[oó]polis|campinas|goi[aâ]nia|manaus|latam|"
    r"remote\s*[-–]?\s*br|br\s+remote)\b",
    re.I,
)


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _job_text(job: RawJob) -> str:
    return f"{job.title} {job.description} {job.location or ''}"


# Hierarquia de detecção: menções a "híbrido" ou "presencial" descrevem o
# regime real da vaga e vencem menções soltas a home office ("possibilidade
# de home office às sextas") — que marcariam a vaga como remota e a fariam
# burlar o filtro geográfico. Remoto só quando é o único sinal presente.
_WORK_MODEL_PRIORITY = ("hybrid", "onsite", "remote")


def detect_work_model(job: RawJob) -> str | None:
    if job.work_model:
        return job.work_model
    text = _job_text(job)
    for model in _WORK_MODEL_PRIORITY:
        if _WORK_MODEL_PATTERNS[model].search(text):
            return model
    return None


def detect_seniority(job: RawJob) -> str | None:
    # Título pesa mais que descrição: "vaga sênior" no título é confiável;
    # a descrição costuma citar vários níveis ("trabalhará com devs seniors...").
    for level, pattern in _SENIORITY_PATTERNS.items():
        if pattern.search(job.title):
            return level
    return None


def matches_exclude_keywords(job: RawJob, exclude_keywords: list[str]) -> bool:
    """Exclusão por palavra/frase EXATA (fronteira de palavra): excluir
    "java" não pode descartar vagas de "javascript"."""
    if not exclude_keywords:
        return False
    text = _strip_accents(_job_text(job)).casefold()
    for kw in exclude_keywords:
        kw_norm = _strip_accents(kw).casefold().strip()
        if kw_norm and re.search(rf"(?<!\w){re.escape(kw_norm)}(?!\w)", text):
            return True
    return False


def matches_work_models(job: RawJob, work_models: list[str]) -> bool:
    if not work_models:
        return True
    detected = detect_work_model(job)
    if detected is None:
        return True  # não detectável → mantém
    return detected in work_models


def matches_seniorities(job: RawJob, seniorities: list[str]) -> bool:
    if not seniorities:
        return True
    detected = detect_seniority(job)
    if detected is None:
        return True  # não detectável → mantém
    return detected in seniorities


def matches_city_radius(job: RawJob, allowed_cities: list[str]) -> bool:
    """Filtro de cidade + raio, estrito por natureza: quando ativo, vagas
    presenciais/híbridas precisam mencionar uma das cidades permitidas
    (a central ou uma vizinha dentro do raio).

    Vagas detectadas como remotas passam direto — para quem trabalha de casa,
    a cidade da vaga não importa. Vagas sem nenhuma cidade detectável são
    descartadas: uma vaga presencial que o usuário não sabe onde fica não
    atende a uma busca com raio definido.
    """
    if not allowed_cities:
        return True
    if detect_work_model(job) == "remote":
        return True
    text = _strip_accents(_job_text(job)).casefold()
    for city in allowed_cities:
        needle = _strip_accents(city).casefold()
        if re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", text):
            return True
    return False


def matches_location(job: RawJob, location: str) -> bool:
    if location in ("", "both", None):
        return True
    has_location_info = bool(job.location) or _BRAZIL_PATTERN.search(_job_text(job)) is not None
    if not has_location_info:
        return True  # não detectável → mantém
    is_brazil = _BRAZIL_PATTERN.search(_job_text(job)) is not None
    if location == "brazil":
        # Vagas remotas sem país explícito também servem para quem está no Brasil
        return is_brazil or detect_work_model(job) == "remote"
    if location == "global":
        return True
    return True


def apply_filters(
    jobs: list[RawJob],
    *,
    exclude_keywords: list[str] | None = None,
    work_models: list[str] | None = None,
    location: str = "both",
    seniorities: list[str] | None = None,
    allowed_cities: list[str] | None = None,
) -> list[RawJob]:
    exclude_keywords = exclude_keywords or []
    work_models = work_models or []
    seniorities = seniorities or []
    allowed_cities = allowed_cities or []
    return [
        job
        for job in jobs
        if not matches_exclude_keywords(job, exclude_keywords)
        and matches_work_models(job, work_models)
        and matches_seniorities(job, seniorities)
        and matches_location(job, location)
        and matches_city_radius(job, allowed_cities)
    ]
