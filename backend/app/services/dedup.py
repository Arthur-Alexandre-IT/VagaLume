"""Identidade estável de vaga para deduplicação.

O hash é calculado sobre empresa + título + URL normalizada, de modo que a
mesma vaga vinda em execuções diferentes (ou com parâmetros de tracking na
URL) produza sempre o mesmo ID.
"""

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Parâmetros de query que não identificam a vaga (tracking/atribuição)
_TRACKING_PARAMS = re.compile(
    r"^(utm_\w+|fbclid|gclid|msclkid|ref|referer|referrer|source|src|trk|trackingid|"
    r"tracking_id|mc_cid|mc_eid|igshid|si|campaign|medium)$",
    re.IGNORECASE,
)


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def normalize_url(url: str) -> str:
    """Normaliza a URL: host minúsculo, sem fragmento, sem parâmetros de
    tracking, sem barra final — variações cosméticas geram o mesmo hash."""
    parts = urlsplit(url.strip())
    scheme = (parts.scheme or "https").lower()
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if netloc.endswith(":443") or netloc.endswith(":80"):
        netloc = netloc.rsplit(":", 1)[0]
    path = parts.path.rstrip("/")
    query_pairs = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING_PARAMS.match(k)
    ]
    query = urlencode(sorted(query_pairs))
    return urlunsplit((scheme, netloc, path, query, ""))


def job_hash(company: str, title: str, url: str) -> str:
    key = f"{normalize_text(company)}|{normalize_text(title)}|{normalize_url(url)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# Empresas "desconhecidas" não geram chave secundária: colapsar duas vagas
# "Data Engineer" de empresas diferentes só porque a fonte não informou a
# empresa apagaria vagas legítimas.
_UNKNOWN_COMPANIES = {"", "nao informado", "não informado", "confidencial", "confidential", "unknown"}


def _slug(value: str) -> str:
    """Normalização agressiva: sem acentos, sem caixa, só letras e números."""
    value = unicodedata.normalize("NFD", value)
    value = "".join(c for c in value if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def secondary_key(company: str, title: str) -> str | None:
    """Chave de deduplicação SECUNDÁRIA: a mesma vaga publicada no LinkedIn e
    no site da empresa tem URLs diferentes (hashes primários diferentes), mas
    empresa+título normalizados iguais. Retorna None quando a empresa é
    desconhecida — nesse caso só o hash primário (com URL) é confiável.

    Limitação consciente: a mesma empresa anunciando o MESMO título em cidades
    diferentes colapsa em uma vaga só. Tradeoff aceito para eliminar
    notificações duplicadas entre fontes.
    """
    company_slug = _slug(company)
    if _slug_is_unknown(company_slug):
        return None
    title_slug = _slug(title)
    if not title_slug:
        return None
    return hashlib.sha256(f"{company_slug}|{title_slug}".encode("utf-8")).hexdigest()


def _slug_is_unknown(company_slug: str) -> bool:
    return company_slug in {_slug(c) for c in _UNKNOWN_COMPANIES}
