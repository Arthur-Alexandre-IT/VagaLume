"""Pós-filtro de relevância: barra vagas que as fontes retornam por busca
semântica mas que não são do domínio pedido (ex.: buscar "Engenheiro de
Dados" e receber "Engenheiro Civil" ou "Engenheiro de Software").

Funcionamento:
1. A query do usuário seleciona uma taxonomia em TAXONOMIES (pelos gatilhos).
2. Com taxonomia: o TÍTULO da vaga precisa conter ao menos um termo de
   `required` e nenhum termo de `forbidden`.
   - `required` é checado no título (não na descrição) de propósito: quase
     toda descrição de vaga menciona "dados", "software" etc.; é o título
     que define o cargo.
   - `forbidden` também só olha o título: descartar uma vaga de dados porque
     a DESCRIÇÃO diz "trabalhará ao lado do time de engenharia civil da
     construtora" seria excesso.
3. Sem taxonomia correspondente: regra genérica e mais branda — ao menos um
   termo significativo da query (ou da sua tradução em inglês) deve aparecer
   no título ou na descrição.

Os termos são comparados sem acento, sem caixa e por prefixo de palavra
("dados" casa "Dados"; "desenvolvedor" casa "Desenvolvedora"; "civil" NÃO
casa "civilization").

Para ajustar o comportamento, edite TAXONOMIES — é configuração, não código.
"""

import logging
import re
import unicodedata

from app.sources.base import RawJob
from app.sources.query import english_query, extract_tech_terms

logger = logging.getLogger(__name__)

# fmt: off
TAXONOMIES: dict[str, dict[str, list[str]]] = {
    "dados": {
        # A query do usuário ativa esta taxonomia se contiver um destes termos
        "triggers": [
            "dados", "data engineer", "data engineering", "data analyst",
            "data scientist", "analytics", "etl", "big data", "business intelligence",
        ],
        # O título da vaga deve conter pelo menos um destes
        "required": [
            "dados", "data", "analytics", "etl", "bi", "dw", "lakehouse",
            "data lake", "datalake", "machine learning", "ml",
        ],
        # Se o título contiver qualquer um destes, descarta na hora.
        # Nota: 'software' NÃO está aqui de propósito — "Software Engineer,
        # Data Platform" é vaga de dados legítima.
        "forbidden": [
            "civil", "ambiental", "mecanico", "mecanica", "eletrico", "eletrica",
            "eletricista", "agronomo", "agricola", "quimico", "quimica",
            "florestal", "sanitarista", "cartografo", "topografo",
        ],
    },
    "backend": {
        "triggers": ["backend", "back-end", "back end"],
        "required": [
            "backend", "back-end", "back end", "desenvolvedor", "developer",
            "engenheiro de software", "software engineer", "software",
            "api", "node", "python", "java", "golang", "ruby", "php", ".net", "c#",
        ],
        "forbidden": ["civil", "ambiental", "mecanico", "eletrico", "agronomo"],
    },
    "frontend": {
        "triggers": ["frontend", "front-end", "front end"],
        "required": [
            "frontend", "front-end", "front end", "desenvolvedor", "developer",
            "react", "angular", "vue", "web", "ui",
        ],
        "forbidden": ["civil", "ambiental", "mecanico", "eletrico", "agronomo"],
    },
    "devops": {
        "triggers": ["devops", "sre", "infraestrutura", "confiabilidade", "platform engineer"],
        "required": [
            "devops", "sre", "site reliability", "infra", "infraestrutura",
            "plataforma", "platform", "cloud", "kubernetes", "observabilidade",
        ],
        "forbidden": ["civil", "ambiental", "mecanico", "eletrico", "agronomo"],
    },
    "qa": {
        "triggers": ["qa", "quality assurance", "testes", "qualidade de software"],
        "required": ["qa", "quality", "qualidade", "teste", "test", "sdet"],
        "forbidden": ["civil", "ambiental", "mecanico", "eletrico", "agronomo"],
    },
    "seguranca": {
        "triggers": ["segurança da informação", "security", "cibersegurança", "pentest", "appsec"],
        "required": [
            "seguranca", "security", "ciberseguranca", "cyber", "pentest",
            "appsec", "soc", "red team", "blue team",
        ],
        "forbidden": ["civil", "ambiental", "mecanico", "eletrico", "agronomo", "vigilante", "patrimonial"],
    },
}
# fmt: on

