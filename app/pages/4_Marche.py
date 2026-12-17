"""
app / pages / 4_Marche.py
Marché : cibles de trade (POST /trades/targets) et mouvements suggérés (POST /moves/suggest).
"""

import httpx
import streamlit as st

from app.components import render_team_header
from app.theme import API_URL, fmt_m, render_sidebar

st.set_page_config(page_title="Marché", layout="wide")
team, saison = render_sidebar()
render_team_header(team, saison, "Marché & Opportunités")
st.info("Note : l'optimiseur CP-SAT maximise uniquement le surplus financier sur les 50 plus gros salaires disponibles, sans modéliser le consentement de l'équipe partenaire ni le statut intouchable des superstars.")

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Mouvements optimisés (CP-SAT)")
    top_n = st.slider("Nombre de suggestions", 1, 10, 5)
    if st.button("Générer les suggestions", type="primary"):
        st_r = httpx.get(f"{API_URL}/teams/{team}/state", params={"saison": saison}, timeout=10.0)
        if st_r.status_code == 200:
            tid = st_r.json()["team_id"]
            with st.spinner("Optimisation CP-SAT..."):
                mr = httpx.post(f"{API_URL}/moves/suggest", json={"team_id": tid, "saison": saison, "top_n": top_n}, timeout=30.0)
            if mr.status_code == 200:
                moves = mr.json().get("top_moves", [])
                if not moves:
                    st.info("Aucun mouvement suggéré pour cette équipe.")
                for m in moves:
                    m_type = str(m.get("move_type") or m.get("type") or "move").upper()
                    desc = m.get("description") or m.get("summary") or ""
                    st.markdown(f"- **{m_type}** : {desc} | Δ valeur : `{fmt_m(m.get('value_delta'))}`")
            else:
                st.error(mr.text)

with col_b:
    st.subheader("Cibler un joueur précis")
    target_q = st.text_input("Nom de la cible", value="Bam Adebayo")
    sr = httpx.get(f"{API_URL}/players/search", params={"query": target_q, "saison": saison, "limit": 10}, timeout=10.0) if target_q.strip() else None
    t_players = sr.json().get("players", []) if sr and sr.status_code == 200 else []
    t_opts = {f"{p['player_name']} ({p.get('team_name') or 'équipe inconnue'}) — {fmt_m(p.get('cap_hit'))}": p["player_id"] for p in t_players}
    sel_target = st.selectbox("Joueur cible", list(t_opts.keys())) if t_opts else None

    if st.button("Chercher des packages de trade", disabled=sel_target is None):
        t_pid = t_opts[sel_target]
        with st.spinner("Recherche CP-SAT..."):
            tr = httpx.post(f"{API_URL}/trades/targets", json={"team": team, "target_player_id": t_pid, "saison": saison, "n_solutions": 3}, timeout=30.0)
        if tr.status_code == 200:
            packages = tr.json()
            if not packages:
                st.info("Aucun package légal trouvé pour cette cible.")
            for idx, pk in enumerate(packages, 1):
                mv = pk.get("move", {})
                out_names = ", ".join(c.get("player_name", "") for c in mv.get("players_out", []))
                in_names = ", ".join(c.get("player_name", "") for c in mv.get("players_in", []))
                desc = mv.get("description") or f"{out_names} → {in_names}"
                st.success(f"**Package {idx}** ({pk.get('status', '').upper()}) : {desc} | Δ valeur : {fmt_m(pk.get('value_delta'))}")
        else:
            st.error(tr.text)
