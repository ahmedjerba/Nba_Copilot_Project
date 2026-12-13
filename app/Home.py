"""
app / Home.py
Point d'entrée Streamlit multi-pages (appelle uniquement l'API FastAPI).
Lancement : streamlit run app/Home.py
"""

import os
import streamlit as st

st.set_page_config(page_title="NBA Front-Office Copilot", layout="wide")

API_URL = os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000")
st.session_state.setdefault("api_url", API_URL)

st.title("🏀 NBA Front-Office Copilot")
st.info("Données : saison 2025-26 (instantané)")
st.markdown(
    """
Bienvenue dans l'interface de décision Front-Office. Utilisez le menu latéral pour naviguer :
- **Mon équipe** : Cap sheet pluriannuel sur 3 saisons, contrats expirants, jauges Luxury Tax & Aprons.
- **Trade Lab** : Simulation bilatérale de trades, valorisation `[P10 - P90]`, impact cap et correction automatique.
"""
)
st.info(f"API configurée : `{st.session_state['api_url']}`")
