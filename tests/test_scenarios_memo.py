"""Tests scénarios, mémo déterministe/LLM, injection, PDF et comparaison."""

from pathlib import Path
from fastapi.testclient import TestClient

from Composant1 import search_players
from api.main import app
from api.memo import build_facts, render_deterministic_memo, render_llm_summary, render_memo_pdf

client = TestClient(app)


def _pid(name: str, saison: str) -> int:
    return search_players(query=name, saison=saison, limit=1).players[0].player_id


def test_kyrie_scenario_evaluate_memo_and_pdf():
    s = "2022-23"
    pa = [_pid("Spencer Dinwiddie", s), _pid("Dorian Finney-Smith", s)]
    pb = [_pid("Kyrie Irving", s), _pid("Markieff Morris", s)]
    ovr = {pa[0]: 20_200_000, pa[1]: 12_400_000, pb[0]: 36_900_000, pb[1]: 1_800_000}

    with TestClient(app) as tc:
        c = tc.post(
            "/scenarios",
            json={
                "name": "Kyrie 2022-23",
                "team_id": 1610612742,
                "saison": s,
                "move_type": "trade",
                "payload": {
                    "team_a": "DAL",
                    "team_b": "BKN",
                    "players_a": pa,
                    "players_b": pb,
                    "salary_overrides": ovr,
                    "state_source": "fixture",
                },
            },
        )
        assert c.status_code == 201
        sid = c.json()["id"]

        ev = tc.post(f"/scenarios/{sid}/evaluate")
        assert ev.status_code == 200
        assert ev.json()["verdict"] == "OK"

        pdf_r = tc.post(f"/scenarios/{sid}/memo")
        assert pdf_r.status_code == 200
        assert pdf_r.headers["content-type"] == "application/pdf"
        assert pdf_r.content[:4] == b"%PDF"

        out_pdf = Path("tests/kyrie_memo_sample.pdf")
        out_pdf.write_bytes(pdf_r.content)

        tc.delete(f"/scenarios/{sid}")


def test_llm_injection_rejected_and_fallback():
    facts = build_facts({
        "id": 1,
        "name": "Test",
        "saison": "2022-23",
        "last_evaluation": {
            "overall_verdict": "OK",
            "team_a": {"team_name": "DAL", "verdict": "OK", "cba_rule": "CBA OK", "total_salary_out": 32_600_000},
            "team_b": {"team_name": "BKN", "verdict": "OK", "cba_rule": "CBA OK", "total_salary_out": 38_700_000},
        },
    })
    # LLM simulé qui injecte un nombre littéral inventé (99.9)
    summary, ok = render_llm_summary(facts, llm_fn=lambda _p: "Le surplus est de 99.9 M$.")
    assert ok is False
    assert summary == "résumé automatique indisponible"
    memo = render_deterministic_memo(facts, summary_text=summary)
    assert "résumé automatique indisponible" in memo


def test_negative_control_memo_displays_non_and_rule():
    facts = build_facts({
        "id": 2,
        "name": "Irving vs DFS",
        "saison": "2022-23",
        "last_evaluation": {
            "overall_verdict": "NON",
            "team_a": {"team_name": "DAL", "verdict": "NON", "cba_rule": "check_trade_matching: Max 15,600,000$"},
            "team_b": {"team_name": "BKN", "verdict": "OK", "cba_rule": "CBA OK"},
        },
    })
    memo = render_deterministic_memo(facts)
    assert "Verdict global : Illégal (NON)" in memo
    assert "check_trade_matching" in memo
    


def test_compare_two_scenarios():
    with TestClient(app) as tc:
        s1 = tc.post("/scenarios", json={"name": "S1", "team_id": 1610612743, "saison": "2024-25", "move_type": "trade", "payload": {"salary_out": 15_000_000, "salary_in": 15_000_000}}).json()["id"]
        s2 = tc.post("/scenarios", json={"name": "S2", "team_id": 1610612743, "saison": "2024-25", "move_type": "trade", "payload": {"salary_out": 20_000_000, "salary_in": 20_000_000}}).json()["id"]

        comp = tc.get("/scenarios/compare", params={"ids": f"{s1},{s2}"})
        assert comp.status_code == 200
        data = comp.json()
        assert len(data["scenarios"]) == 2
        assert "conservateur" in data["scenarios"][0]["conservative_interval_label"]

        tc.delete(f"/scenarios/{s1}")
        tc.delete(f"/scenarios/{s2}")
