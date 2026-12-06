from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class SearchParams:
    """Parâmetros normalizados que toda fonte recebe."""

    query: str
    keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    work_models: list[str] = field(default_factory=list)  # onsite | hybrid | remote
    location: str = "both"  # brazil | global | both
    seniorities: list[str] = field(default_factory=list)  # junior | pleno | senior | staff

    # Filtro geográfico opcional (só relevante para vagas presenciais/híbridas):
    # cidade central + raio em km. `allowed_cities` é resolvida pelo serviço de
    # busca (cidade + vizinhas dentro do raio) e usada pelas fontes que aceitam
    # localização textual e pelo pós-filtro.
    city: str | None = None
    radius_km: int | None = None
    allowed_cities: list[str] = field(default_factory=list)

    # Buscas alternativas geradas por expansão de cargo (ex.: "Desenvolvedor
    # Python" → "Engenheiro de Software Python"...), rodadas silenciosamente
    # pelas fontes além da query principal.
    expanded_queries: list[str] = field(default_factory=list)

    @property
    def all_queries(self) -> list[str]:
        """Query principal + expansões, sem duplicatas."""
        queries = [self.query]
        for q in self.expanded_queries:
            if q.casefold() not in {x.casefold() for x in queries}:
                queries.append(q)
        return queries

    @property
    def city_filter_active(self) -> bool:
        """O filtro de cidade/raio só se aplica quando o usuário pode receber
        vagas presenciais/híbridas — se a busca é só home office, localidade
        não importa."""
        return bool(self.city) and set(self.work_models) != {"remote"}


@dataclass
class RawJob:
    """Vaga crua vinda de uma fonte, antes de filtro/dedup."""

    title: str
    company: str
    url: str
    source: str
    description: str = ""
    location: str | None = None
    work_model: str | None = None  # quando a fonte informa explicitamente


class JobSource(ABC):
    """Contrato comum de fonte. Para adicionar uma fonte nova:
    implemente esta classe e registre em sources/registry.py.
    """

    name: str = "base"

    @abstractmethod
    async def search(self, params: SearchParams) -> list[RawJob]:
        """Retorna vagas para os parâmetros. Erros devem levantar exceção;
        o orquestrador captura e segue com as demais fontes."""
