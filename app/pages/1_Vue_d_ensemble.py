"""
app / pages / 1_Vue_d_ensemble.py
Vue d'ensemble : cap, taxe, aprons, effectif en cartes, demi-terrain SVG, expirants, projection 3 saisons.
"""

import httpx
import pandas as pd
import streamlit as st

from app.components import render_cap_gauge, render_half_court_svg, render_player_card, render_team_header
from app.theme import API_URL, fmt_m, render_sidebar

st.set_page_config(page_title="Vue d'ensemble", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Vue d'ensemble")

try:
    proj_r = httpx.get(f"{API_URL}/teams/{team}/cap-projection", params={"base_saison": saison, "seasons": 3}, timeout=15.0)
    proj_r.raise_for_status()
    proj_data = proj_r.json()
except Exception as exc:
    st.error(f"Impossible de charger les projections ({exc})")
    st.stop()

p0 = proj_data["projections"][0]
render_cap_gauge(
    p0["total_cap_hit"],
    p0["salary_cap"],
    p0["luxury_tax_threshold"],
    p0.get("first_apron_threshold"),
    p0.get("second_apron_threshold"),
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Marge sous le cap", fmt_m(p0["cap_space"]))
k2.metric("Distance Luxury Tax", fmt_m(p0["distance_to_tax"]))
k3.metric("Distance 1er Apron", fmt_m(p0.get("distance_to_first_apron")))
k4.metric("Distance 2e Apron", fmt_m(p0.get("distance_to_second_apron")))

st.subheader("Projection sur 3 saisons")
df_proj = pd.DataFrame([
    {
        "Saison": p["saison"],
        "Masse (M$)": round(p["total_cap_hit"] / 1e6, 2),
        "Cap (M$)": round(p["salary_cap"] / 1e6, 2),
        "Dist. Tax (M$)": round(p["distance_to_tax"] / 1e6, 2),
        "Expirants": len(p["expiring_contracts"]),
    }
    for p in proj_data["projections"]
])
st.dataframe(df_proj, use_container_width=True)

st.subheader("Effectif & Demi-terrain")
try:
    pl_r = httpx.get(f"{API_URL}/players/search", params={"team": team, "saison": saison, "limit": 30}, timeout=15.0)
    pl_r.raise_for_status()
    all_players = pl_r.json().get("players", [])
except Exception:
    all_players = []

under_contract = [p for p in all_players if p.get("cap_hit") is not None]
without_contract = [p for p in all_players if p.get("cap_hit") is None]

col_cards, col_court = st.columns([2, 1])
with col_court:
    st.markdown("**Placement par poste**")
    render_half_court_svg(under_contract)

with col_cards:
    st.markdown(f"**Joueurs sous contrat ({len(under_contract)})**")
    cols = st.columns(2)
    for idx, p in enumerate(under_contract):
        with cols[idx % 2]:
            render_player_card(p["player_id"], p["player_name"], p.get("position"), p.get("cap_hit"))

if without_contract:
    with st.expander(f"Joueurs sans contrat en {saison} ({len(without_contract)})"):
        st.dataframe(pd.DataFrame([{"Joueur": p["player_name"], "Poste": p.get("position") or "n.d.", "Salaire": "n.d."} for p in without_contract]), use_container_width=True)

with st.expander("Contrats expirants"):
    for p in proj_data["projections"]:
        st.markdown(f"**{p['saison']}** : " + (", ".join(e["player_name"] for e in p["expiring_contracts"]) or "Aucun"))
with st.expander("🔍 Détails complets (JSON API)"):
    st.json(proj_data)
