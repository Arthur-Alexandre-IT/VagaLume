"""Resolução de cidades vizinhas por raio de distância (haversine).

Usa uma base offline de municípios brasileiros (IBGE, com lat/lon) embarcada
em app/data/municipios_br.csv — sem dependência de API externa, sem chave,
determinístico e testável. Para cidades fora do Brasil (não encontradas na
base), o chamador recebe None e usa a cidade digitada como filtro único.

Nomes ambíguos (ex.: "Bom Jesus" existe em vários estados) podem ser
desambiguados com "Cidade, UF" (ex.: "Bom Jesus, RS"). Sem UF, capitais têm
prioridade; depois, a primeira ocorrência em ordem alfabética de UF.
"""

import csv
import logging
import math
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "municipios_br.csv"

EARTH_RADIUS_KM = 6371.0


@dataclass(frozen=True)
class City:
    name: str
    uf: str
    lat: float
    lon: float
    is_capital: bool


def _norm(text: str) -> str:
    """minúsculas + sem acentos, para casar 'São José' com 'sao jose'."""
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn").casefold().strip()


@lru_cache(maxsize=1)
def _load_cities() -> list[City]:
    cities: list[City] = []
    with open(_DATA_FILE, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cities.append(
                City(
                    name=row["nome"],
                    uf=row["uf"],
                    lat=float(row["latitude"]),
                    lon=float(row["longitude"]),
                    is_capital=row["capital"] == "1",
                )
            )
    logger.info("Base geográfica carregada: %d municípios", len(cities))
    return cities


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def resolve_city(name: str) -> City | None:
    """Encontra o município pelo nome, aceitando 'Cidade' ou 'Cidade, UF'."""
    raw = name.strip()
    uf_hint: str | None = None
    if "," in raw:
        raw, _, uf_part = raw.partition(",")
        uf_hint = uf_part.strip().upper() or None
    target = _norm(raw)
    if not target:
        return None

    matches = [c for c in _load_cities() if _norm(c.name) == target]
    if uf_hint:
        matches = [c for c in matches if c.uf == uf_hint]
    if not matches:
        return None
    # Sem UF e nome ambíguo: capital ganha; senão, primeira em ordem de UF
    return next((c for c in matches if c.is_capital), matches[0])


def cities_within_radius(city_name: str, radius_km: float) -> list[str] | None:
    """Nomes dos municípios num raio de `radius_km` a partir do centro do
    município informado (inclui o próprio). None se a cidade não está na base
    (ex.: cidade fora do Brasil) — o chamador decide o fallback."""
    center = resolve_city(city_name)
    if center is None:
        return None
    nearby = [
        (haversine_km(center.lat, center.lon, c.lat, c.lon), c)
        for c in _load_cities()
        if abs(c.lat - center.lat) <= radius_km / 100.0 + 1.0  # pré-corte barato por latitude
    ]
    within = sorted((d, c) for d, c in nearby if d <= radius_km)
    return [c.name for _, c in within]
