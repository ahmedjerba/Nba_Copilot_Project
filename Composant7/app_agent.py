"""
Composant7 / app_agent.py
Interface Streamlit de test pour le Copilote NBA (avec LLM - Composant 6).
Lancement : streamlit run Composant7/app_agent.py
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from Composant6 import run_copilot

st.set_page_config(page_title="NBA Copilot — Agent LLM", layout="wide")
st.title("🏀 NBA Front-Office Copilot (Avec LLM)")

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
SAISONS = ["2025-26", "2024-25", "2023-24", "2022-23", "2021-22"]

with st.sidebar:
    st.header("Paramètres")
    use_team = st.checkbox("Spécifier une équipe", value=True)
    user_team = st.selectbox("Équipe (GM)", NBA_TEAMS, index=NBA_TEAMS.index("DEN")) if use_team else None
    saison = st.selectbox("Saison", SAISONS, index=0)
    thread_id = st.text_input("Thread ID", value="streamlit-test-1")

query = st.text_area(
    "Votre question au Copilote",
    value="Trouve-moi un ailier sous 15 M$ pour 2025-26 et vérifie sa valeur.",
    height=100,
)

if st.button("Envoyer au Copilote", type="primary"):
    if not query.strip():
        st.warning("Veuillez saisir une question.")
    else:
        with st.spinner("Exécution du graphe LangGraph..."):
            resp = run_copilot(
                query=query.strip(),
                user_team=user_team,
                saison=saison,
                thread_id=thread_id,
            )

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Équipe", resp.user_team or "Aucune")
        col2.metric("Clarification", "Oui" if resp.needs_clarification else "Non")
        col3.metric("Audit", "OK" if resp.audit_passed else "ERR")
        col4.metric("Durée", f"{resp.total_duration_ms:.0f} ms")

        st.subheader("Réponse")
        st.markdown(resp.answer)

        st.subheader("Outils appelés")
        st.write(resp.tools_called if resp.tools_called else "Aucun outil appelé")

        if resp.audit_errors:
            st.subheader("Erreurs d'audit")
            for err in resp.audit_errors:
                st.error(err)
