"""
app / pages / 7_Scenarios.py
Scénarios : liste, modification, suppression, évaluation, comparaison et export mémo PDF.
"""

import httpx
import pandas as pd
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, render_sidebar
from app.ui_helpers import format_non_verifie_banner

st.set_page_config(page_title="Scénarios", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Scénarios & Mémos PDF")

try:
    r = httpx.get(f"{API_URL}/scenarios", timeout=10.0)
    r.raise_for_status()
    scenarios = r.json()
except Exception as exc:
    st.error(f"Impossible de charger les scénarios : {exc}")
    st.stop()

if not scenarios:
    st.info("Aucun scénario enregistré. Créez-en un depuis le Trade Lab.")
    st.stop()

sc_map = {f"#{s['id']} — {s['name']} ({s['saison']})": s for s in scenarios}
sel_lbl = st.selectbox("Ouvrir un scénario", list(sc_map.keys()))
sc = sc_map[sel_lbl]

col1, col2 = st.columns([2, 1])
with col1:
    new_name = st.text_input("Nom", value=sc["name"])
    new_notes = st.text_area("Notes GM", value=sc.get("notes") or "")
    c_save, c_eval = st.columns(2)
    if c_save.button("Enregistrer"):
        httpx.put(f"{API_URL}/scenarios/{sc['id']}", json={"name": new_name, "notes": new_notes}, timeout=10.0)
        st.success("Scénario mis à jour.")
        st.rerun()
    if c_eval.button("Réévaluer"):
        httpx.post(f"{API_URL}/scenarios/{sc['id']}/evaluate", timeout=20.0)
        st.rerun()

with col2:
    last_ev = sc.get("last_evaluation") or {}
    nv_msg = format_non_verifie_banner(last_ev) if last_ev else None
    if nv_msg:
        st.warning(nv_msg)

    if st.button("Exporter le mémo (PDF)", type="primary", disabled=bool(nv_msg)):
        pr = httpx.post(f"{API_URL}/scenarios/{sc['id']}/memo", timeout=25.0)
        if pr.status_code == 200:
            st.download_button("Télécharger PDF", data=pr.content, file_name=f"memo_{sc['id']}.pdf", mime="application/pdf")

    confirm_del = st.checkbox("Confirmer la suppression", key=f"del_{sc['id']}")
    if st.button("Supprimer", disabled=not confirm_del):
        httpx.delete(f"{API_URL}/scenarios/{sc['id']}", timeout=10.0)
        st.rerun()

st.divider()
st.subheader("Comparaison côte à côte (2 à 3 scénarios)")
comp_sel = st.multiselect("Sélectionner 2 à 3 scénarios", list(sc_map.keys()), max_selections=3)
if st.button("Comparer") and 2 <= len(comp_sel) <= 3:
    ids_str = ",".join(str(sc_map[k]["id"]) for k in comp_sel)
    cr = httpx.get(f"{API_URL}/scenarios/compare", params={"ids": ids_str}, timeout=25.0)
    if cr.status_code == 200:
        st.dataframe(pd.DataFrame(cr.json()["scenarios"]), use_container_width=True)
    else:
        st.error(cr.text)
