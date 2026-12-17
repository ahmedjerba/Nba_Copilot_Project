"""
app / pages / 8_Cas_d_etude.py
Cas d'étude : 3 golden trades pré-générés sans LLM, avec le système de style unique.
"""

import json
from pathlib import Path
import pandas as pd
import streamlit as st

from app.components import render_team_header
from app.theme import render_sidebar

st.set_page_config(page_title="Cas d'étude", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Cas d'étude historiques")

st.info("Cas historiques sur fixtures. Valeurs de joueurs issues du modèle actuel, non datées du jour du trade.")

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "case_studies.json"
cases = json.loads(DATA_PATH.read_text(encoding="utf-8"))

for c in cases:
    st.subheader(c["title"])
    col1, col2 = st.columns(2)
    col1.write(f"**{c['team_a']}** : `{c['verdict_a']}` — {c['cba_rule_a']}")
    col2.write(f"**{c['team_b']}** : `{c['verdict_b']}` — {c['cba_rule_b']}")
    st.dataframe(pd.DataFrame(c["players"]), use_container_width=True)
    st.success(f"**Ce que ce cas a révélé :** {c['revealed']}")
    st.warning("**Limites :** état des équipes non vérifié, picks non évalués.")
    if c.get("pdf_path") and Path(c["pdf_path"]).exists():
        st.download_button(
            label=f"Télécharger le mémo PDF ({c['id']})",
            data=Path(c["pdf_path"]).read_bytes(),
            file_name=f"{c['id']}_memo.pdf",
            mime="application/pdf",
            key=f"dl_{c['id']}",
        )
    st.divider()
