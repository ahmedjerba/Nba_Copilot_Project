"""
app / pages / 2_Joueurs.py
Joueurs : recherche, fiche détaillée, valeur P10-P90, surplus, rôle, lien vers Trade Lab.
"""

import httpx
import streamlit as st

from app.components import render_player_card, render_team_header
from app.theme import API_URL, fmt_m, render_sidebar

st.set_page_config(page_title="Joueurs", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Exploration des joueurs")

c1, c2, c3 = st.columns([2, 1, 1])
q = c1.text_input("Nom du joueur", value="")
pos = c2.selectbox("Poste", ["Tous", "Guard", "Forward", "Center", "SF", "PF", "PG", "SG", "C"])
only_team = c3.checkbox("Limiter à la franchise active", value=False)

try:
    r = httpx.get(
        f"{API_URL}/players/search",
        params={
            "query": q or None,
            "team": team if only_team else None,
            "position": None if pos == "Tous" else pos,
            "saison": saison,
            "limit": 25,
        },
        timeout=15.0,
    )
    r.raise_for_status()
    players = r.json().get("players", [])
except Exception as exc:
    st.error(f"Erreur recherche : {exc}")
    st.stop()

if not players:
    st.info("Aucun joueur trouvé pour ces critères.")
    st.stop()

options = {f"{p['player_name']} ({p.get('team_name') or 'équipe inconnue'}) — {fmt_m(p.get('cap_hit'))}": p for p in players}
sel_label = st.selectbox("Sélectionner un joueur", list(options.keys()))
sel = options[sel_label]
pid = sel["player_id"]

col_card, col_val = st.columns([1, 2])
with col_val:
    try:
        vr = httpx.get(f"{API_URL}/players/{pid}/value", params={"saison": saison}, timeout=15.0)
        val = vr.json() if vr.status_code == 200 else {}
    except Exception:
        val = {}

    try:
        cr = httpx.get(f"{API_URL}/players/{pid}/comparables", params={"season": saison, "k": 1}, timeout=15.0)
        comp = cr.json() if cr.status_code == 200 else {}
    except Exception:
        comp = {}

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Valeur estimée", fmt_m(val.get("valeur_dollars")))
    m2.metric("Salaire", fmt_m(val.get("cap_hit")))
    m3.metric("Surplus", fmt_m(val.get("surplus")))
    m4.metric("Rôle", comp.get("archetype", "n.d."))

    p10, p90 = val.get("p10_dollars"), val.get("p90_dollars")
    st.caption(f"Intervalle [P10 - P90] : {fmt_m(p10)} — {fmt_m(p90)} | Facteurs globaux du modèle")
    if st.button("Envoyer vers le Trade Lab"):
        st.session_state["tl_prefill_player"] = pid
        st.switch_page("pages/5_Trade_Lab.py")

with col_card:
    render_player_card(pid, sel["player_name"], sel.get("position"), sel.get("cap_hit"), val.get("surplus"), val.get("signal"))
    with st.expander("🔍 Détails complets (JSON API)"):
        st.json({"player": sel, "valuation": val})
