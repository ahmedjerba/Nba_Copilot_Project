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
st.info("Note : l'optimiseur CP-SAT explore tout le marché disponible pour maximiser la plus-value nette, sans modéliser le consentement de l'équipe partenaire ni le statut intouchable des superstars.")

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Mouvements optimisés (CP-SAT)")
    top_n = st.slider("Nombre de suggestions", 1, 10, 5)
    if st.button("Générer les suggestions", type="primary"):
        st_r = httpx.get(f"{API_URL}/teams/{team}/state", params={"saison": saison}, timeout=10.0)
        if st_r.status_code == 200:
            tid = st_r.json()["team_id"]
            with st.spinner("Optimisation CP-SAT..."):
                mr = httpx.post(f"{API_URL}/moves/suggest", json={"team_id": tid, "saison": saison, "top_n": top_n}, timeout=90.0)
            if mr.status_code == 200:
                moves = mr.json().get("top_moves", [])
                if not moves:
                    st.info("Aucun mouvement suggéré pour cette équipe.")
                else:
                    # Graphique comparatif des suggestions
                    chart_rows = [
                        {
                            "Mouvement": f"#{i} {(m.get('description') or '')[:32]}...",
                            "Δ Valeur (M$)": round((m.get("value_delta") or 0) / 1e6, 2),
                            "Δ Salaire (M$)": round((m.get("salary_delta") or 0) / 1e6, 2),
                        }
                        for i, m in enumerate(moves, 1)
                    ]
                    st.bar_chart(chart_rows, x="Mouvement", y=["Δ Valeur (M$)", "Δ Salaire (M$)"], height=220)

                for idx, m in enumerate(moves, 1):
                    m_type = str(m.get("move_type") or m.get("type") or "move").upper()
                    desc = m.get("description") or m.get("summary") or ""
                    val_d = fmt_m(m.get("value_delta"))
                    val_num = m.get("value_delta") or 0
                    if val_num > 25_000_000:
                        consent_lbl = "🔴 Faible (superstar / gros déséquilibre)"
                        border_col = "#ef4444"
                    elif val_num > 10_000_000:
                        consent_lbl = "🟠 Modéré (picks probablement requis)"
                        border_col = "#f59e0b"
                    else:
                        consent_lbl = "🟢 Équilibré"
                        border_col = "#22c55e"
                    st.markdown(
                        f"""
                        <div style="border-left:4px solid {border_col}; background:#131A26; padding:12px 16px; border-radius:8px; margin-bottom:10px;">
                            <div style="display:flex; justify-content:space-between; align-items:center;">
                                <span style="font-weight:700; font-size:1.02rem; color:#F8FAFC;">#{idx} [{m_type}] {desc}</span>
                                <span style="background:#1E293B; color:#FEC524; padding:3px 10px; border-radius:12px; font-weight:700;">Δ Valeur : {val_d}</span>
                            </div>
                            <div style="margin-top:6px; font-size:0.85rem; color:#94A3B8;">
                                Δ Salaire : <b>{fmt_m(m.get('salary_delta'))}</b> &nbsp;|&nbsp;
                                Statut CBA : <b>{str(m.get('status') or 'Légal').upper()}</b> &nbsp;|&nbsp;
                                Consentement : <b>{consent_lbl}</b>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if m.get("reason"):
                        st.caption(f"Règle : {m['reason']}")
                if moves:
                    with st.expander("🔍 Détails complets (JSON API)"):
                        st.json(mr.json())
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
            tr = httpx.post(f"{API_URL}/trades/targets", json={"team": team, "target_player_id": t_pid, "saison": saison, "n_solutions": 3}, timeout=90.0)
        if tr.status_code == 200:
            packages = tr.json()
            if not packages:
                st.info("Aucun package légal trouvé pour cette cible.")
            for idx, pk in enumerate(packages, 1):
                mv = pk.get("move", {})
                out_names = ", ".join(c.get("player_name", "") for c in mv.get("players_out", []))
                in_names = ", ".join(c.get("player_name", "") for c in mv.get("players_in", []))
                desc = mv.get("description") or f"{out_names} → {in_names}"
                with st.expander(f"Package {idx} ({pk.get('status', '').upper()}) : {desc} | Δ valeur : {fmt_m(pk.get('value_delta'))}", expanded=(idx == 1)):
                    p1, p2 = st.columns(2)
                    with p1:
                        st.markdown("**Joueurs envoyés**")
                        for c in mv.get("players_out", []):
                            st.markdown(f"- {c.get('player_name', '')} (`{fmt_m(c.get('cap_hit'))}`)")
                    with p2:
                        st.markdown("**Joueurs reçus**")
                        for c in mv.get("players_in", []):
                            st.markdown(f"- {c.get('player_name', '')} (`{fmt_m(c.get('cap_hit'))}`)")
                    if pk.get("reason"):
                        st.caption(f"Règle CBA : {pk['reason']}")
        else:
            st.error(tr.text)
