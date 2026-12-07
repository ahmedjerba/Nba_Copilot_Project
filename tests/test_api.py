"""Tests d'intégration FastAPI (TestClient) pour le package api/."""

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_api_search_players():
    resp = client.get("/players/search", params={"query": "Jokic", "saison": "2025-26"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_found"] >= 1
    assert any("Jokić" in p["player_name"] for p in data["players"])


def test_api_team_state():
    resp = client.get("/teams/DEN/state", params={"saison": "2025-26"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["team_id"] == 1610612743
    assert data["total_cap_hit"] > 0


def test_api_move_check_legal_trade():
    resp = client.post(
        "/moves/check",
        json={
            "team_id": 1610612743,
            "saison": "2025-26",
            "total_cap_hit": 180_000_000,
            "total_base_salary": 175_000_000,
            "nb_joueurs": 14,
            "move_type": "TRADE",
            "salary_out": 20_000_000,
            "salary_in": 20_000_000,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "OK"
    assert "CBA" in data["cba_rule"]
    assert isinstance(data["rules_not_modeled"], list)


def test_api_move_check_illegal_trade_cites_rule():
    resp = client.post(
        "/moves/check",
        json={
            "team_id": 1610612743,
            "saison": "2025-26",
            "total_cap_hit": 210_000_000,
            "total_base_salary": 205_000_000,
            "nb_joueurs": 14,
            "move_type": "TRADE",
            "salary_out": 10_000_000,
            "salary_in": 25_000_000,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "NON"
    assert "check_trade_matching" in data["cba_rule"]
    assert len(data["rules_not_modeled"]) > 0


def test_api_player_value():
    resp = client.get("/players/203999/value", params={"saison": "2025-26"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["player_id"] == 203999
    assert data["valeur_dollars"] > 0


def test_api_scenarios_crud_and_evaluate():
    with TestClient(app) as tc:
        create_resp = tc.post(
            "/scenarios",
            json={
                "name": "Test Trade DEN",
                "team_id": 1610612743,
                "saison": "2025-26",
                "move_type": "trade",
                "payload": {"salary_out": 15_000_000, "salary_in": 15_000_000},
            },
        )
        assert create_resp.status_code == 201
        sc = create_resp.json()
        sc_id = sc["id"]

        get_resp = tc.get(f"/scenarios/{sc_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["name"] == "Test Trade DEN"

        eval_resp = tc.post(f"/scenarios/{sc_id}/evaluate")
        assert eval_resp.status_code == 200
        assert eval_resp.json()["verdict"] in ("OK", "NON", "NON_VERIFIE")

        del_resp = tc.delete(f"/scenarios/{sc_id}")
        assert del_resp.status_code == 204
