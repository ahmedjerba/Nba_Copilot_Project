"""
Composant1 / player_search.py
Outil de recherche de joueurs NBA en base PostgreSQL pour l'agent (Composant 6).
"""

from __future__ import annotations

import os
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

_DB_URL = os.getenv("DB_URL") or (
    f"postgresql://{os.getenv('POSTGRES_USER', 'nba_user')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'nba_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'nba_copilot')}"
)

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(_DB_URL, pool_pre_ping=True)
    return _engine


class SearchPlayersRequest(BaseModel):
    query: Optional[str] = Field(default=None, description="Nom approximatif du joueur (ex: 'Jokic')")
    team: Optional[str] = Field(default=None, description="Nom ou abréviation d'équipe (ex: 'DEN' ou 'Nuggets')")
    position: Optional[str] = Field(default=None, description="Poste (ex: 'Guard', 'Forward', 'Center')")
    max_cap_hit: Optional[int] = Field(default=None, ge=0, description="Plafond salarial en $")
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    include_without_contract: bool = Field(default=True, description="Inclure les joueurs sans contrat")
    limit: int = Field(default=20, ge=1, le=100)


class PlayerSearchItem(BaseModel):
    player_id: int
    player_name: str
    position: Optional[str] = None
    team_id: Optional[int] = None
    team_name: Optional[str] = None
    cap_hit: Optional[int] = None


class SearchPlayersResponse(BaseModel):
    saison: str
    total_found: int
    players: list[PlayerSearchItem] = Field(default_factory=list)
    erreur: Optional[str] = None


def _strip_accents(s: str) -> str:
    """Normalise une chaîne en supprimant les accents/diacritiques (ex: Jokić -> jokic)."""
    s = s.replace("đ", "d").replace("Đ", "D").replace("ł", "l").replace("Ł", "L")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").lower().strip()


def search_players(
    query: str | None = None,
    team: str | None = None,
    position: str | None = None,
    max_cap_hit: int | None = None,
    saison: str = "2025-26",
    include_without_contract: bool = True,
    limit: int = 20,
) -> SearchPlayersResponse:
    """Recherche des joueurs en base par nom approximatif (insensible aux accents), équipe (historique via player_stats), poste ou plafond salarial."""
    req = SearchPlayersRequest(
        query=query,
        team=team,
        position=position,
        max_cap_hit=max_cap_hit,
        saison=saison,
        include_without_contract=include_without_contract,
        limit=limit,
    )

    conditions = ["1=1"]
    params: dict = {"saison": req.saison, "limit": req.limit}

    if req.team:
        t_clean = req.team.strip()
        if len(t_clean) <= 3:
            conditions.append("UPPER(t.abbreviation) = UPPER(:team_abbr)")
            params["team_abbr"] = t_clean
        else:
            conditions.append("t.team_name ILIKE :team")
            params["team"] = f"%{t_clean}%"
    if req.position:
        pos_clean = req.position.strip().lower()
        pos_map = {
            "sf": "Forward",
            "pf": "Forward",
            "f": "Forward",
            "ailier": "Forward",
            "forward": "Forward",
            "pg": "Guard",
            "sg": "Guard",
            "g": "Guard",
            "meneur": "Guard",
            "arrière": "Guard",
            "arriere": "Guard",
            "guard": "Guard",
            "c": "Center",
            "pivot": "Center",
            "center": "Center",
        }
        mapped_pos = pos_map.get(pos_clean, req.position.strip())
        conditions.append("p.position ILIKE :position")
        params["position"] = f"%{mapped_pos}%"
    if req.max_cap_hit is not None:
        conditions.append("c.cap_hit IS NOT NULL AND c.cap_hit <= :max_cap_hit")
        params["max_cap_hit"] = req.max_cap_hit
    elif not req.include_without_contract:
        conditions.append("c.cap_hit IS NOT NULL")

    limit_clause = "" if req.query else "LIMIT :limit"
    sql = f"""
        WITH ps_season AS (
            SELECT DISTINCT ON (player_id) player_id, team_id
            FROM player_stats
            WHERE saison = :saison
            ORDER BY player_id, poss DESC NULLS LAST
        )
        SELECT
            p.player_id,
            p.player_name,
            p.position,
            ps.team_id AS team_id,
            COALESCE(t.team_name, 'équipe inconnue') AS team_name,
            c.cap_hit
        FROM players p
        LEFT JOIN ps_season ps ON p.player_id = ps.player_id
        LEFT JOIN teams t ON ps.team_id = t.team_id
        LEFT JOIN contracts c ON p.player_id = c.player_id AND c.saison = :saison
        WHERE {' AND '.join(conditions)}
        ORDER BY c.cap_hit DESC NULLS LAST, p.player_name ASC
        {limit_clause}
    """

    try:
        engine = _get_engine()
        with engine.connect() as conn:
            rows = conn.execute(text(sql), params).mappings().all()

        if req.query:
            q_norm = _strip_accents(req.query)
            exact_or_sub = []
            fuzzy = []
            for r in rows:
                name_norm = _strip_accents(r["player_name"] or "")
                words = name_norm.split()
                if q_norm in name_norm:
                    # Priorité aux noms/prénoms qui commencent par la requête
                    starts = name_norm.startswith(q_norm) or any(w.startswith(q_norm) for w in words)
                    exact_or_sub.append((0 if starts else 1, -(r["cap_hit"] or 0), r))
                else:
                    ratio = SequenceMatcher(None, q_norm, name_norm).ratio()
                    word_ratio = max((SequenceMatcher(None, q_norm, w).ratio() for w in words), default=0.0)
                    best_ratio = max(ratio, word_ratio)
                    if best_ratio >= 0.55:
                        fuzzy.append((-best_ratio, -(r["cap_hit"] or 0), r))

            if exact_or_sub:
                exact_or_sub.sort(key=lambda x: (x[0], x[1]))
                matched_rows = [x[2] for x in exact_or_sub[: req.limit]]
            else:
                fuzzy.sort(key=lambda x: (x[0], x[1]))
                matched_rows = [x[2] for x in fuzzy[: req.limit]]
        else:
            matched_rows = rows

        items = [PlayerSearchItem(**dict(r)) for r in matched_rows]
        return SearchPlayersResponse(
            saison=req.saison,
            total_found=len(items),
            players=items,
        )
    except Exception as exc:
        return SearchPlayersResponse(
            saison=req.saison,
            total_found=0,
            players=[],
            erreur=str(exc),
        )
