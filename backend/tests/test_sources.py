import httpx
import respx

from app.core.rate_limit import RateLimiter
from app.sources.adzuna_source import AdzunaSource
from app.sources.base import SearchParams
from app.sources.query import english_query, expand_queries, extract_tech_terms, split_role
from app.sources.serpapi_source import (
    SerpApiGoogleJobsSource,
    SerpApiLinkedInSource,
    _parse_linkedin_result_title,
)
from app.sources.rss_source import RssSource


def limiter() -> RateLimiter:
    return RateLimiter(1000)


class TestLinkedInTitleParsing:
    def test_full_title(self):
        title, company, location = _parse_linkedin_result_title(
            "Engenheiro de Dados Sênior - Nubank - São Paulo | LinkedIn"
        )
        assert title == "Engenheiro de Dados Sênior"
        assert company == "Nubank"
        assert location == "São Paulo"

    def test_title_only(self):
        title, company, location = _parse_linkedin_result_title("Dev Backend | LinkedIn")
        assert (title, company, location) == ("Dev Backend", None, None)


@respx.mock
async def test_linkedin_source_parses_organic_results():
    respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "organic_results": [
                    {
                        "title": "Dev Python - Acme - Recife | LinkedIn",
                        "link": "https://br.linkedin.com/jobs/view/dev-python-123",
                        "snippet": "Vaga de dev Python remota.",
                    },
                    {
                        "title": "Página aleatória",
                        "link": "https://linkedin.com/company/acme",
                    },
                ]
            },
        )
    )
    source = SerpApiLinkedInSource("fake-key", limiter())
    jobs = await source.search(SearchParams(query="dev python", location="brazil"))
    assert len(jobs) == 1
    assert jobs[0].title == "Dev Python"
    assert jobs[0].company == "Acme"
    assert "linkedin.com/jobs" in jobs[0].url


@respx.mock
async def test_adzuna_source_parses_results():
    respx.get(url__regex=r"https://api\.adzuna\.com/.*").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Backend Developer",
                        "company": {"display_name": "Acme"},
                        "redirect_url": "https://adzuna.com/details/1",
                        "description": "Great job",
                        "location": {"display_name": "São Paulo"},
                    }
                ]
            },
        )
    )
    source = AdzunaSource("id", "key", limiter())
    jobs = await source.search(SearchParams(query="backend", location="brazil"))
    assert len(jobs) == 1
    assert jobs[0].company == "Acme"
    assert jobs[0].location == "São Paulo"


def _gjobs_page(titles: list[str], next_token: str | None = None) -> dict:
    page = {
        "jobs_results": [
            {
                "title": t,
                "company_name": "Acme",
                "share_link": f"https://google.com/jobs/{t.replace(' ', '-')}",
                "description": "desc",
            }
            for t in titles
        ]
    }
    if next_token:
        page["serpapi_pagination"] = {"next_page_token": next_token}
    return page


@respx.mock
async def test_google_jobs_paginates_until_token_ends():
    route = respx.get("https://serpapi.com/search").mock(
        side_effect=[
            httpx.Response(200, json=_gjobs_page(["Vaga 1"], next_token="t2")),
            httpx.Response(200, json=_gjobs_page(["Vaga 2"], next_token="t3")),
            httpx.Response(200, json=_gjobs_page(["Vaga 3"])),  # sem token: fim
        ]
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=3)
    jobs = await source.search(SearchParams(query="dev python", location="brazil"))
    assert [j.title for j in jobs] == ["Vaga 1", "Vaga 2", "Vaga 3"]
    assert route.call_count == 3
    assert "next_page_token" in str(route.calls[1].request.url)


@respx.mock
async def test_google_jobs_respects_max_pages():
    route = respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(200, json=_gjobs_page(["Vaga"], next_token="sempre-tem-mais"))
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=2)
    jobs = await source.search(SearchParams(query="dev python", location="brazil"))
    assert len(jobs) == 2
    assert route.call_count == 2