# Palavras da query que não caracterizam o cargo na regra genérica
_GENERIC_STOPWORDS = {
    "de", "da", "do", "das", "dos", "em", "para", "com", "e", "ou", "the", "of",
    "and", "or", "junior", "pleno", "senior", "sênior", "júnior", "staff", "vaga",
    "vagas", "remoto", "remote", "hibrido", "híbrido", "presencial",
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn").casefold()


def _contains_term(text_norm: str, term: str) -> bool:
    """Termos longos casam por prefixo de palavra ('desenvolvedor' casa
    'Desenvolvedora'); termos curtos (≤3 letras, ex.: 'bi', 'qa', 'etl')
    exigem a palavra exata — senão 'bi' casaria 'bilíngue'."""
    t = _norm(term)
    if len(t) <= 3:
        return re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text_norm) is not None
    return re.search(rf"(?<!\w){re.escape(t)}\w*", text_norm) is not None


def _matches_any(text_norm: str, terms: list[str]) -> bool:
    return any(_contains_term(text_norm, t) for t in terms)


def select_taxonomy(query: str) -> str | None:
    """Nome da taxonomia ativada pela query, ou None."""
    query_norm = _norm(query)
    for name, tax in TAXONOMIES.items():
        if _matches_any(query_norm, tax["triggers"]):
            return name
    return None


def _significant_terms(query: str) -> list[str]:
    terms = [t for t in re.split(r"\W+", _norm(query)) if len(t) >= 3 and t not in _GENERIC_STOPWORDS]
    english = english_query(query)
    if english:
        terms += [t for t in re.split(r"\W+", _norm(english)) if len(t) >= 3 and t not in _GENERIC_STOPWORDS]
    return terms


def is_relevant(
    job: RawJob, query: str, taxonomy_name: str | None, tech_terms: list[str] | None = None
) -> bool:
    if tech_terms is None:
        tech_terms = extract_tech_terms(query)

    if taxonomy_name is not None:
        tax = TAXONOMIES[taxonomy_name]
        title_norm = _norm(job.title)
        if _matches_any(title_norm, tax["forbidden"]):
            return False
        if _matches_any(title_norm, tax["required"]):
            return True
        # Título inconclusivo ("Engenheiro de Software", "Analista de
        # Sistemas"...): mantém se a DESCRIÇÃO contém as tecnologias que o
        # usuário pediu — é a vaga certa com outro nome no título.
        if tech_terms:
            text_norm = _norm(f"{job.title} {job.description}")
            return all(_contains_term(text_norm, t) for t in tech_terms)
        return False

    # Regra genérica: um termo significativo da query (PT ou EN) no título
    # ou na descrição. Sem termos significativos, mantém tudo.
    terms = _significant_terms(query)
    if not terms:
        return True
    text_norm = _norm(f"{job.title} {job.description}")
    return _matches_any(text_norm, terms)


def filter_relevant(jobs: list[RawJob], query: str) -> list[RawJob]:
    """Aplica o pós-filtro de relevância. Nunca levanta exceção: em erro
    inesperado, loga e devolve a lista original (melhor vagas a mais do que
    execução quebrada)."""
    try:
        taxonomy_name = select_taxonomy(query)
        tech_terms = extract_tech_terms(query)
        kept = [job for job in jobs if is_relevant(job, query, taxonomy_name, tech_terms)]
        dropped = len(jobs) - len(kept)
        if dropped:
            logger.info(
                "Filtro de relevância (%s) descartou %d de %d vagas",
                taxonomy_name or "genérico", dropped, len(jobs),
            )
        return kept
    except Exception:  # noqa: BLE001 — filtro nunca pode derrubar a busca
        logger.exception("Falha no filtro de relevância; mantendo todas as vagas")
        return jobs
