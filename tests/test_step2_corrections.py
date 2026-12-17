"""Tests de validation de l'Étape 2 (équipe par saison, comparables, CBA, /trades/fix)."""

from fastapi.testclient import TestClient

from Composant1 import search_players
from api.main import app

client = TestClient(app)


def test_historical_team_from_player_stats_no_fallback():
    r21 = search_players(query="Kyrie Irving", saison="2021-22", limit=1)
    assert r21.players[0].team_name == "Brooklyn Nets"

    r22 = search_players(query="Kyrie Irving", saison="2022-23", limit=1)
    assert r22.players[0].team_name == "Dallas Mavericks"


def test_comparables_excludes_target_player():
    r = client.get("/players/203999/comparables", params={"season": "2025-26", "mode": "current", "k": 5})
    assert r.status_code == 200
    data = r.json()
    assert len(data["comparables"]) <= 5
    assert all(c["player_id"] != 203999 for c in data["comparables"])


def test_cba_2022_23_message_mentions_aprons_not_applicable():
    r = client.post(
        "/moves/check",
        json={
            "team_id": 1610612743,
            "saison": "2022-23",
            "total_cap_hit": 140_000_000,
            "total_base_salary": 140_000_000,
            "nb_joueurs": 14,
            "move_type": "TRADE",
            "salary_out": 20_000_000,
            "salary_in": 20_000_000,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["verdict"] == "OK"
    assert "2022-23" in data["cba_rule"]
    assert "aprons non applicables" in data["cba_rule"]


def test_trades_fix_with_impossible_player_constraint_returns_explicit_message():
    r = client.post(
        "/trades/fix",
        json={
            "team_a": "DEN",
            "team_b": "BOS",
            "players_a": [999999999],
            "saison": "2025-26",
            "n_solutions": 2,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["alternatives"] == []
    assert "Aucune solution" in data["message"]


def test_trades_fix_positive_with_imposed_player():
    # Nikola Jokic (203999) + BOS : chercher une solution sans imposer de joueur impossible,
    # puis vérifier avec un joueur présent dans le pool CP-SAT (ex: Jamal Murray 1627750 ou MPJ)
    r_base = client.post(
        "/trades/fix",
        json={"team_a": "DEN", "team_b": "BOS", "saison": "2025-26", "n_solutions": 1},
    )
    assert r_base.status_code == 200
    alts = r_base.json().get("alternatives", [])
    if alts:
        first_out_name = alts[0]["players_out"][0]
        p_res = search_players(query=first_out_name, saison="2025-26", limit=1)
        if p_res.players:
            pid = p_res.players[0].player_id
            r_imp = client.post(
                "/trades/fix",
                json={"team_a": "DEN", "team_b": "BOS", "players_a": [pid], "saison": "2025-26", "n_solutions": 2},
            )
            assert r_imp.status_code == 200
            alts_imp = r_imp.json().get("alternatives", [])
            assert len(alts_imp) >= 1
            assert any(first_out_name in a["players_out"] for a in alts_imp)
