from app.services.filters import apply_filters, detect_seniority, detect_work_model
from app.services.summarizer import summarize
from app.sources.base import RawJob, SearchParams


def make_job(**kwargs) -> RawJob:
    defaults = dict(title="Desenvolvedor Backend", company="Acme", url="https://a.com/1", source="test")
    defaults.update(kwargs)
    return RawJob(**defaults)


class TestExcludeKeywords:
    def test_excludes_by_title(self):
        jobs = [make_job(title="Dev Backend PHP"), make_job(title="Dev Backend Python")]
        result = apply_filters(jobs, exclude_keywords=["php"])
        assert [j.title for j in result] == ["Dev Backend Python"]

    def test_excludes_by_description_accent_insensitive(self):
        jobs = [make_job(description="Necessário inglês avançado")]
        assert apply_filters(jobs, exclude_keywords=["ingles avancado"]) == []

    def test_empty_exclude_keeps_all(self):
        jobs = [make_job()]
        assert len(apply_filters(jobs, exclude_keywords=[])) == 1

    def test_word_boundary_java_does_not_exclude_javascript(self):
        jobs = [make_job(title="Desenvolvedor JavaScript"), make_job(title="Desenvolvedor Java")]
        result = apply_filters(jobs, exclude_keywords=["java"])
        assert [j.title for j in result] == ["Desenvolvedor JavaScript"]

    def test_word_boundary_with_phrases(self):
        jobs = [make_job(description="Exige inglês avançado")]
        assert apply_filters(jobs, exclude_keywords=["ingles avancado"]) == []


class TestWorkModel:
    def test_detects_remote_pt_and_en(self):
        assert detect_work_model(make_job(title="Dev Backend 100% Remoto")) == "remote"
        assert detect_work_model(make_job(description="This is a remote position")) == "remote"
        assert detect_work_model(make_job(description="Trabalho em home office")) == "remote"

    def test_detects_hybrid_and_onsite(self):
        assert detect_work_model(make_job(description="Modelo híbrido, 2x na semana")) == "hybrid"
        assert detect_work_model(make_job(description="Trabalho presencial em SP")) == "onsite"

    def test_explicit_field_wins(self):
        job = make_job(description="presencial", work_model="remote")
        assert detect_work_model(job) == "remote"

    def test_hybrid_overrides_loose_home_office_mention(self):
        # "possibilidade de home office" não pode marcar a vaga como remota
        # e deixá-la burlar o filtro geográfico
        job = make_job(description="Modelo híbrido com possibilidade de home office às sextas")
        assert detect_work_model(job) == "hybrid"

    def test_onsite_overrides_loose_remote_mention(self):
        job = make_job(description="Trabalho presencial; oferecemos home office esporádico")
        assert detect_work_model(job) == "onsite"

    def test_pure_home_office_still_remote(self):
        assert detect_work_model(make_job(description="Vaga 100% home office")) == "remote"

    def test_filters_out_wrong_model(self):
        jobs = [make_job(title="Dev (Presencial)"), make_job(title="Dev (Remoto)")]
        result = apply_filters(jobs, work_models=["remote"])
        assert [j.title for j in result] == ["Dev (Remoto)"]

    def test_undetectable_is_kept(self):
        jobs = [make_job(title="Dev Backend", description="")]
        assert len(apply_filters(jobs, work_models=["remote"])) == 1


class TestSeniority:
    def test_detects_from_title(self):
        assert detect_seniority(make_job(title="Dev Backend Sênior")) == "senior"
        assert detect_seniority(make_job(title="Desenvolvedor Júnior")) == "junior"
        assert detect_seniority(make_job(title="Engenheiro Pleno")) == "pleno"
        assert detect_seniority(make_job(title="Staff Engineer")) == "staff"
        assert detect_seniority(make_job(title="Sr. Software Engineer")) == "senior"

    def test_description_does_not_define_seniority(self):
        job = make_job(title="Dev Backend", description="Você trabalhará com devs seniors")
        assert detect_seniority(job) is None

    def test_filters_by_seniority(self):
        jobs = [make_job(title="Dev Júnior"), make_job(title="Dev Sênior")]
        result = apply_filters(jobs, seniorities=["senior"])
        assert [j.title for j in result] == ["Dev Sênior"]

    def test_undetectable_is_kept(self):
        jobs = [make_job(title="Desenvolvedor Backend")]
        assert len(apply_filters(jobs, seniorities=["junior"])) == 1


