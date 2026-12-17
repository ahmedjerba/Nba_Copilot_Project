"""
api / adapters / risk_adapter.py
Wrapper autour de Composant6.risk_search avec gestion explicite d'indisponibilité.
"""

from __future__ import annotations

from Composant6.risk_search import search_risk_news


def fetch_player_risks(player_id: int, player_name: str) -> tuple[list[dict], bool]:
    """Retourne (flags, available). Si la recherche échoue, available=False."""
    try:
        r = search_risk_news(player_id=player_id, player_name=player_name)
        return [{"player_name": player_name, **f.model_dump()} for f in r.flags], True
    except Exception:
        return [], False
