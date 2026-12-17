"""
app / Home.py
Salle de Décision — NBA Front-Office Copilot.
"""

import streamlit as st
from app.components import render_team_header
from app.theme import render_sidebar

st.set_page_config(page_title="NBA Front-Office Copilot", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Salle de Décision")

st.markdown(
    """
Sélectionnez une page dans le menu latéral :
1. **Vue d'ensemble** : cap, taxe, aprons, effectif en cartes et demi-terrain SVG
2. **Joueurs** : recherche, fiche détaillée, valeur `[P10 - P90]`, surplus et rôle
3. **Comparer** : comparables proches, à âge équivalent, duel libre et radar superposé
4. **Marché** : cibles de trade et mouvements suggérés
5. **Trade Lab** : deux vestiaires opposés, évaluation CBA, correction et sauvegarde
6. **Signer ou libérer** : vérification CBA des signatures et libérations
7. **Scénarios** : gestion, comparaison côte à côte et export mémo PDF
8. **Cas d'étude** : 3 trades historiques sur fixtures
9. **Copilote** : assistant Front-Office (LangGraph + auditeur déterministe)
"""
)
