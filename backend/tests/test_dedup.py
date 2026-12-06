from app.services.dedup import job_hash, normalize_url, secondary_key


def test_same_job_same_hash():
    a = job_hash("Acme", "Engenheiro de Dados", "https://acme.com/jobs/123")
    b = job_hash("Acme", "Engenheiro de Dados", "https://acme.com/jobs/123")
    assert a == b


def test_hash_ignores_case_and_whitespace():
    a = job_hash("Acme Inc", "Dev  Backend", "https://acme.com/jobs/123")
    b = job_hash("acme inc", "dev backend", "https://acme.com/jobs/123")
    assert a == b


def test_hash_ignores_tracking_params():
    a = job_hash("Acme", "Dev", "https://acme.com/jobs/123?utm_source=x&utm_campaign=y&ref=abc")
    b = job_hash("Acme", "Dev", "https://acme.com/jobs/123")
    assert a == b


def test_hash_ignores_www_fragment_and_trailing_slash():
    a = job_hash("Acme", "Dev", "https://www.acme.com/jobs/123/#apply")
    b = job_hash("Acme", "Dev", "https://acme.com/jobs/123")
    assert a == b


def test_hash_keeps_significant_params():
    a = job_hash("Acme", "Dev", "https://acme.com/jobs?id=1")
    b = job_hash("Acme", "Dev", "https://acme.com/jobs?id=2")
    assert a != b


def test_different_jobs_different_hash():
    a = job_hash("Acme", "Dev Backend", "https://acme.com/jobs/1")
    b = job_hash("Acme", "Dev Frontend", "https://acme.com/jobs/2")
    assert a != b


def test_query_param_order_is_irrelevant():
    a = job_hash("Acme", "Dev", "https://acme.com/jobs?a=1&b=2")
    b = job_hash("Acme", "Dev", "https://acme.com/jobs?b=2&a=1")
    assert a == b


def test_normalize_url_examples():
    assert normalize_url("HTTPS://www.Acme.com:443/jobs/1/?utm_source=li#x") == "https://acme.com/jobs/1"


class TestSecondaryKey:
    def test_same_job_different_urls_same_key(self):
        # Cenário-alvo: mesma vaga no LinkedIn e no site da empresa
        assert secondary_key("Acme", "Engenheiro de Dados") == secondary_key("Acme", "Engenheiro de Dados")

    def test_ignores_accents_case_spaces_and_punctuation(self):
        a = secondary_key("Acme Ltda.", "Engenheiro de Dados — Sênior")
        b = secondary_key("acme ltda", "ENGENHEIRO   DE DADOS   SENIOR")
        assert a == b

    def test_different_titles_different_keys(self):
        assert secondary_key("Acme", "Dev Backend") != secondary_key("Acme", "Dev Frontend")

    def test_different_companies_different_keys(self):
        assert secondary_key("Acme", "Dev Backend") != secondary_key("Umbrella", "Dev Backend")

    def test_unknown_company_returns_none(self):
        # Não pode colapsar vagas de empresas diferentes só porque a fonte
        # não informou a empresa
        assert secondary_key("Não informado", "Data Engineer") is None
        assert secondary_key("", "Data Engineer") is None
        assert secondary_key("Confidencial", "Data Engineer") is None

    def test_empty_title_returns_none(self):
        assert secondary_key("Acme", "") is None
