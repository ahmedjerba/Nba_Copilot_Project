"""Tests de régression C4 : gestion des aprons null sur 2021-22 et 2022-23."""

import pytest
from Composant4.cba_service import tool_check_move, tool_get_team_state


@pytest.mark.parametrize("saison", ["2021-22", "2022-23"])
def test_c4_null_aprons_do_not_crash(saison: str):
    state = tool_get_team_state({"team_id": 1610612743, "saison": saison})
    assert state.success is True

    chk = tool_check_move({
        "team_id": 1610612743,
        "saison": saison,
        "total_cap_hit": state.total_cap_hit,
        "total_base_salary": state.total_base_salary,
        "nb_joueurs": state.nb_joueurs,
        "move_type": "TRADE",
        "salary_out": 20_000_000,
        "salary_in": 20_000_000,
    })
    assert chk.success is True
    assert chk.status == "legalje"
