"""
app / pages / 3_Scenarios.py
Page "Scénarios" : liste, ouverture, renommage, notes, suppression, comparaison, export PDF.
Appelle UNIQUEMENT l'API FastAPI.
"""

import os
import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Scénarios — NBA Copilot", layout="wide")
API_URL = st.session_state.get("api_url", os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000"))

st.title("📁 Scénarios Front-Office")
st.info("Données : saison 2025-26 (instantané)")

try:
    resp = httpx.get(f"{API_URL}/scenarios", timeout=10.0)
    resp.raise_for_status()
    scenarios = resp.json()
except Exception as exc:
    st.error(f"Impossible de charger les scénarios ({API_URL}) : {exc}")
    st.stop()

if not scenarios:
    st.write("Aucun scénario enregistré. Créez-en un depuis le **Trade Lab**.")
    st.stop()

sc_map = {f"#{s['id']} — {s['name']} ({s['saison']})": s for s in scenarios}
selected_label = st.selectbox("Ouvrir un scénario", list(sc_map.keys()))
sc = sc_map[selected_label]

col1, col2 = st.columns([2, 1])
with col1:
    new_name = st.text_input("Renommer", value=sc["name"])
    new_notes = st.text_area("Notes GM", value=sc.get("notes") or "")
    if st.button("Enregistrer modifications"):
        r = httpx.put(
            f"{API_URL}/scenarios/{sc['id']}",
            json={"name": new_name, "notes": new_notes},
            timeout=10.0,
        )
        if r.status_code == 200:
            st.success("Scénario mis à jour.")
            st.rerun()

with col2:
    from app.ui_helpers import format_non_verifie_banner

    last_ev = sc.get("last_evaluation") or {}
    nv_msg = format_non_verifie_banner(last_ev) if last_ev else None
    if nv_msg:
        st.warning(nv_msg)

    if st.button("Exporter le mémo (PDF)", type="primary", disabled=bool(nv_msg)):
        pdf_r = httpx.post(f"{API_URL}/scenarios/{sc['id']}/memo", timeout=25.0)
        if pdf_r.status_code == 200:
            st.download_button(
                label="Télécharger le PDF",
                data=pdf_r.content,
                file_name=f"memo_scenario_{sc['id']}.pdf",
                mime="application/pdf",
            )
        else:
            st.error("Erreur génération PDF.")

    confirm_del = st.checkbox("Confirmer la suppression", key=f"del_chk_{sc['id']}")
    if st.button("Supprimer ce scénario", disabled=not confirm_del):
        httpx.delete(f"{API_URL}/scenarios/{sc['id']}", timeout=10.0)
        st.warning("Scénario supprimé.")
        st.rerun()

st.divider()
st.subheader("Comparaison côte à côte (2 à 3 scénarios)")
compare_sel = st.multiselect("Sélectionner 2 à 3 scénarios", list(sc_map.keys()), max_selections=3)
if st.button("Comparer") and 2 <= len(compare_sel) <= 3:
    ids_str = ",".join(str(sc_map[k]["id"]) for k in compare_sel)
    comp_r = httpx.get(f"{API_URL}/scenarios/compare", params={"ids": ids_str}, timeout=25.0)
    if comp_r.status_code == 200:
        comp_data = comp_r.json()
        st.dataframe(pd.DataFrame(comp_data["scenarios"]), use_container_width=True)
    else:
        st.error(f"Erreur comparaison : {comp_r.text}")
