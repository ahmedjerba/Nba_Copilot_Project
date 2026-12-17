"""
app / pages / 3_Comparer.py
Comparer : profils proches, au même âge, duel libre et radar superposé.
"""

import httpx
import pandas as pd
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, render_sidebar

st.set_page_config(page_title="Comparer", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Comparables & Duel")

q1 = st.text_input("Rechercher le joueur cible", value="Nikola Jokic")
r1 = httpx.get(f"{API_URL}/players/search", params={"query": q1, "saison": saison, "limit": 5}, timeout=10.0)
p1_list = r1.json().get("players", []) if r1.status_code == 200 else []
if not p1_list:
    st.info("Saisissez un nom de joueur valide.")
    st.stop()

p1 = p1_list[0]
mode = st.radio("Mode de comparaison", ["current", "historical"], horizontal=True)
k = st.slider("Nombre de comparables", 1, 10, 5)

cr = httpx.get(f"{API_URL}/players/{p1['player_id']}/comparables", params={"season": saison, "mode": mode, "k": k}, timeout=15.0)
if cr.status_code == 200:
    cdata = cr.json()
    st.write(f"**Archétype :** `{cdata['archetype']}` (confiance : `{cdata['confidence']}`)")
    if cdata.get("comparables"):
        st.dataframe(pd.DataFrame(cdata["comparables"]), use_container_width=True)
else:
    st.warning("Comparables indisponibles pour ce joueur sur cette saison.")

st.divider()
st.subheader("Duel face-à-face & Radar")
q2 = st.text_input("Second joueur pour le duel", value="Joel Embiid")
r2 = httpx.get(f"{API_URL}/players/search", params={"query": q2, "saison": saison, "limit": 5}, timeout=10.0)
p2_list = r2.json().get("players", []) if r2.status_code == 200 else []

if p2_list:
    p2 = p2_list[0]
    pr1 = httpx.get(f"{API_URL}/players/{p1['player_id']}/profile", params={"saison": saison}, timeout=10.0)
    pr2 = httpx.get(f"{API_URL}/players/{p2['player_id']}/profile", params={"saison": saison}, timeout=10.0)
    if pr1.status_code == 200 and pr2.status_code == 200:
        d1, d2 = pr1.json(), pr2.json()
        metrics = ["pts_per100_shrunk", "ast_per100_shrunk", "reb_per100_shrunk", "stl_per100_shrunk", "blk_per100_shrunk", "ts_pct", "usg_pct", "pie"]
        df_radar = pd.DataFrame({
            "Métrique": metrics,
            p1["player_name"]: [d1.get(m) or 0 for m in metrics],
            p2["player_name"]: [d2.get(m) or 0 for m in metrics],
        }).set_index("Métrique")
        st.bar_chart(df_radar)
    else:
        st.info("Profil statistique incomplet pour un des deux joueurs sur cette saison.")