@respx.mock
async def test_google_jobs_page_failure_keeps_collected_pages():
    respx.get("https://serpapi.com/search").mock(
        side_effect=[
            httpx.Response(200, json=_gjobs_page(["Vaga 1"], next_token="t2")),
            httpx.Response(500),
        ]
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=3)
    jobs = await source.search(SearchParams(query="dev python", location="brazil"))
    assert [j.title for j in jobs] == ["Vaga 1"]


@respx.mock
async def test_google_jobs_global_fires_english_variant():
    route = respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(200, json=_gjobs_page(["Data Engineer"]))
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=1)
    await source.search(SearchParams(query="Engenheiro de Dados", location="global"))
    queries = [str(call.request.url) for call in route.calls]
    assert route.call_count == 2  # PT + EN
    assert any("Engenheiro" in q for q in queries)
    assert any("data+engineer" in q.lower() or "data%20engineer" in q.lower() for q in queries)


class TestQueryExpansion:
    def test_expands_role_keeping_tech_context(self):
        queries = expand_queries("Desenvolvedor Python", limit=3)
        assert queries[0] == "Desenvolvedor Python"  # original sempre primeiro
        assert "engenheiro de software Python" in queries
        assert "desenvolvedor backend Python" in queries
        assert "programador Python" in queries

    def test_respects_limit(self):
        assert len(expand_queries("Desenvolvedor Python", limit=1)) == 2
        assert expand_queries("Desenvolvedor Python", limit=0) == ["Desenvolvedor Python"]

    def test_no_recognized_role_returns_original_only(self):
        assert expand_queries("Golang Blockchain", limit=3) == ["Golang Blockchain"]

    def test_specific_role_wins_over_generic(self):
        # "desenvolvedor backend" não pode cair na regra de "desenvolvedor"
        role, rest = split_role("Desenvolvedor Backend Node.js")
        assert role == "desenvolvedor backend"
        assert rest == "Node.js"

    def test_extract_tech_terms(self):
        terms = extract_tech_terms("Desenvolvedor Python e Node.js com AWS")
        assert set(terms) == {"python", "node.js", "aws"}
        assert extract_tech_terms("Engenheiro de Dados") == []


@respx.mock
async def test_google_jobs_runs_expanded_queries():
    route = respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(200, json=_gjobs_page(["Vaga"]))
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=1)
    params = SearchParams(
        query="Desenvolvedor Python",
        location="brazil",
        expanded_queries=["engenheiro de software Python", "programador Python"],
    )
    await source.search(params)
    assert route.call_count == 3  # original + 2 expansões
    urls = [str(call.request.url) for call in route.calls]
    assert any("engenheiro" in u for u in urls)


class TestEnglishQuery:
    def test_translates_known_roles(self):
        assert english_query("Engenheiro de Dados") == "data engineer"
        assert english_query("Desenvolvedor Backend Node.js") == "backend developer Node.js"

    def test_returns_none_when_nothing_to_translate(self):
        assert english_query("Data Engineer") is None
        assert english_query("Golang") is None


RSS_FEED = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Jobs</title>
<item><title>Acme: Senior Python Developer</title><link>https://board.com/1</link>
<description>Remote Python role</description></item>
<item><title>Foo: Designer Gráfico</title><link>https://board.com/2</link>
<description>Design role</description></item>
</channel></rss>"""


@respx.mock
async def test_rss_source_filters_by_query():
    respx.get("https://board.com/feed.rss").mock(return_value=httpx.Response(200, text=RSS_FEED))
    source = RssSource(["https://board.com/feed.rss"], limiter())
    jobs = await source.search(SearchParams(query="python"))
    assert len(jobs) == 1
    assert jobs[0].title == "Senior Python Developer"
    assert jobs[0].company == "Acme"


@respx.mock
async def test_rss_source_survives_broken_feed():
    respx.get("https://down.com/feed.rss").mock(return_value=httpx.Response(500))
    respx.get("https://board.com/feed.rss").mock(return_value=httpx.Response(200, text=RSS_FEED))
    source = RssSource(["https://down.com/feed.rss", "https://board.com/feed.rss"], limiter())
    jobs = await source.search(SearchParams(query="python"))
    assert len(jobs) == 1
