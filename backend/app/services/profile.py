"""Match entre as hard skills do perfil do usuário e o texto da vaga.

Uma vaga "combina com o perfil" quando um número suficiente das skills
cadastradas aparece no título + descrição. A comparação ignora acentos e
caixa e usa fronteira de palavra ("java" não casa "javascript"; "c#" e
".net" funcionam).

Regra de corte (is_profile_match):
- 1 skill cadastrada  → basta ela aparecer;
- 2+ skills           → pelo menos 2 e pelo menos 40% delas.
  (ex.: 3 cadastradas → 2; 10 cadastradas → 4)
"""

import logging
import math
import re
import unicodedata

logger = logging.getLogger(__name__)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn").casefold()


def matched_skills(text: str, skills: list[str]) -> list[str]:
    """Quais das skills aparecem no texto (título + descrição da vaga)."""
    if not skills:
        return []
    text_norm = _norm(text)
    found: list[str] = []
    for skill in skills:
        skill_norm = _norm(skill).strip()
        if skill_norm and re.search(rf"(?<!\w){re.escape(skill_norm)}(?!\w)", text_norm):
            found.append(skill.strip())
    return found


def is_profile_match(matched_count: int, total_skills: int) -> bool:
    if total_skills == 0 or matched_count == 0:
        return False
    if total_skills == 1:
        return True
    return matched_count >= max(2, math.ceil(0.4 * total_skills))


def evaluate(title: str, description: str, skills: list[str]) -> tuple[list[str], bool]:
    """(skills que casaram, combina com o perfil?). Nunca levanta exceção."""
    try:
        matched = matched_skills(f"{title} {description}", skills)
        return matched, is_profile_match(len(matched), len(skills))
    except Exception:  # noqa: BLE001 — match de perfil nunca derruba a busca
        logger.exception("Falha no match de perfil; vaga segue sem marcação")
        return [], False


def recompute_jobs(jobs: list, skills: list[str]) -> int:
    """Reavalia o match de perfil de vagas já salvas (após o usuário mudar as
    hard skills). Usa a descrição completa quando existe; vagas antigas, sem
    ela, usam o resumo. Retorna quantas vagas mudaram de marcação."""
    skills = [s for s in skills if str(s).strip()]
    changed = 0
    for job in jobs:
        text = job.description or job.description_summary or ""
        found, is_match = evaluate(job.title, text, skills)
        if is_match != job.profile_match or found != (job.matched_skills or []):
            job.profile_match = is_match
            job.matched_skills = found
            changed += 1
    return changed
