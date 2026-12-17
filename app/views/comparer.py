import pandas as pd
import streamlit as st

from app.common import money, pick_player, safe_get, value_chart

saison = st.session_state["saison"]
st.title("Comparer un joueur")
pid = pick_player("Joueur de référence", "ref", saison,
                  st.session_state.get("compare_name", ""))
if not pid:
    st.stop()
ref = safe_get(f"/players/{pid}/value", saison=saison)

similar, free = st.tabs(["Profils similaires", "Face à un joueur de mon choix"])
with similar:
    mode = st.radio("Comparer avec", ["current", "historical"], horizontal=True,
                    format_func={"current": "Profils proches",
                                 "historical": "Au même âge"}.get)
    res = safe_get(f"/players/{pid}/comparables", season=saison, mode=mode, k=20)
    if res:
        st.markdown(f"Rôle : **{res['archetype'].replace('_', ' ')}** "
                    f"(confiance {res['confidence']})")
        if res.get("warning"):
            st.caption(res["warning"])
        others = [x for x in res["comparables"] if x["player_id"] != pid][:8]
        if not others:
            st.info("Aucun autre joueur comparable pour cette saison.")
        else:
            df = pd.DataFrame([{
                "Joueur": x["player_name"], "Saison": x["season"], "Âge": x["age"],
                "Similarité": x["similarity_pct"],
                "Points communs": ", ".join(x["top_shared_features"]),
                "Différences": ", ".join(x["top_diverging_features"]),
            } for x in others])
            st.dataframe(df, hide_index=True, use_container_width=True, column_config={
                "Similarité": st.column_config.ProgressColumn(
                    format="%.1f %%", min_value=0, max_value=100)})
with free:
    other = pick_player("Second joueur", "other", saison)
    if other and ref:
        o = safe_get(f"/players/{other}/value", saison=saison)
        if o:
            for col, v in zip(st.columns(2), (ref, o)):
                with col.container(border=True):
                    st.subheader(v.get("player_name") or "Joueur")
                    st.metric("Valeur estimée", money(v["valeur_dollars"]))
                    st.metric("Salaire", money(v["cap_hit"]))
                    st.metric("Surplus", money(v["surplus"]))
            value_chart([ref, o])
