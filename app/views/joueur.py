import pandas as pd
import streamlit as st

from app.common import money, pick_player, safe_get, value_chart

saison = st.session_state["saison"]
st.title("Fiche joueur")
pid = pick_player("Rechercher un joueur", "fiche", saison,
                  st.session_state.get("player_name", ""))
if not pid:
    st.info("Tapez un nom pour voir sa valeur, son surplus et ses facteurs.")
    st.stop()
v = safe_get(f"/players/{pid}/value", saison=saison)
if not v:
    st.stop()

st.header(v.get("player_name") or str(pid))
if v.get("erreur"):
    st.warning(v["erreur"])
c = st.columns(3)
c[0].metric("Valeur estimée", money(v["valeur_dollars"]), border=True)
c[1].metric("Salaire", money(v["cap_hit"]), border=True)
s = v.get("surplus")
verdict = "n.d." if s is None else ("Sous-payé" if s > 0 else "Sur-payé")
c[2].metric("Surplus", money(s), verdict,
            delta_color="off" if s is None else ("normal" if s > 0 else "inverse"), border=True)
value_chart([v])

if v.get("top_facteurs"):
    st.subheader("Ce qui pèse le plus dans le modèle")
    st.dataframe(pd.DataFrame(v["top_facteurs"]), hide_index=True, use_container_width=True)
    st.caption("Coefficients globaux : identiques pour tous les joueurs.")
if st.button("Comparer ce joueur", type="primary"):
    st.session_state["compare_name"] = v.get("player_name") or ""
    st.switch_page("views/comparer.py")
