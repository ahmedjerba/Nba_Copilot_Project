"""
app / pages / 1_Mon_equipe.py
Page "Mon équipe" : cap sheet 3 saisons, contrats expirants, jauges apron/tax.
Appelle UNIQUEMENT l'API FastAPI.
"""

import os
import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Mon équipe — Cap Sheet", layout="wide")
API_URL = st.session_state.get("api_url", os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000"))

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]

st.title("📊 Mon équipe — Cap Sheet Pluriannuel")
st.info("Données : saison 2025-26 (instantané)")

col1, col2 = st.columns([1, 1])
team = col1.selectbox("Franchise", NBA_TEAMS, index=NBA_TEAMS.index("DEN"))
base_saison = col2.selectbox("Saison de départ", ["2025-26", "2024-25"], index=0)

try:
    resp = httpx.get(
        f"{API_URL}/teams/{team}/cap-projection",
        params={"base_saison": base_saison, "seasons": 3},
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
except Exception as exc:
    st.error(f"Impossible de joindre l'API ({API_URL}) : {exc}")
    st.stop()

st.subheader(f"{data['team_name']} ({data['abbreviation']})")
st.caption(f"Données au : {data['data_as_of']}")

projections = data["projections"]
df_proj = pd.DataFrame([
    {
        "Saison": p["saison"],
        "Masse salariale ($)": p["total_cap_hit"],
        "Salary Cap ($)": p["salary_cap"],
        "Cap Space ($)": p["cap_space"],
        "Dist. Luxury Tax ($)": p["distance_to_tax"],
        "Dist. 1er Apron ($)": p["distance_to_first_apron"],
        "Dist. 2e Apron ($)": p["distance_to_second_apron"],
    }
    for p in projections
])
st.dataframe(df_proj, use_container_width=True)

st.subheader("Évolution de la masse salariale")
chart_df = df_proj.set_index("Saison")[["Masse salariale ($)", "Salary Cap ($)"]]
st.bar_chart(chart_df)

st.subheader("Jauges Luxury Tax & Aprons (Saison courante)")
p0 = projections[0]
j1, j2, j3 = st.columns(3)
j1.metric("Distance Luxury Tax", f"{p0['distance_to_tax']:,} $")
j2.metric("Distance 1er Apron", f"{p0['distance_to_first_apron']:,} $" if p0["distance_to_first_apron"] is not None else "N/A")
j3.metric("Distance 2e Apron", f"{p0['distance_to_second_apron']:,} $" if p0["distance_to_second_apron"] is not None else "N/A")

st.subheader("Contrats qui expirent")
for p in projections:
    with st.expander(f"Expirants {p['saison']} ({len(p['expiring_contracts'])} joueur(s))"):
        if p["expiring_contracts"]:
            st.dataframe(pd.DataFrame(p["expiring_contracts"]), use_container_width=True)
        else:
            st.write("Aucun contrat expirant.")

if data.get("assumptions"):
    st.info("**Hypothèses :** " + " | ".join(data["assumptions"]))
