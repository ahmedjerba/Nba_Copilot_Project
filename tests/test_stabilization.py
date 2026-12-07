"""Tests unitaires minimaux de stabilisation (C1 search_players, C3 get_player_value, C4 check_move)."""

from Composant1 import search_players, SearchPlayersResponse
from Composant3 import get_player_value, PlayerValueResponse
from Composant4.cba_service import tool_check_move


def test_search_players_schema_and_call():
    res = search_players(query="Jokic", saison="2025-26")
    assert isinstance(res, SearchPlayersResponse)
    assert res.saison == "2025-26"
    assert res.total_found == len(res.players)


def test_get_player_value_schema_and_call():
    res = get_player_value(player_id=203999, saison="2025-26")
    assert isinstance(res, PlayerValueResponse)
    assert res.player_id == 203999
    assert res.saison == "2025-26"


def test_check_move_trade_with_salary_amounts_and_mini_mle():
    out = tool_check_move({
        "team_id": 1610612743,
        "saison": "2025-26",
        "total_cap_hit": 180_000_000,
        "total_base_salary": 175_000_000,
        "nb_joueurs": 14,
        "move_type": "TRADE",
        "salary_out": 20_000_000,
        "salary_in": 22_000_000,
        "exception": "MINI_MLE",
    })
    assert out.success is True
    assert out.status in ("legal", "illegal")
