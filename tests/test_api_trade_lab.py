"""Tests pytest d'API pour cap-projection, trades/evaluate et trades/fix."""

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_cap_projection_3_seasons():
    resp = client.get("/teams/DEN/cap-projection", params={"base_saison": "2025-26", "seasons": 3})
    assert resp.status_code == 200
    data = resp.json()
    assert data["abbreviation"] == "DEN"
    assert len(data["projections"]) == 3
    assert data["projections"][0]["saison"] == "2025-26"
    assert data["projections"][1]["saison"] == "2026-27"
    assert "data_as_of" in data
    assert len(data["assumptions"]) >= 1


def test_trades_evaluate_legal():
    # Nikola Jokic (203999) vs Jaylen Brown (1627759) — salaires proches
    resp = client.post(
        "/trades/evaluate",
        json={
            "team_a": "DEN",
            "team_b": "BOS",
            "players_a": [203999],
            "players_b": [1627759],
            "saison": "2024-25",
            "team_state_a": {"total_cap_hit": 150_000_000, "total_base_salary": 150_000_000, "nb_joueurs": 14},
            "team_state_b": {"total_cap_hit": 150_000_000, "total_base_salary": 150_000_000, "nb_joueurs": 14},
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_verdict"] == "OK"
    assert data["team_a"]["verdict"] == "OK"
    assert data["team_b"]["verdict"] == "OK"
    assert len(data["rules_not_modeled"]) > 0
    assert data["team_a"]["players_out"][0]["valeur_dollars"] is not None


def test_trades_evaluate_illegal():
    # Nikola Jokic (~55M$) contre un petit salaire (ex: Payton Pritchard 1630202)
    resp = client.post(
        "/trades/evaluate",
        json={
            "team_a": "DEN",
            "team_b": "BOS",
            "players_a": [203999],
            "players_b": [1630202],
            "saison": "2024-25",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_verdict"] == "NON"
    assert "check_trade_matching" in data["team_b"]["cba_rule"] or "check_trade_matching" in data["team_a"]["cba_rule"]


def test_trades_fix():
    resp = client.post(
        "/trades/fix",
        json={"team_a": "DEN", "team_b": "BOS", "saison": "2025-26", "n_solutions": 2},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "alternatives" in data
    assert "data_as_of" in data
