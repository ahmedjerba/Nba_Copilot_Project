"""Tests E2E : appartenance, ratio 0.25 cap, recherche indisponible, coussin 250k xfail."""

import pytest
from fastapi.testclient import TestClient

from Composant4.cba_loader import load_cba_rules
from Composant4.ruleees import compute_max_receivable
from Composant4.schemas import TeamPayroll
from api.adapters.cba_adapter import value_players_list
from api.main import app
from api.memo import build_facts, render_deterministic_memo

client = TestClient(app)


def test_t1a_mpj_at_den_scenario_evaluate_and_memo():
    with TestClient(app) as tc:
        c = tc.post(
            "/scenarios",
            json={
                "name": "MPJ à DEN (invalide)",
                "team_id": 1610612743,
                "saison": "2025-26",
                "move_type": "trade",
                "payload": {
                    "team_a": "DEN",
                    "team_b": "BKN",
                    "players_a": [1629008],  # MPJ est à BKN en base
                    "players_b": [1629661],
                },
            },
        )
        assert c.status_code == 201
        sid = c.json()["id"]

        ev = tc.post(f"/scenarios/{sid}/evaluate")
        assert ev.status_code == 200
        sc_dict = tc.get(f"/scenarios/{sid}").json()
        last_ev = sc_dict["last_evaluation"]
        assert last_ev["overall_verdict"] == "NON_VERIFIE"
        assert last_ev["validation_errors"][0]["code"] == "OWNERSHIP_MISMATCH"
        assert last_ev["team_a"]["cba_rule"] is None

        facts = build_facts(sc_dict)
        memo = render_deterministic_memo(facts)
        assert "Recommandation non disponible : scénario NON_VERIFIE" in memo
        assert "Δ salaire" not in memo.split("1. RECOMMANDATION")[1].split("2. TRANSACTION")[0]

        pdf_r = tc.post(f"/scenarios/{sid}/memo")
        assert pdf_r.status_code == 200
        tc.delete(f"/scenarios/{sid}")


def test_t1b_trades_fix_endpoint():
    r = client.post(
        "/trades/fix",
        json={"team_a": "BOS", "team_b": "DEN", "saison": "2025-26", "n_solutions": 2},
    )
    assert r.status_code == 200
    assert "alternatives" in r.json()


def test_t1c_positive_control_jokic_den_brown_bos():
    r = client.post(
        "/trades/evaluate",
        json={
            "team_a": "DEN",
            "team_b": "BOS",
            "players_a": [203999],
            "players_b": [1627759],
            "saison": "2025-26",
            "team_state_a": {"total_cap_hit": 150_000_000, "total_base_salary": 150_000_000, "nb_joueurs": 14},
            "team_state_b": {"total_cap_hit": 150_000_000, "total_base_salary": 150_000_000, "nb_joueurs": 14},
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["overall_verdict"] == "OK"
    assert data["validation_errors"] == []


def test_t2_max_salary_ratio_25pct_2022_23_and_2025_26():
    # 2022-23 cap = 123,655,000 -> 25% = 30,913,750 ; 10% = 12,365,500
    res_22_high = value_players_list([203999], {203999: {"cap_hit": 31_000_000}}, "2022-23")
    res_22_low = value_players_list([203999], {203999: {"cap_hit": 12_000_000}}, "2022-23")
    assert "plafond de marché" in (res_22_high[0]["signal"] or "")
    assert "plafond de marché" not in (res_22_low[0]["signal"] or "")

    # 2025-26 cap = 154,647,000 -> 25% = 38,661,750
    res_25_high = value_players_list([203999], {203999: {"cap_hit": 39_000_000}}, "2025-26")
    assert "plafond de marché" in (res_25_high[0]["signal"] or "")


def test_t3b_risk_search_unavailable_label(monkeypatch):
    import api.adapters.risk_adapter as ra

    def _boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(ra, "search_risk_news", _boom)
    flags, ok = ra.fetch_player_risks(203999, "Nikola Jokic")
    assert ok is False
    assert flags == []

    facts = build_facts({
        "id": 1,
        "name": "Test Risk",
        "saison": "2025-26",
        "last_evaluation": {
            "overall_verdict": "OK",
            "risk_status": "recherche indisponible",
            "team_a": {"team_name": "DEN", "verdict": "OK", "cba_rule": "OK"},
            "team_b": {"team_name": "BOS", "verdict": "OK", "cba_rule": "OK"},
        },
    })
    memo = render_deterministic_memo(facts)
    assert "Statut : recherche indisponible" in memo


@pytest.mark.xfail(reason="C4 compute_max_receivable n'ajoute pas le coussin de 250 000 $ sous le cap")
def test_t4_under_cap_250k_cushion_xfail():
    rules = load_cba_rules("2025-26")
    st = TeamPayroll(
        team_id=1610612757,
        team_name="POR",
        saison="2025-26",
        total_cap_hit=120_000_000,
        total_base_salary=120_000_000,
        nb_joueurs=14,
    )
    got, _ = compute_max_receivable(st, 10_000_000, rules)
    assert got == 44_897_000
