"""Éléments partagés : appels API, formats et graphiques."""
import os

import altair as alt
import httpx
import pandas as pd
import streamlit as st

API = os.getenv("NBA_COPILOT_API_URL", "http://localhost:8000")
NAVY, ORANGE, GREEN, RED, GREY = "#14213D", "#C4501B", "#1B7F5B", "#B3261E", "#B8C0CC"
TEAMS = ("ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA "
         "MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS").split()


@st.cache_data(ttl=300, show_spinner=False)
def get(path: str, **params):
    r = httpx.get(f"{API}{path}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def safe_get(path: str, **params):
    try:
        return get(path, **params)
    except httpx.HTTPStatusError as e:
        st.warning(f"Donnée indisponible ({e.response.status_code}) : {e.response.text[:200]}")
    except httpx.HTTPError as e:
        st.error(f"API injoignable à l'adresse {API} : {e}")
    return None


def money(v) -> str:
    return "n.d." if v is None else f"{v / 1e6:,.1f} M$"


def pick_player(label: str, key: str, saison: str, default: str = ""):
    query = st.text_input(label, value=default, key=f"{key}_q", placeholder="ex. Jokic")
    if not query:
        return None
    res = safe_get("/players/search", query=query, saison=saison, limit=10)
    if not res or not res["players"]:
        st.caption("Aucun joueur trouvé. Essayez un nom de famille.")
        return None
    options = {p["player_id"]: f"{p['player_name']} · {p.get('team_name') or 'sans équipe'}"
               for p in res["players"]}
    return st.selectbox("Résultat", list(options), format_func=options.get, key=f"{key}_s")


def value_chart(values: list[dict]):
    """Fourchette P10-P90, valeur estimée (point) et salaire réel (trait)."""
    df = pd.DataFrame([
        {"Joueur": v["player_name"], "bas": v["p10_dollars"] / 1e6, "haut": v["p90_dollars"] / 1e6,
         "Valeur": v["valeur_dollars"] / 1e6,
         "Salaire": None if v.get("cap_hit") is None else v["cap_hit"] / 1e6}
        for v in values if v and v.get("p10_dollars") is not None
    ])
    if df.empty:
        return st.caption("Pas de fourchette de valeur disponible.")
    base = alt.Chart(df).encode(y=alt.Y("Joueur:N", title=None))
    band = base.mark_bar(height=14, color=GREY, cornerRadius=7).encode(
        x=alt.X("bas:Q", title="M$"), x2="haut:Q")
    value = base.mark_point(size=180, filled=True, color=NAVY, opacity=1).encode(
        x="Valeur:Q", tooltip=["Joueur", "Valeur", "bas", "haut"])
    salary = base.mark_tick(thickness=4, size=30, color=ORANGE).encode(
        x="Salaire:Q", tooltip=["Joueur", "Salaire"])
    st.altair_chart((band + value + salary).properties(height=70 + 55 * len(df)),
                    use_container_width=True)
    st.caption("Bande grise : fourchette P10–P90. Point bleu : valeur estimée. Trait orange : salaire.")
