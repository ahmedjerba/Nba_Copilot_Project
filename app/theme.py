"""
app / theme.py
Système de style unique : Arena Broadcast (A) + lisibilité JetBrains Mono (B) + couleurs franchises.
"""

from __future__ import annotations

import os
import streamlit as st

API_URL = os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000")

SAISONS = ["2025-26", "2024-25", "2023-24", "2022-23", "2021-22"]

TEAM_COLORS: dict[str, tuple[str, str, str]] = {
    "ATL": ("Atlanta Hawks", "#E03A3E", "#C1D32F"),
    "BOS": ("Boston Celtics", "#007A33", "#BA9653"),
    "BKN": ("Brooklyn Nets", "#FFFFFF", "#707880"),
    "CHA": ("Charlotte Hornets", "#00788C", "#A1A1A4"),
    "CHI": ("Chicago Bulls", "#CE1141", "#FFFFFF"),
    "CLE": ("Cleveland Cavaliers", "#860038", "#FDBB30"),
    "DAL": ("Dallas Mavericks", "#00538C", "#B8C4CA"),
    "DEN": ("Denver Nuggets", "#FEC524", "#4B90CD"),
    "DET": ("Detroit Pistons", "#C8102E", "#1D42BA"),
    "GSW": ("Golden State Warriors", "#FFC72C", "#1D428A"),
    "HOU": ("Houston Rockets", "#CE1141", "#C4CED4"),
    "IND": ("Indiana Pacers", "#FDBB30", "#002D62"),
    "LAC": ("LA Clippers", "#C8102E", "#1D428A"),
    "LAL": ("Los Angeles Lakers", "#FDB927", "#552583"),
    "MEM": ("Memphis Grizzlies", "#5D76A9", "#F5B112"),
    "MIA": ("Miami Heat", "#98002E", "#F9A01B"),
    "MIL": ("Milwaukee Bucks", "#00471B", "#EEE1C6"),
    "MIN": ("Minnesota Timberwolves", "#78BE20", "#236192"),
    "NOP": ("New Orleans Pelicans", "#C8102E", "#85714D"),
    "NYK": ("New York Knicks", "#F58426", "#006BB6"),
    "OKC": ("Oklahoma City Thunder", "#007AC1", "#EF3B24"),
    "ORL": ("Orlando Magic", "#0077C0", "#C4CED4"),
    "PHI": ("Philadelphia 76ers", "#006BB6", "#ED174C"),
    "PHX": ("Phoenix Suns", "#E56020", "#1D1160"),
    "POR": ("Portland Trail Blazers", "#E03A3E", "#FFFFFF"),
    "SAC": ("Sacramento Kings", "#5A2D81", "#63727A"),
    "SAS": ("San Antonio Spurs", "#C4CED4", "#8A959E"),
    "TOR": ("Toronto Raptors", "#CE1141", "#A1A1A4"),
    "UTA": ("Utah Jazz", "#F9A01B", "#002B5C"),
    "WAS": ("Washington Wizards", "#E31837", "#002B5C"),
}

NBA_TEAMS = sorted(TEAM_COLORS.keys())


def fmt_m(val: int | float | None) -> str:
    """Formate un montant en M$ lisible, ou 'n.d.' si absent."""
    if val is None:
        return "n.d."
    return f"{val / 1_000_000:,.2f} M$".replace(",", " ")


def apply_theme(team_abbr: str) -> None:
    _, primary, secondary = TEAM_COLORS.get(team_abbr, ("NBA", "#FEC524", "#4B90CD"))
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@500;700&family=Oswald:wght@500;700&display=swap');

        :root {{
            --bg-main: #0B0F17;
            --bg-card: #131A26;
            --border-card: #222B3A;
            --accent: {primary};
            --accent-sec: {secondary};
            --text-main: #F1F5F9;
            --text-muted: #94A3B8;
        }}

        .stApp {{
            background-color: var(--bg-main);
            color: var(--text-main);
            font-family: 'Inter', sans-serif;
        }}

        h1, h2, h3, .arena-title {{
            font-family: 'Oswald', sans-serif !important;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: var(--text-main);
        }}

        .mono-val {{
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
        }}

        .arena-header {{
            background: linear-gradient(135deg, #131A26 0%, #0B0F17 100%);
            border-left: 5px solid var(--accent);
            border-bottom: 1px solid var(--border-card);
            padding: 16px 22px;
            border-radius: 10px;
            margin-bottom: 18px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 12px;
        }}

        .monogram {{
            background: var(--accent);
            color: #0B0F17;
            font-family: 'Oswald', sans-serif;
            font-weight: 700;
            font-size: 1.5rem;
            padding: 8px 14px;
            border-radius: 8px;
            display: inline-block;
        }}

        .player-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-card);
            border-top: 3px solid var(--accent);
            border-radius: 10px;
            padding: 12px;
            margin-bottom: 12px;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }}
        .player-card:hover {{
            transform: translateY(-2px);
            border-color: var(--accent);
        }}
        .badge-ok {{ background: #14532D; color: #86EFAC; padding: 2px 8px; border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
        .badge-bad {{ background: #7F1D1D; color: #FCA5A5; padding: 2px 8px; border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
        .badge-warn {{ background: #78350F; color: #FDE68A; padding: 2px 8px; border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> tuple[str, str]:
    """Barre latérale unique : choix de la franchise et de la saison partagés par toutes les pages."""
    st.session_state.setdefault("api_url", API_URL)
    st.session_state.setdefault("team", "DEN")
    st.session_state.setdefault("saison", "2025-26")

    with st.sidebar:
        st.markdown("### 🏟️ Salle de Décision")
        team = st.selectbox(
            "Franchise",
            NBA_TEAMS,
            index=NBA_TEAMS.index(st.session_state["team"]),
            key="sidebar_team_select",
        )
        saison = st.selectbox(
            "Saison",
            SAISONS,
            index=SAISONS.index(st.session_state["saison"]),
            key="sidebar_saison_select",
        )
        st.session_state["team"] = team
        st.session_state["saison"] = saison

        st.caption("Données : instantané au 2026-04-01 (équipe de fin de saison).")
        if saison == "2021-22":
            st.warning("2021-22 : tranches CBA non vérifiées.")
        elif saison == "2022-23":
            st.info("2022-23 : aprons non applicables.")

    apply_theme(team)
    return team, saison
