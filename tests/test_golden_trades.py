"""Tests des golden trades historiques (Kyrie, contrôle négatif, Gobert, Towns)."""

from pathlib import Path
import yaml
from fastapi.testclient import TestClient

from Composant1 import search_players
from api.main import app

client = TestClient(app)


def _pid(name: str, saison: str) -> int:
    r = search_players(query=name, saison=saison, limit=1)
    assert r.players, f"Joueur introuvable: {name} ({saison})"
    return r.players[0].player_id


def _run_fixture(fname: str) -> dict:
    fx = yaml.safe_load((Path("tests/golden_trades") / fname).read_text(encoding="utf-8"))
    s = fx["saison"]
    pa = [_pid(p["name"], s) for p in fx["players_a"]]
    pb = [_pid(p["name"], s) for p in fx["players_b"]]
    ovr = {
        _pid(p["name"], s): p["cap_hit"]
        for p in fx["players_a"] + fx["players_b"]
    }
    return client.post(
        "/trades/evaluate",
        json={
            "team_a": fx["team_a"],
            "team_b": fx["team_b"],
            "players_a": pa,
            "players_b": pb,
            "saison": s,
            "salary_overrides": ovr,
            "state_source": "fixture",
        },
    ).json()


def test_golden_kyrie_ok_and_negative_control():
    res = _run_fixture("kyrie_2022_23.yaml")
    assert res["overall_verdict"] == "OK"

    i_dfs = _pid("Dorian Finney-Smith", "2022-23")
    i_kyr = _pid("Kyrie Irving", "2022-23")
    neg = client.post(
        "/trades/evaluate",
        json={
            "team_a": "DAL",
            "team_b": "BKN",
            "players_a": [i_dfs],
            "players_b": [i_kyr],
            "saison": "2022-23",
            "salary_overrides": {i_dfs: 12_400_000, i_kyr: 36_900_000},
            "state_source": "fixture",
        },
    ).json()
    assert neg["overall_verdict"] == "NON"


def test_golden_gobert_ok():
    res = _run_fixture("gobert_2022_23.yaml")
    assert res["overall_verdict"] == "OK"


def test_golden_towns_non():
    res = _run_fixture("towns_2024_25.yaml")
    assert res["overall_verdict"] == "NON"
