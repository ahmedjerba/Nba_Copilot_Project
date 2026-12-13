"""Tests de cohérence stricte sur MemoFacts, le rendu déterministe et les 2 PDFs livrables."""

from pathlib import Path
from fastapi.testclient import TestClient

from Composant1 import search_players
from api.main import app
from api.memo import build_facts, render_deterministic_memo


def _pid(name: str, saison: str) -> int:
    return search_players(query=name, saison=saison, limit=1).players[0].player_id


def _assert_facts_consistency(facts, memo_text: str):
    # 1. surplus_joueur == valeur - salaire_utilisé
    for p in facts.players_a + facts.players_b:
        assert p.surplus == p.valeur_dollars - p.salary

    # 2. total_envoye == somme des joueurs
    assert facts.team_a.salary_out == sum(p.salary for p in facts.players_a)
    assert facts.team_b.salary_out == sum(p.salary for p in facts.players_b)

    # 3. cap_apres == cap_avant - envoye + recu
    if facts.team_a.cap_before:
        assert facts.team_a.cap_after == facts.team_a.cap_before - facts.team_a.salary_out + facts.team_a.salary_in
    if facts.team_b.cap_before:
        assert facts.team_b.cap_after == facts.team_b.cap_before - facts.team_b.salary_out + facts.team_b.salary_in

    # 4. Mêmes totaux présents dans le texte du mémo
    assert f"{facts.team_a.salary_out:,} $" in memo_text
    assert f"{facts.team_b.salary_out:,} $" in memo_text


def test_kyrie_consistency_and_pdf():
    s = "2022-23"
    pa = [_pid("Spencer Dinwiddie", s), _pid("Dorian Finney-Smith", s)]
    pb = [_pid("Kyrie Irving", s), _pid("Markieff Morris", s)]
    ovr = {pa[0]: 20_200_000, pa[1]: 12_400_000, pb[0]: 36_900_000, pb[1]: 1_800_000}

    with TestClient(app) as tc:
        c = tc.post(
            "/scenarios",
            json={
                "name": "Kyrie Irving à Dallas",
                "team_id": 1610612742,
                "saison": s,
                "move_type": "trade",
                "payload": {
                    "team_a": "DAL",
                    "team_b": "BKN",
                    "players_a": pa,
                    "players_b": pb,
                    "picks_out": ["1er tour 2029", "2x 2e tour"],
                    "picks_in": [],
                    "salary_overrides": ovr,
                    "state_source": "fixture",
                },
            },
        )
        sid = c.json()["id"]
        ev = tc.post(f"/scenarios/{sid}/evaluate")
        assert ev.status_code == 200
        assert ev.json()["verdict"] == "OK"

        sc_dict = tc.get(f"/scenarios/{sid}").json()
        facts = build_facts(sc_dict)
        memo_text = render_deterministic_memo(facts)
        _assert_facts_consistency(facts, memo_text)
        assert "non évalué (saison historique)" in memo_text
        assert "non évalués par le modèle" in memo_text
        assert "cba_2022-23.yaml" in memo_text

        pdf_r = tc.post(f"/scenarios/{sid}/memo")
        assert pdf_r.status_code == 200
        Path("tests/kyrie_memo_sample.pdf").write_bytes(pdf_r.content)
        tc.delete(f"/scenarios/{sid}")


def test_2025_26_db_scenario_consistency_and_pdf():
    s = "2025-26"
    pa = [_pid("Nikola Jokic", s)]
    pb = [_pid("Jaylen Brown", s)]

    with TestClient(app) as tc:
        c = tc.post(
            "/scenarios",
            json={
                "name": "Scénario hypothétique 2025-26 (DEN - BOS)",
                "team_id": 1610612743,
                "saison": s,
                "move_type": "trade",
                "notes": "Scénario hypothétique via base de données (sans fixture), équipes vérifiées.",
                "payload": {
                    "team_a": "DEN",
                    "team_b": "BOS",
                    "players_a": pa,
                    "players_b": pb,
                    "state_source": "db_snapshot",
                },
            },
        )
        sid = c.json()["id"]
        ev = tc.post(f"/scenarios/{sid}/evaluate")
        assert ev.status_code == 200

        sc_dict = tc.get(f"/scenarios/{sid}").json()
        facts = build_facts(sc_dict)
        memo_text = render_deterministic_memo(facts)
        _assert_facts_consistency(facts, memo_text)
        assert "hypothétique" in memo_text.lower()
        assert "cba_2025-26.yaml" in memo_text

        pdf_r = tc.post(f"/scenarios/{sid}/memo")
        assert pdf_r.status_code == 200
        Path("tests/scenario_2025_26_db_sample.pdf").write_bytes(pdf_r.content)
        tc.delete(f"/scenarios/{sid}")
