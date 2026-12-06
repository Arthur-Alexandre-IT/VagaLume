"""Composição textual de queries a partir dos parâmetros do usuário."""

import re

from app.sources.base import SearchParams

# Tradução PT→EN dos termos de cargo mais comuns, usada nas requisições
# "global" das fontes: uma vaga anunciada como "Data Engineer" nunca seria
# encontrada pela query "Engenheiro de Dados". Frases mais longas primeiro,
# para "engenheiro de dados" ganhar de "dados".
_PT_EN_TERMS: dict[str, str] = {
    "engenheiro de dados": "data engineer",
    "engenharia de dados": "data engineering",
    "cientista de dados": "data scientist",
    "analista de dados": "data analyst",
    "análise de dados": "data analysis",
    "engenheiro de software": "software engineer",
    "engenharia de software": "software engineering",
    "arquiteto de dados": "data architect",
    "arquiteto de soluções": "solutions architect",
    "aprendizado de máquina": "machine learning",
    "inteligência artificial": "artificial intelligence",
    "segurança da informação": "information security",
    "banco de dados": "database",
    "desenvolvedor front-end": "frontend developer",
    "desenvolvedor frontend": "frontend developer",
    "desenvolvedor back-end": "backend developer",
    "desenvolvedor backend": "backend developer",
    "desenvolvedor full stack": "full stack developer",
    "desenvolvedor mobile": "mobile developer",
    "desenvolvedora": "developer",
    "desenvolvedor": "developer",
    "programador": "programmer",
    "analista de qa": "qa analyst",
    "qualidade de software": "software quality",
    "confiabilidade": "reliability",
    "sênior": "senior",
    "pleno": "mid-level",
    "júnior": "junior",
    "estágio": "internship",
    "estagiário": "intern",
    "vaga": "job",
    "remoto": "remote",
}

_PT_EN_ORDERED = sorted(_PT_EN_TERMS.items(), key=lambda kv: len(kv[0]), reverse=True)


def english_query(query: str) -> str | None:
    """Traduz o termo de busca para inglês pelo dicionário de cargos.
    Retorna None quando a tradução não muda nada (query já em inglês ou
    sem termos conhecidos) — o chamador então não duplica a requisição."""
    result = query
    for pt, en in _PT_EN_ORDERED:
        result = re.sub(rf"(?<!\w){re.escape(pt)}(?!\w)", en, result, flags=re.IGNORECASE)
    result = re.sub(r"\s+", " ", result).strip()
    return result if result.casefold() != query.casefold() else None

_SENIORITY_QUERY_TERMS = {
    "junior": "júnior",
    "pleno": "pleno",
    "senior": "sênior",
    "staff": "staff OR principal",
}

_WORK_MODEL_QUERY_TERMS = {
    "remote": "remoto OR \"home office\" OR remote",
    "hybrid": "híbrido OR hybrid",
    "onsite": "presencial",
}


# ============== Expansão de queries ==============
# O usuário busca "Desenvolvedor Python", mas a vaga certa pode se chamar
# "Engenheiro de Software" (com Python na descrição). A expansão gera buscas
# alternativas trocando o CARGO por sinônimos e mantendo o resto da query
# (tecnologias, senioridade) — as fontes rodam todas silenciosamente.
# Para ajustar, edite os dicionários: é configuração, não código.

# Cargo detectado na query → cargos alternativos. Frases mais específicas
# vêm primeiro na checagem (ordenação por tamanho), para "desenvolvedor
# backend" não cair na regra genérica de "desenvolvedor".
ROLE_SYNONYMS: dict[str, list[str]] = {
    "engenheiro de dados": ["arquiteto de dados", "analytics engineer", "data engineer"],
    "cientista de dados": ["data scientist", "especialista em machine learning"],
    "analista de dados": ["data analyst", "analista de business intelligence"],
    "desenvolvedor backend": ["engenheiro de software backend", "programador backend", "backend developer"],
    "desenvolvedor back-end": ["engenheiro de software backend", "programador backend", "backend developer"],
    "desenvolvedor frontend": ["engenheiro frontend", "programador frontend", "frontend developer"],
    "desenvolvedor front-end": ["engenheiro frontend", "programador frontend", "frontend developer"],
    "desenvolvedor full stack": ["engenheiro full stack", "desenvolvedor fullstack", "full stack developer"],
    "desenvolvedor mobile": ["engenheiro mobile", "mobile developer"],
    "engenheiro de software": ["desenvolvedor", "desenvolvedor de software", "software engineer"],
    "desenvolvedor": ["engenheiro de software", "desenvolvedor backend", "programador"],
    "programador": ["desenvolvedor", "engenheiro de software"],
    "devops": ["engenheiro devops", "sre", "engenheiro de plataforma"],
    "analista de testes": ["analista de qualidade", "engenheiro de testes", "qa"],
}

