"""Tests unitaires pour l'auditeur déterministe (Composant6/auditor.py)."""

from Composant6.auditor import audit_response
from Composant6.state import ToolExecutionRecord


def _make_record(tool_name: str, raw_output: dict, success: bool = True) -> ToolExecutionRecord:
    return ToolExecutionRecord(
        tool_name=tool_name,
        arguments={},
        raw_output=raw_output,
        summary_for_llm="summary",
        success=success,
        duration_ms=10.0,
        timestamp="2026-12-04T09:00:00Z",
    )


def test_auditor_accepts_valid_rounding_and_structural_tokens():
    ledger = [
        _make_record(
            "tool_get_team_state",
            {"salary_cap": 154_647_000, "cap_space": -12_500_000},
        ),
        _make_record(
            "tool_search_risk_news",
            {
                "flags": [
                    {
                        "flag_type": "injury",
                        "description": "Minor ankle soreness",
                        "source_url": "https://www.espn.com/nba/story/123",
                    }
                ]
            },
        ),
    ]
    draft = (
        "1. Synthèse 2025-26\n"
        "2. Analyse Financière : le salary cap est de 154,65 M$ (P10 - P90).\n"
        "Le 1er apron et le 2e apron s'appliquent.\n"
        "Alerte : https://www.espn.com/nba/story/123"
    )
    res = audit_response(draft, ledger)
    assert res.passed is True
    assert res.errors == []
    assert res.checked_numbers_count >= 1
    assert res.checked_urls_count == 1


def test_auditor_rejects_hallucinated_salary():
    ledger = [
        _make_record(
            "tool_get_player_value",
            {"valeur_dollars": 25_000_000, "cap_hit": 20_000_000, "surplus": 5_000_000},
        )
    ]
    draft = "La valeur du joueur est estimée à 42.0 M$ pour 2025-26."
    res = audit_response(draft, ledger)
    assert res.passed is False
    assert any("42.0M$" in e or "42.0" in e for e in res.errors)


def test_auditor_rejects_invented_url():
    ledger = [
        _make_record(
            "tool_search_risk_news",
            {
                "flags": [
                    {
                        "flag_type": "trade_rumor",
                        "description": "Trade talks",
                        "source_url": "https://www.nba.com/news/real-article",
                    }
                ]
            },
        )
    ]
    draft = "Voir la rumeur sur https://fake-nba-news.com/rumor."
    res = audit_response(draft, ledger)
    assert res.passed is False
    assert any("https://fake-nba-news.com/rumor" in e for e in res.errors)


def test_auditor_ignores_seasons_and_list_numbers():
    ledger = [
        _make_record("tool_get_player_value", {"valeur_dollars": 30_000_000})
    ]
    draft = (
        "1. Synthèse 2025-26\n"
        "2. Valorisation : 30.0 M$ sur la saison 2024-25."
    )
    res = audit_response(draft, ledger)
    assert res.passed is True
    assert res.errors == []
