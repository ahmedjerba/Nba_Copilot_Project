"""Tests de validation d'appartenance, data_as_of != date du jour, mémo NON_VERIFIE et signal max."""

from datetime import datetime, timezone
from fastapi.testclient import TestClient

from Composant1 import search_players
from api.main import app
from api.memo import build_facts, render_deterministic_memo

client = TestClient(app)


def _pid(name: str, saison: str) -> int:
    return search_players(query=name, saison=saison, limit=1).players[0].player_id


def test_data_as_of_is_snapshot_not_today():
    today = datetime.now(timezone.utc).date().isoformat()
    r = client.get("/teams/DEN/cap-projection", params={"base_saison": "2025-26", "seasons": 1})
    assert r.status_code == 200
    data = r.json()
    assert data["data_as_of"] == "2026-04-01"
    assert data["data_as_of"] != today


def test_ownership_mismatch_trades_evaluate():
    # Jokic (DEN) déclaré à BOS -> OWNERSHIP_MISMATCH
    jokic = _pid("Nikola Jokic", "2025-26")
    brown = _pid("Jaylen Brown", "2025-26")
    r = client.post(
        "/trades/evaluate",
        json={
            "team_a": "BOS",
            "team_b": "DEN",
            "players_a": [jokic],
            "players_b": [brown],
            "saison": "2025-26",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["overall_verdict"] == "NON_VERIFIE"
    assert len(data["validation_errors"]) >= 1
    assert data["validation_errors"][0]["code"] == "OWNERSHIP_MISMATCH"
    assert data["team_a"]["cba_rule"] is None
    assert any("indicatif" in w for w in data["warnings"])


def test_ownership_mismatch_moves_check():
    jokic = _pid("Nikola Jokic", "2025-26")
    r = client.post(
        "/moves/check",
        json={
            "team_id": 1610612738,  # BOS
            "saison": "2025-26",
            "total_cap_hit": 180_000_000,
            "total_base_salary": 175_000_000,
            "nb_joueurs": 14,
            "move_type": "TRADE",
            "players_out": [{"player_id": jokic, "player_name": "Nikola Jokic", "cap_hit": 55_000_000}],
            "players_in": [{"player_id": 1627759, "player_name": "Jaylen Brown", "cap_hit": 53_000_000}],
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["verdict"] == "NON_VERIFIE"
    assert data["cba_rule"] is None
    assert data["validation_errors"][0]["code"] == "OWNERSHIP_MISMATCH"


def test_non_verifie_memo_has_no_recommendation_numbers():
    facts = build_facts({
        "id": 99,
        "name": "Test Non Vérifié",
        "saison": "2025-26",
        "last_evaluation": {
            "overall_verdict": "NON_VERIFIE",
            "team_a": {"team_name": "BOS", "verdict": "NON_VERIFIE", "cba_rule": "Non vérifié"},
            "team_b": {"team_name": "DEN", "verdict": "NON_VERIFIE", "cba_rule": "Non vérifié"},
        },
    })
    memo = render_deterministic_memo(facts)
    assert "Non vérifié (NON_VERIFIE)" in memo
    assert "Recommandation non disponible : scénario NON_VERIFIE" in memo


def test_max_salary_signal_suffix():
    jokic = _pid("Nikola Jokic", "2025-26")
    brown = _pid("Jaylen Brown", "2025-26")
    r = client.post(
        "/trades/evaluate",
        json={
            "team_a": "DEN",
            "team_b": "BOS",
            "players_a": [jokic],
            "players_b": [brown],
            "saison": "2025-26",
        },
    )
    assert r.status_code == 200
    sig = r.json()["team_a"]["players_out"][0]["signal"]
    assert "plafond de marché : surplus potentiellement sous-estimé" in sig
