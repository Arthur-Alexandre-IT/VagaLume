from app.services import relevance
from app.services.relevance import filter_relevant, is_relevant, select_taxonomy
from app.sources.base import RawJob


def make_job(title: str, description: str = "") -> RawJob:
    return RawJob(title=title, company="Acme", url="https://a.com/1", source="test", description=description)


class TestSelectTaxonomy:
    def test_data_queries_trigger_data_taxonomy(self):
        assert select_taxonomy("Engenheiro de Dados") == "dados"
        assert select_taxonomy("data engineer pleno") == "dados"
        assert select_taxonomy("Analista de BI / Analytics") == "dados"

    def test_devops_and_security(self):
        assert select_taxonomy("DevOps SRE Kubernetes") == "devops"
        assert select_taxonomy("Analista de Segurança da Informação") == "seguranca"

    def test_unknown_query_has_no_taxonomy(self):
        assert select_taxonomy("Desenvolvedor Ruby") is None


class TestDataTaxonomy:
    QUERY = "Engenheiro de Dados"

    def _relevant(self, title: str) -> bool:
        return is_relevant(make_job(title), self.QUERY, select_taxonomy(self.QUERY))

    def test_keeps_data_jobs_pt_and_en(self):
        assert self._relevant("Engenheiro de Dados Sênior")
        assert self._relevant("Data Engineer")
        assert self._relevant("Analytics Engineer")

    def test_keeps_software_engineer_on_data_teams(self):
        # 'software' NÃO está na blacklist de propósito
        assert self._relevant("Software Engineer, Data Platform")

    def test_drops_other_engineering_domains(self):
        assert not self._relevant("Engenheiro Civil Pleno")
        assert not self._relevant("Engenheiro Eletricista")
        assert not self._relevant("Engenheira Ambiental")

    def test_drops_unrelated_roles_without_data_terms(self):
        assert not self._relevant("Engenheiro de Software Backend")
        assert not self._relevant("Analista Financeiro")

    def test_description_mentioning_data_does_not_save_wrong_title(self):
        # Quase toda vaga cita "dados" na descrição; o título é que decide
        job = make_job("Engenheiro de Software", description="Trabalhará com banco de dados")
        assert not is_relevant(job, self.QUERY, "dados")


class TestGenericTitleWithTechInDescription:
    """O caso da expansão de cargo: título não deixa claro, descrição sim."""

    def test_taxonomy_keeps_generic_title_when_description_has_tech(self):
        query = "Desenvolvedor Backend Node.js"  # ativa taxonomia backend
        job = make_job("Analista de Sistemas", description="APIs REST em Node.js e PostgreSQL")
        assert is_relevant(job, query, select_taxonomy(query))

    def test_taxonomy_drops_generic_title_without_tech(self):
        query = "Desenvolvedor Backend Node.js"
        job = make_job("Analista de Sistemas", description="Suporte a ERP e rotinas administrativas")
        assert not is_relevant(job, query, select_taxonomy(query))

    def test_forbidden_title_still_dropped_even_with_tech(self):
        query = "Desenvolvedor Backend Python"
        job = make_job("Engenheiro Civil", description="Planilhas em Python para obras")
        assert not is_relevant(job, query, select_taxonomy(query))


class TestGenericRule:
    def test_requires_query_term_in_title_or_description(self):
        query = "Desenvolvedor Ruby"
        assert is_relevant(make_job("Ruby Developer"), query, None)
        assert is_relevant(make_job("Pessoa Desenvolvedora", "stack Ruby on Rails"), query, None)
        assert not is_relevant(make_job("Analista Financeiro", "planilhas e relatórios"), query, None)

    def test_translated_terms_also_count(self):
        # "desenvolvedor" → "developer" via dicionário PT→EN
        assert is_relevant(make_job("Backend Developer"), "Desenvolvedor Backend Node.js", None)


class TestFilterRelevant:
    def test_filters_list(self):
        jobs = [make_job("Engenheiro de Dados"), make_job("Engenheiro Civil")]
        kept = filter_relevant(jobs, "Engenheiro de Dados")
        assert [j.title for j in kept] == ["Engenheiro de Dados"]

    def test_never_raises_returns_original_on_error(self, monkeypatch):
        def boom(query):
            raise RuntimeError("config quebrada")

        monkeypatch.setattr(relevance, "select_taxonomy", boom)
        jobs = [make_job("Qualquer vaga")]
        assert filter_relevant(jobs, "Engenheiro de Dados") == jobs
