"""
app / pages / 6_Signer_ou_liberer.py
Signer ou libérer : vérification CBA des mouvements SIGN et WAIVE via POST /moves/check.
"""

import httpx
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, fmt_m, render_sidebar

st.set_page_config(page_title="Signer ou libérer", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Signer ou libérer (CBA)")

st_r = httpx.get(f"{API_URL}/teams/{team}/state", params={"saison": saison}, timeout=10.0)
if st_r.status_code != 200:
    st.error("État financier indisponible.")
    st.stop()

state = st_r.json()
st.caption(f"Masse actuelle : {fmt_m(state['total_cap_hit'])} | Cap Space : {fmt_m(state['cap_space'])} | Roster : {state['nb_joueurs']} joueurs")

move_type = st.radio("Type de mouvement", ["SIGN", "WAIVE"], horizontal=True)
if move_type == "SIGN":
    salary_offer = st.number_input("Salaire proposé ($)", min_value=500_000, value=12_000_000, step=500_000)
    exc = st.selectbox("Exception utilisée", ["NONE", "MLE_NON_TAXPAYER", "MLE_TAXPAYER", "BI_ANNUAL", "MINI_MLE"])
    payload = {
        "team_id": state["team_id"],
        "saison": saison,
        "total_cap_hit": state["total_cap_hit"],
        "total_base_salary": state["total_base_salary"],
        "nb_joueurs": state["nb_joueurs"],
        "move_type": "SIGN",
        "salary_offer": int(salary_offer),
        "exception": exc,
    }
else:
    sr = httpx.get(f"{API_URL}/players/search", params={"team": team, "saison": saison, "limit": 25}, timeout=10.0)
    players = [p for p in (sr.json().get("players", []) if sr.status_code == 200 else []) if p.get("cap_hit")]
    opts = {f"{p['player_name']} ({fmt_m(p['cap_hit'])})": p for p in players}
    sel_lbl = st.selectbox("Joueur à libérer", list(opts.keys())) if opts else None
    p_sel = opts[sel_lbl] if sel_lbl else None
    payload = {
        "team_id": state["team_id"],
        "saison": saison,
        "total_cap_hit": state["total_cap_hit"],
        "total_base_salary": state["total_base_salary"],
        "nb_joueurs": state["nb_joueurs"],
        "move_type": "WAIVE",
        "players_out": [{"player_id": p_sel["player_id"], "player_name": p_sel["player_name"], "cap_hit": p_sel["cap_hit"]}] if p_sel else [],
    }

if st.button("Vérifier la légalité CBA", type="primary"):
    cr = httpx.post(f"{API_URL}/moves/check", json=payload, timeout=15.0)
    if cr.status_code == 200:
        res = cr.json()
        if res["verdict"] == "OK":
            st.success(f"LÉGAL — {res['cba_rule']}")
        elif res["verdict"] == "NON":
            st.error(f"ILLÉGAL — {res['cba_rule']}")
        else:
            st.warning(f"NON VÉRIFIÉ — {res['cba_rule']}")
    else:
        st.error(cr.text)
