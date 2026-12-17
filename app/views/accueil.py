import altair as alt
import pandas as pd
import streamlit as st

from app.common import GREY, NAVY, ORANGE, RED, money, safe_get

team, saison = st.session_state["team"], st.session_state["saison"]
state = safe_get(f"/teams/{team}/state", saison=saison)
roster = safe_get("/players/search", team=team, saison=saison, limit=100)
if not state or not roster:
    st.stop()

st.title(f"{team} · saison {saison}")
hit = state["total_cap_hit"]
c = st.columns(4)
c[0].metric("Masse salariale", money(hit), border=True)
c[1].metric("Marge sous le cap", money(state["cap_space"]), border=True)
c[2].metric("Joueurs sous contrat", state["nb_joueurs"], border=True)
c[3].metric("Statut", state["status"].replace("_", " "), border=True)

st.subheader("Où se situe la masse salariale")
keys = {"Salary cap": "cap_space", "Taxe": "tax_space",
        "1er apron": "apron1_space", "2e apron": "apron2_space"}
lines = pd.DataFrame([{"Seuil": n, "M$": (hit + state[k]) / 1e6}
                      for n, k in keys.items() if hit + state[k] > 0 and state[k] != 0])
top = max([hit / 1e6, *lines["M$"].tolist()]) * 1.08
x = alt.X("M$:Q", scale=alt.Scale(domain=[0, top]), title="M$")
bar = alt.Chart(pd.DataFrame({"M$": [hit / 1e6]})).mark_bar(size=34, color=NAVY).encode(x=x)
rules = alt.Chart(lines).mark_rule(strokeWidth=3).encode(
    x=x, color=alt.Color("Seuil:N", scale=alt.Scale(
        domain=list(keys), range=[GREY, ORANGE, RED, "#5C0F0B"])),
    tooltip=["Seuil", "M$"])
st.altair_chart((bar + rules).properties(height=130), use_container_width=True)
st.caption(f"Exception disponible : {state['mle_available']}")

st.subheader("Effectif")
players = roster["players"]
if not players:
    st.info("Aucun joueur pour cette franchise et cette saison.")
    st.stop()
df = pd.DataFrame([{"Joueur": p["player_name"], "Poste": p["position"],
                    "Salaire (M$)": (p["cap_hit"] or 0) / 1e6} for p in players])
event = st.dataframe(
    df, hide_index=True, use_container_width=True, on_select="rerun",
    selection_mode="single-row",
    column_config={"Salaire (M$)": st.column_config.ProgressColumn(
        format="%.1f", min_value=0, max_value=float(df["Salaire (M$)"].max() or 1))})
if event.selection.rows:
    chosen = players[event.selection.rows[0]]
    if st.button(f"Ouvrir la fiche de {chosen['player_name']}", type="primary"):
        st.session_state["player_name"] = chosen["player_name"]
        st.switch_page("views/joueur.py")
else:
    st.caption("Sélectionnez une ligne pour ouvrir la fiche du joueur.")