class TestLocation:
    def test_brazil_filter_keeps_brazilian_jobs(self):
        jobs = [make_job(location="São Paulo, Brasil")]
        assert len(apply_filters(jobs, location="brazil")) == 1

    def test_brazil_filter_keeps_remote_without_country(self):
        jobs = [make_job(title="Dev Remoto", location="Worldwide")]
        assert len(apply_filters(jobs, location="brazil")) == 1

    def test_brazil_filter_drops_foreign_onsite(self):
        jobs = [make_job(title="Dev (Presencial)", location="Berlin, Germany")]
        assert apply_filters(jobs, location="brazil") == []

    def test_both_keeps_everything(self):
        jobs = [make_job(location="Berlin"), make_job(location="Recife")]
        assert len(apply_filters(jobs, location="both")) == 2


class TestCityRadius:
    ALLOWED = ["Curitiba", "São José dos Pinhais", "Pinhais", "Colombo", "Araucária"]

    def test_keeps_job_in_central_city(self):
        jobs = [make_job(title="Dev presencial", location="Curitiba, PR")]
        assert len(apply_filters(jobs, allowed_cities=self.ALLOWED)) == 1

    def test_keeps_job_in_neighbor_city(self):
        jobs = [make_job(title="Dev presencial", location="São José dos Pinhais - PR")]
        assert len(apply_filters(jobs, allowed_cities=self.ALLOWED)) == 1

    def test_accent_insensitive_city_match(self):
        jobs = [make_job(title="Dev presencial", location="Sao Jose dos Pinhais")]
        assert len(apply_filters(jobs, allowed_cities=self.ALLOWED)) == 1

    def test_drops_job_outside_radius(self):
        jobs = [make_job(title="Dev presencial", location="Londrina, PR")]
        assert apply_filters(jobs, allowed_cities=self.ALLOWED) == []

    def test_drops_onsite_job_without_any_location(self):
        # Vaga presencial sem cidade detectável não serve para busca com raio
        jobs = [make_job(title="Dev presencial", location=None)]
        assert apply_filters(jobs, allowed_cities=self.ALLOWED) == []

    def test_remote_job_bypasses_city_filter(self):
        jobs = [make_job(title="Dev 100% remoto", location="Recife, PE")]
        assert len(apply_filters(jobs, allowed_cities=self.ALLOWED)) == 1

    def test_city_in_description_counts(self):
        jobs = [make_job(description="Escritório em Colombo, modelo híbrido")]
        assert len(apply_filters(jobs, allowed_cities=self.ALLOWED)) == 1

    def test_partial_word_does_not_match(self):
        # "Colombo" não pode casar com "Colômbia"
        jobs = [make_job(title="Dev presencial", location="Bogotá, Colômbia")]
        assert apply_filters(jobs, allowed_cities=["Colombo"]) == []

    def test_empty_allowed_cities_keeps_all(self):
        jobs = [make_job(title="Dev presencial", location="Manaus")]
        assert len(apply_filters(jobs, allowed_cities=[])) == 1


class TestCityFilterActive:
    def test_active_with_onsite_or_hybrid(self):
        assert SearchParams(query="x", city="Curitiba", work_models=["onsite"]).city_filter_active
        assert SearchParams(query="x", city="Curitiba", work_models=["hybrid", "remote"]).city_filter_active

    def test_active_with_no_work_model_restriction(self):
        # Sem restrição de modelo, vagas presenciais podem vir → filtro vale
        assert SearchParams(query="x", city="Curitiba").city_filter_active

    def test_inactive_when_only_remote(self):
        # Busca só home office: localidade não importa
        assert not SearchParams(query="x", city="Curitiba", work_models=["remote"]).city_filter_active

    def test_inactive_without_city(self):
        assert not SearchParams(query="x", work_models=["onsite"]).city_filter_active


class TestSummarizer:
    def test_limits_sentences(self):
        text = "Primeira frase. Segunda frase. Terceira frase. Quarta frase."
        assert summarize(text) == "Primeira frase. Segunda frase. Terceira frase."

    def test_strips_html(self):
        assert summarize("<p>Vaga <b>incrível</b> de dev.</p>") == "Vaga incrível de dev."

    def test_truncates_long_text(self):
        text = "palavra " * 200
        result = summarize(text)
        assert len(result) <= 401  # limite + reticências
        assert result.endswith("…")

    def test_empty_returns_empty(self):
        assert summarize("") == ""
        assert summarize(None) == ""
