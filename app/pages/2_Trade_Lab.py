"""
app / pages / 2_Trade_Lab.py
Page "Trade Lab" : évaluation bilatérale de trade, P10-P90, impact cap, correction auto.
Appelle UNIQUEMENT l'API FastAPI.
"""

import os
import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Trade Lab", layout="wide")
API_URL = st.session_state.get("api_url", os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000"))

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]

st.title("⚖️ Trade Lab")
st.info("Données : saison 2025-26 (instantané)")
saison = st.selectbox("Saison", ["2025-26", "2024-25"], index=0)


def _fetch_team_players(team_abbr: str, saison: str) -> dict[str, int]:
    try:
        r = httpx.get(
            f"{API_URL}/players/search",
            params={"team": team_abbr, "saison": saison, "limit": 30},
            timeout=10.0,
        )
        r.raise_for_status()
        players = r.json().get("players", [])
        return {
            f"{p['player_name']} ({p['cap_hit']:,} $)" if p.get("cap_hit") else p["player_name"]: p["player_id"]
            for p in players
        }
    except Exception:
        return {}


col_a, col_b = st.columns(2)
with col_a:
    team_a = st.selectbox("Équipe A", NBA_TEAMS, index=NBA_TEAMS.index("DEN"), key="tl_ta")
    map_a = _fetch_team_players(team_a, saison)
    sel_a = st.multiselect("Joueurs sortants (Équipe A)", list(map_a.keys()), key="tl_pa")
    pids_a = [map_a[k] for k in sel_a]

with col_b:
    team_b = st.selectbox("Équipe B", NBA_TEAMS, index=NBA_TEAMS.index("BOS"), key="tl_tb")
    map_b = _fetch_team_players(team_b, saison)
    sel_b = st.multiselect("Joueurs sortants (Équipe B)", list(map_b.keys()), key="tl_pb")
    pids_b = [map_b[k] for k in sel_b]


def _render_verdict_badge(verdict: str, label: str):
    if verdict == "OK":
        st.success(f"**{label} : OK**")
    elif verdict == "NON":
        st.error(f"**{label} : NON**")
    else:
        st.warning(f"**{label} : NON VÉRIFIÉ**")


if st.button("Évaluer le trade", type="primary"):
    try:
        resp = httpx.post(
            f"{API_URL}/trades/evaluate",
            json={
                "team_a": team_a,
                "team_b": team_b,
                "players_a": pids_a,
                "players_b": pids_b,
                "saison": saison,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        st.session_state["last_trade_eval"] = resp.json()
    except Exception as exc:
        st.error(f"Erreur API /trades/evaluate : {exc}")

eval_data = st.session_state.get("last_trade_eval")
if eval_data:
    from app.ui_helpers import format_non_verifie_banner

    nv_msg = format_non_verifie_banner(eval_data)
    if nv_msg:
        st.warning(nv_msg)
    else:
        _render_verdict_badge(eval_data["overall_verdict"], "Verdict global")

        c1, c2 = st.columns(2)
        for col, side_key in ((c1, "team_a"), (c2, "team_b")):
            side = eval_data[side_key]
            with col:
                _render_verdict_badge(side["verdict"], side["team_name"])
                st.caption(f"Règle CBA : {side['cba_rule']}")
                st.metric("Salaire sortant", f"{side['total_salary_out']:,} $")
                st.metric("Valeur sortante", f"{side['total_value_out']:,} $")
                st.metric("Cap avant → après", f"{side['cap_before']:,} $ → {side['cap_after']:,} $")
                if side["players_out"]:
                    st.markdown("**Détail joueurs (facteurs globaux du modèle)**")
                    st.dataframe(pd.DataFrame(side["players_out"]), use_container_width=True)

    with st.expander("Règles non modélisées", expanded=True):
        for r in eval_data.get("rules_not_modeled", []):
            st.write(f"- `{r}`")
        st.caption(f"Données au : {eval_data.get('data_as_of')}")

    if eval_data["overall_verdict"] == "NON":
        if st.button("Corriger automatiquement"):
            try:
                fix_resp = httpx.post(
                    f"{API_URL}/trades/fix",
                    json={"team_a": team_a, "team_b": team_b, "saison": saison, "n_solutions": 3},
                    timeout=25.0,
                )
                fix_resp.raise_for_status()
                fix_data = fix_resp.json()
                st.subheader("Alternatives légales proposées")
                if fix_data["alternatives"]:
                    st.dataframe(pd.DataFrame(fix_data["alternatives"]), use_container_width=True)
                else:
                    st.info("Aucune alternative trouvée dans le pool CP-SAT.")
            except Exception as exc:
                st.error(f"Erreur API /trades/fix : {exc}")

    st.divider()
    sc_name = st.text_input("Nom du scénario à sauvegarder", value=f"Trade {team_a} - {team_b} ({saison})")
    if st.button("Enregistrer comme scénario"):
        try:
            create_r = httpx.post(
                f"{API_URL}/scenarios",
                json={
                    "name": sc_name,
                    "team_id": eval_data["team_a"]["team_id"],
                    "saison": saison,
                    "move_type": "trade",
                    "payload": {
                        "team_a": team_a,
                        "team_b": team_b,
                        "players_a": pids_a,
                        "players_b": pids_b,
                    },
                },
                timeout=10.0,
            )
            create_r.raise_for_status()
            sc_id = create_r.json()["id"]
            httpx.post(f"{API_URL}/scenarios/{sc_id}/evaluate", timeout=20.0)
            st.success(f"Scénario #{sc_id} enregistré et évalué !")
        except Exception as exc:
            st.error(f"Erreur sauvegarde scénario : {exc}")
