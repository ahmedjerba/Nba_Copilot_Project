"""
app / pages / 5_Trade_Lab.py
Trade Lab : deux vestiaires opposés, évaluation CBA, correction auto et sauvegarde scénario.
"""

import httpx
import pandas as pd
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, NBA_TEAMS, fmt_m, render_sidebar
from app.ui_helpers import format_non_verifie_banner

st.set_page_config(page_title="Trade Lab", layout="wide")
team_a, saison = render_sidebar()
render_team_header(team_a, saison, "Trade Lab")


def _fetch_players(t: str) -> dict[str, int]:
    try:
        r = httpx.get(f"{API_URL}/players/search", params={"team": t, "saison": saison, "limit": 30}, timeout=10.0)
        r.raise_for_status()
        return {f"{p['player_name']} ({fmt_m(p.get('cap_hit'))})": p["player_id"] for p in r.json().get("players", [])}
    except Exception:
        return {}


col_a, col_mid, col_b = st.columns([2, 1, 2])
with col_a:
    st.markdown(f"### Vestiaire {team_a}")
    map_a = _fetch_players(team_a)
    sel_a = st.multiselect("Joueurs sortants", list(map_a.keys()), key="tl_a")
    pids_a = [map_a[k] for k in sel_a]

with col_b:
    default_b = "BOS" if team_a != "BOS" else "DEN"
    team_b = st.selectbox("Franchise partenaire", NBA_TEAMS, index=NBA_TEAMS.index(default_b), key="tl_tb")
    map_b = _fetch_players(team_b)
    sel_b = st.multiselect("Joueurs sortants (partenaire)", list(map_b.keys()), key="tl_b")
    pids_b = [map_b[k] for k in sel_b]

with col_mid:
    st.markdown("### ⇄")
    if st.button("Évaluer", type="primary", use_container_width=True):
        r = httpx.post(
            f"{API_URL}/trades/evaluate",
            json={"team_a": team_a, "team_b": team_b, "players_a": pids_a, "players_b": pids_b, "saison": saison},
            timeout=20.0,
        )
        if r.status_code == 200:
            st.session_state["last_trade_eval"] = r.json()
        else:
            st.error(r.text)

eval_data = st.session_state.get("last_trade_eval")
if eval_data:
    nv = format_non_verifie_banner(eval_data)
    if nv:
        st.warning(nv)
    else:
        v = eval_data["overall_verdict"]
        if v == "OK":
            st.success("VERDICT GLOBAL : LÉGAL (OK)")
        elif v == "NON":
            st.error("VERDICT GLOBAL : ILLÉGAL (NON)")
        else:
            st.warning("VERDICT GLOBAL : NON VÉRIFIÉ")

        c1, c2 = st.columns(2)
        for col, key in ((c1, "team_a"), (c2, "team_b")):
            side = eval_data[key]
            with col:
                st.markdown(f"**{side['team_name']}** — `{side['verdict']}`")
                st.caption(f"Règle : {side['cba_rule']}")
                st.metric("Salaire sortant", fmt_m(side["total_salary_out"]))
                st.metric("Cap avant → après", f"{fmt_m(side['cap_before'])} → {fmt_m(side['cap_after'])}")

        if eval_data["overall_verdict"] == "NON":
            if st.button("Corriger automatiquement"):
                fr = httpx.post(
                    f"{API_URL}/trades/fix",
                    json={"team_a": team_a, "team_b": team_b, "players_a": pids_a, "players_b": pids_b, "saison": saison, "n_solutions": 3},
                    timeout=25.0,
                )
                if fr.status_code == 200:
                    fd = fr.json()
                    if fd.get("message"):
                        st.info(fd["message"])
                    if fd.get("alternatives"):
                        st.dataframe(pd.DataFrame(fd["alternatives"]), use_container_width=True)

        sc_name = st.text_input("Nom du scénario", value=f"Trade {team_a} - {team_b} ({saison})")
        if st.button("Enregistrer comme scénario"):
            cr = httpx.post(
                f"{API_URL}/scenarios",
                json={
                    "name": sc_name,
                    "team_id": eval_data["team_a"]["team_id"],
                    "saison": saison,
                    "move_type": "trade",
                    "payload": {"team_a": team_a, "team_b": team_b, "players_a": pids_a, "players_b": pids_b},
                },
                timeout=10.0,
            )
            if cr.status_code == 201:
                sid = cr.json()["id"]
                httpx.post(f"{API_URL}/scenarios/{sid}/evaluate", timeout=20.0)
                st.success(f"Scénario #{sid} enregistré !")
