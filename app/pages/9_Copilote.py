"""
app / pages / 9_Copilote.py
Copilote IA (Composant 6) appelé uniquement via POST /copilot/ask.
"""

import httpx
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, render_sidebar

st.set_page_config(page_title="Copilote IA", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Copilote Front-Office (LangGraph)")

query = st.text_area(
    "Votre question au Copilote",
    value=f"Trouve-moi un ailier sous 15 M$ pour {saison} et vérifie sa valeur.",
    height=90,
)

if st.button("Interroger le Copilote", type="primary"):
    if not query.strip():
        st.warning("Veuillez saisir une question.")
    else:
        with st.spinner("Exécution du graphe LangGraph..."):
            r = httpx.post(
                f"{API_URL}/copilot/ask",
                json={"query": query.strip(), "user_team": team, "saison": saison, "thread_id": f"ui-{team}"},
                timeout=60.0,
            )
        if r.status_code == 200:
            data = r.json()
            c1, c2, c3 = st.columns(3)
            c1.metric("Clarification", "Oui" if data.get("needs_clarification") else "Non")
            c2.metric("Audit", "OK" if data.get("audit_passed") else "ERR")
            c3.metric("Durée", f"{data.get('total_duration_ms', 0):.0f} ms")
            st.markdown(data.get("answer", ""))
            st.caption(f"Outils appelés : {data.get('tools_called') or 'Aucun'}")
        else:
            st.error(r.text)