# Tecnologias reconhecidas na query — usadas para (a) manter o contexto nas
# queries expandidas e (b) validar na DESCRIÇÃO vagas cujo título é genérico
TECH_TERMS: frozenset[str] = frozenset({
    "python", "django", "flask", "fastapi", "pandas", "pyspark",
    "java", "spring", "kotlin", "scala",
    "javascript", "typescript", "node", "node.js", "nodejs", "nestjs", "express",
    "react", "next.js", "nextjs", "angular", "vue", "svelte",
    "golang", "go", "rust", "ruby", "rails", "php", "laravel", "c#", ".net", "dotnet",
    "swift", "flutter", "android", "ios", "react native",
    "sql", "postgres", "postgresql", "mysql", "mongodb", "redis",
    "spark", "airflow", "kafka", "dbt", "databricks", "snowflake", "hadoop", "flink",
    "aws", "azure", "gcp", "kubernetes", "docker", "terraform", "ansible",
    "machine learning", "deep learning", "nlp", "llm",
})

_ROLES_BY_LENGTH = sorted(ROLE_SYNONYMS, key=len, reverse=True)


def split_role(query: str) -> tuple[str | None, str]:
    """Separa a query em (cargo reconhecido, resto). Ex.:
    'Desenvolvedor Python Sênior' → ('desenvolvedor', 'Python Sênior')."""
    for role in _ROLES_BY_LENGTH:
        match = re.search(rf"(?<!\w){re.escape(role)}(?!\w)", query, flags=re.IGNORECASE)
        if match:
            rest = (query[: match.start()] + " " + query[match.end():]).strip()
            return role, re.sub(r"\s+", " ", rest)
    return None, query


def expand_queries(query: str, limit: int = 3) -> list[str]:
    """Query original + até `limit` variantes com cargos sinônimos.
    Sem cargo reconhecido, retorna só a original."""
    queries = [query]
    if limit <= 0:
        return queries
    role, rest = split_role(query)
    if role is None:
        return queries
    seen = {query.casefold()}
    for synonym in ROLE_SYNONYMS[role]:
        variant = f"{synonym} {rest}".strip()
        if variant.casefold() not in seen:
            queries.append(variant)
            seen.add(variant.casefold())
        if len(queries) - 1 >= limit:
            break
    return queries


def extract_tech_terms(text: str) -> list[str]:
    """Tecnologias conhecidas presentes no texto (ex.: da query do usuário)."""
    found = []
    lowered = text.casefold()
    for term in TECH_TERMS:
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", lowered):
            found.append(term)
    # remove termos contidos em outros já achados ("node" dentro de "node.js")
    return [t for t in found if not any(t != other and t in other for other in found)]


def build_text_query(params: SearchParams, include_hints: bool = True, query: str | None = None) -> str:
    """Query textual: cargo + palavras-chave; opcionalmente, dicas de
    senioridade/modelo quando o usuário selecionou UM único valor
    (com vários valores a dica restringiria demais).
    `query` substitui o cargo original (usado pelas buscas expandidas)."""
    parts = [query or params.query]
    parts.extend(params.keywords)
    if include_hints:
        if len(params.seniorities) == 1:
            parts.append(_SENIORITY_QUERY_TERMS.get(params.seniorities[0], ""))
        if len(params.work_models) == 1:
            parts.append(_WORK_MODEL_QUERY_TERMS.get(params.work_models[0], ""))
    return " ".join(p for p in parts if p).strip()
