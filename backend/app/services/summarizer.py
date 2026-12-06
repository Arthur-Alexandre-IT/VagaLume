"""Resumo de descrições: 2–3 frases, sem HTML, com limite de tamanho."""

import html
import re

_TAG_RE = re.compile(r"<[^>]+>")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀ0-9])")
MAX_SUMMARY_CHARS = 400


def clean_html(text: str) -> str:
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def summarize(description: str, max_sentences: int = 3, max_chars: int = MAX_SUMMARY_CHARS) -> str:
    text = clean_html(description or "")
    if not text:
        return ""
    sentences = _SENTENCE_END.split(text)
    summary = " ".join(sentences[:max_sentences]).strip()
    if len(summary) > max_chars:
        cut = summary[:max_chars]
        # corta na última palavra completa para não truncar no meio
        cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
        summary = cut.rstrip(",;:") + "…"
    return summary
