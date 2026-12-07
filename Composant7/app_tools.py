"""
Composant7 / app_tools.py
Interface Streamlit de test direct des Composants 1 à 5 (sans LLM).
Lancement : streamlit run Composant7/app_tools.py
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from Composant1 import search_players
from Composant3 import get_player_value
from Composant4.cba_service import tool_check_move, tool_get_team_state, tool_propose_moves
from Composant5 import ComparableMode, ComparableRequest, find as c5_find
from Composant6.tools import _get_engine, _resolve_team_id

st.set_page_config(page_title="NBA Copilot — Outils Directs (Sans LLM)", layout="wide")
st.title("🛠️ NBA Front-Office — Test Direct des Outils (Sans LLM)")

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
SAISONS = ["2025-26", "2024-25", "2023-24", "2022-23", "2021-22"]

with st.sidebar:
    st.header("Contexte global")
    team_abbr = st.selectbox("Équipe", NBA_TEAMS, index=NBA_TEAMS.index("DEN"))
    saison = st.selectbox("Saison", SAISONS, index=0)


def _select_player_by_name(saison: str, key_prefix: str, default_name: str = "Nikola Jokic") -> int | None:
    """Permet de rechercher un joueur par nom et de sélectionner son player_id."""
    name_query = st.text_input("Nom du joueur", value=default_name, key=f"{key_prefix}_name")
    if not name_query.strip():
        st.info("Saisissez un nom de joueur.")
        return None
    res = search_players(query=name_query.strip(), saison=saison, limit=15)
    if res.erreur:
        st.error(res.erreur)
        return None
    if not res.players:
        st.warning(f"Aucun joueur trouvé pour '{name_query}'.")
        return None
    options = {
        f"{p.player_name} ({p.team_name or '?'}, {p.position or '?'}) [id={p.player_id}]": p.player_id
        for p in res.players
    }
    selected_label = st.selectbox("Joueur sélectionné", list(options.keys()), key=f"{key_prefix}_select")
    return options[selected_label]

tab1, tab2, tab3, tab4 = st.tabs([
    "C1 : Recherche Joueurs",
    "C3 : Valorisation",
    "C4 : Moteur CBA",
    "C5 : Comparables",
])

with tab1:
    st.subheader("Recherche de joueurs (Composant 1)")
    q = st.text_input("Nom (optionnel)", value="")
    pos = st.selectbox("Poste", ["Tous", "Guard", "Forward", "Center", "SF", "PF", "PG", "SG", "C"])
    max_cap = st.number_input("Plafond salarial ($)", min_value=0, value=15_000_000, step=1_000_000)
    filter_team = st.checkbox("Filtrer par l'équipe sélectionnée", value=False)
    if st.button("Rechercher (C1)"):
        res = search_players(
            query=q or None,
            team=team_abbr if filter_team else None,
            position=None if pos == "Tous" else pos,
            max_cap_hit=max_cap if max_cap > 0 else None,
            saison=saison,
        )
        st.write(f"**{res.total_found} joueur(s) trouvé(s)**")
        if res.erreur:
            st.error(res.erreur)
        elif res.players:
            st.dataframe([p.model_dump() for p in res.players], use_container_width=True)

with tab2:
    st.subheader("Valorisation marchande (Composant 3)")
    pid_val = _select_player_by_name(saison, key_prefix="c3")
    if st.button("Calculer la valeur (C3)", disabled=pid_val is None):
        val = get_player_value(player_id=int(pid_val), saison=saison)
        if val.erreur and val.valeur_dollars is None:
            st.error(val.erreur)
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Joueur", val.player_name or str(val.player_id))
            c2.metric("Valeur estimée", f"{val.valeur_dollars:,}$" if val.valeur_dollars else "N/A")
            c3.metric("Cap Hit", f"{val.cap_hit:,}$" if val.cap_hit else "N/A")
            c4.metric("Surplus", f"{val.surplus:,}$" if val.surplus is not None else "N/A")
            st.write(f"Intervalle [P10 - P90] : {val.p10_dollars:,}$ — {val.p90_dollars:,}$ | Signal : {val.signal}")
            st.json(val.model_dump())

with tab3:
    st.subheader("État financier & Moves CBA (Composant 4)")
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Voir état financier (get_team_state)"):
            tid = _resolve_team_id(team_abbr)
            out = tool_get_team_state({"team_id": tid, "saison": saison})
            st.text(out.to_agent_text())
    with col_b:
        if st.button("Proposer des moves (propose_moves)"):
            tid = _resolve_team_id(team_abbr)
            with st.spinner("Optimisation CP-SAT en cours..."):
                out = tool_propose_moves({"team_id": tid, "saison": saison, "top_n": 5})
            st.text(out.to_agent_text())

    st.divider()
    st.markdown("**Test rapide `check_move` (TRADE)**")
    sal_out = st.number_input("Salaire sortant ($)", min_value=0, value=20_000_000, step=1_000_000)
    sal_in = st.number_input("Salaire entrant ($)", min_value=0, value=22_000_000, step=1_000_000)
    if st.button("Vérifier légalité (check_move)"):
        tid = _resolve_team_id(team_abbr)
        state_out = tool_get_team_state({"team_id": tid, "saison": saison})
        chk = tool_check_move({
            "team_id": tid,
            "saison": saison,
            "total_cap_hit": state_out.total_cap_hit,
            "total_base_salary": state_out.total_base_salary,
            "nb_joueurs": state_out.nb_joueurs,
            "move_type": "TRADE",
            "salary_out": int(sal_out),
            "salary_in": int(sal_in),
        })
        st.text(chk.to_agent_text())

with tab4:
    st.subheader("Comparables & Rôles (Composant 5)")
    pid_comp = _select_player_by_name(saison, key_prefix="c5")
    mode = st.selectbox("Mode", ["current", "historical"])
    k = st.slider("Nombre de comparables (k)", 1, 15, 5)
    if st.button("Trouver comparables (C5)", disabled=pid_comp is None):
        req = ComparableRequest(
            mode=ComparableMode(mode),
            player_id=int(pid_comp),
            season=saison,
            k=k,
        )
        resp = c5_find(_get_engine(), req)
        st.write(f"**Archétype :** `{resp.archetype}` (conf={resp.archetype_conf:.2f}, niveau={resp.confidence})")
        if resp.comparables:
            st.dataframe([c.model_dump() for c in resp.comparables], use_container_width=True)
