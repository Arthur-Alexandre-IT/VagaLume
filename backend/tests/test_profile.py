from app.services.profile import evaluate, is_profile_match, matched_skills


class TestMatchedSkills:
    def test_finds_skills_accent_and_case_insensitive(self):
        text = "Vaga de Engenheiro de Dados: PYTHON, BigQuery e Airflow"
        assert matched_skills(text, ["python", "bigquery", "spark"]) == ["python", "bigquery"]

    def test_word_boundary(self):
        # "java" não pode casar "javascript"
        assert matched_skills("Desenvolvedor JavaScript", ["java"]) == []
        assert matched_skills("Desenvolvedor Java", ["java"]) == ["java"]

    def test_special_chars_skills(self):
        assert matched_skills("Vaga .NET e C#", ["c#", ".net"]) == ["c#", ".net"]

    def test_empty_skills(self):
        assert matched_skills("Qualquer vaga", []) == []


class TestIsProfileMatch:
    def test_no_skills_never_matches(self):
        assert not is_profile_match(0, 0)

    def test_single_skill(self):
        assert is_profile_match(1, 1)

    def test_requires_at_least_two_and_40_percent(self):
        assert not is_profile_match(1, 3)
        assert is_profile_match(2, 3)
        assert not is_profile_match(3, 10)
        assert is_profile_match(4, 10)


class TestEvaluate:
    def test_match_scenario(self):
        skills = ["python", "spark", "aws"]
        matched, is_match = evaluate(
            "Engenheiro de Dados", "Pipelines com Python e Spark na AWS", skills
        )
        assert matched == ["python", "spark", "aws"]
        assert is_match

    def test_weak_overlap_is_not_match(self):
        skills = ["python", "spark", "aws", "kafka", "airflow"]
        matched, is_match = evaluate("Dev Backend", "Stack: Python", skills)
        assert matched == ["python"]
        assert not is_match
