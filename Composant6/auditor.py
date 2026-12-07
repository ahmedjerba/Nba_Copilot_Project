"""
Composant6 / auditor.py
Vérificateur déterministe des nombres et des URLs sources (100 % Python, sans LLM).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from Composant6.state import ToolExecutionRecord


class AuditResult(BaseModel):
    """Résultat de l'audit déterministe d'une réponse générée."""

    passed: bool
    errors: list[str] = Field(default_factory=list)
    checked_numbers_count: int = 0
    checked_urls_count: int = 0


_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")
_SEASON_RE = re.compile(r"\b\d{4}-\d{2}\b")
_LIST_PREFIX_RE = re.compile(r"(?m)^\s*(?:#+\s*|\*{1,2})?\d+\.\s+")
_PERCENTILE_RE = re.compile(r"\bP(?:10|50|90)\b", re.IGNORECASE)
_ORDINAL_APRON_RE = re.compile(r"\b(?:1er|2e|2ème|1st|2nd)\b", re.IGNORECASE)

# Capture les montants ($, M$, k$), pourcentages (%) et nombres significatifs
_NUMBER_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"([+-]?(?:\d{1,3}(?:[ \u00a0,]\d{3})+|\d+)(?:[.,]\d+)?)"
    r"\s*(M\$|k\$|\$|%)?",
    re.IGNORECASE,
)


def _extract_ledger_numbers(obj: Any, out: list[float]) -> None:
    """Extrait récursivement tous les int/float (hors bool) d'un raw_output."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _extract_ledger_numbers(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _extract_ledger_numbers(item, out)


def _extract_ledger_urls(obj: Any, out: set[str]) -> None:
    """Extrait récursivement toutes les URLs http(s) d'un raw_output."""
    if isinstance(obj, str):
        for m in _URL_RE.findall(obj):
            out.add(m.rstrip(".,;:)"))
    elif isinstance(obj, dict):
        for v in obj.values():
            _extract_ledger_urls(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _extract_ledger_urls(item, out)


def _build_valid_candidates(ledger_numbers: list[float]) -> list[float]:
    """Génère les représentations valides (exact, M$, k$, %) pour chaque nombre du ledger."""
    candidates: list[float] = []
    for val in ledger_numbers:
        candidates.append(val)
        candidates.append(abs(val))
        candidates.append(val / 1_000_000.0)
        candidates.append(abs(val) / 1_000_000.0)
        candidates.append(val / 1_000.0)
        candidates.append(abs(val) / 1_000.0)
        candidates.append(val * 100.0)
        candidates.append(val / 100.0)
    return candidates


def _parse_numeric_token(raw_num: str) -> float | None:
    """Normalise un nombre formaté FR/EN ('154,65', '154 647 000', '154,647,000')."""
    s = raw_num.replace("\u00a0", "").replace(" ", "")
    # Cas séparateurs de milliers anglais : 154,647,000
    if re.match(r"^[+-]?\d{1,3}(?:,\d{3})+$", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _matches_any_candidate(val: float, candidates: list[float], tol: float = 0.015) -> bool:
    """Vérifie si val correspond à au moins un candidat avec tolérance relative de 1.5 %."""
    for c in candidates:
        if c == 0.0:
            if abs(val) <= 1e-6:
                return True
        elif abs(val - c) / max(abs(c), 1e-9) <= tol:
            return True
    return False


def _sanitize_text_for_numbers(text: str) -> str:
    """Supprime URLs, saisons, numéros de puces, P10/P90 et ordinaux d'apron."""
    cleaned = _URL_RE.sub(" ", text)
    cleaned = _SEASON_RE.sub(" ", cleaned)
    cleaned = _LIST_PREFIX_RE.sub(" ", cleaned)
    cleaned = _PERCENTILE_RE.sub(" ", cleaned)
    cleaned = _ORDINAL_APRON_RE.sub(" ", cleaned)
    return cleaned


def audit_response(
    draft_text: str,
    tool_ledger: list[ToolExecutionRecord],
) -> AuditResult:
    """
    Vérifie de manière déterministe que tous les nombres financiers/statistiques
    et toutes les URLs du brouillon proviennent bien du tool_ledger.
    """
    errors: list[str] = []

    successful_records = [r for r in tool_ledger if r.success]

    # 1. Extraction des nombres et URLs autorisés depuis le ledger
    ledger_numbers: list[float] = []
    ledger_urls: set[str] = set()
    risk_urls: set[str] = set()

    for rec in successful_records:
        _extract_ledger_numbers(rec.raw_output, ledger_numbers)
        for m in _NUMBER_TOKEN_RE.finditer(_sanitize_text_for_numbers(rec.summary_for_llm)):
            val = _parse_numeric_token(m.group(1))
            if val is not None:
                ledger_numbers.append(val)
                unit = (m.group(2) or "").lower()
                if unit == "m$":
                    ledger_numbers.append(val * 1_000_000.0)
                elif unit == "k$":
                    ledger_numbers.append(val * 1_000.0)
        _extract_ledger_urls(rec.raw_output, ledger_urls)
        if rec.tool_name == "tool_search_risk_news":
            _extract_ledger_urls(rec.raw_output, risk_urls)

    candidates = _build_valid_candidates(ledger_numbers)

    # 2. Vérification des nombres dans le draft
    sanitized = _sanitize_text_for_numbers(draft_text)
    checked_numbers_count = 0

    for match in _NUMBER_TOKEN_RE.finditer(sanitized):
        raw_num, unit = match.group(1), match.group(2)
        val = _parse_numeric_token(raw_num)
        if val is None:
            continue

        checked_numbers_count += 1
        unit_str = unit or ""

        # Si unité explicite M$ ou k$, on vérifie aussi la valeur en dollars bruts
        vals_to_check = [val]
        if unit_str.lower() == "m$":
            vals_to_check.append(val * 1_000_000.0)
        elif unit_str.lower() == "k$":
            vals_to_check.append(val * 1_000.0)

        if not any(_matches_any_candidate(v, candidates) for v in vals_to_check):
            token_display = f"{raw_num}{unit_str}".strip()
            errors.append(
                f"Montant ou chiffre non sourcé détecté : '{token_display}' absent des résultats d'outils."
            )

    # 3. Vérification des URLs dans le draft
    draft_urls = [u.rstrip(".,;:)") for u in _URL_RE.findall(draft_text)]
    checked_urls_count = len(draft_urls)

    for url in draft_urls:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or url not in ledger_urls:
            errors.append(f"URL non sourcée ou invalide détectée : '{url}' absente du journal d'outils.")

    if risk_urls and not any(u in risk_urls for u in draft_urls):
        errors.append(
            "Des alertes de risque ont été trouvées par tool_search_risk_news mais aucune URL source n'est citée."
        )

    return AuditResult(
        passed=len(errors) == 0,
        errors=errors,
        checked_numbers_count=checked_numbers_count,
        checked_urls_count=checked_urls_count,
    )
