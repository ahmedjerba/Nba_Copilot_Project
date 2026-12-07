"""
Composant6 / tools.py
Wrappers @tool LangGraph + schémas E/S + gestion d'erreurs (C1 à C5 + Web).
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from dotenv import load_dotenv
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

from Composant1 import search_players
from Composant3 import get_player_value
from Composant4.cba_service import (
    CheckMoveInput,
    GetTeamStateInput,
    ProposeMovesInput,
    tool_check_move as c4_tool_check_move,
    tool_get_team_state as c4_tool_get_team_state,
    tool_propose_moves as c4_tool_propose_moves,
)
from Composant4.engine import propose_trade_for_target
from Composant5 import ComparableMode, ComparableRequest, find as c5_find
from Composant6.risk_search import search_risk_news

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


def _execute_tool(
    tool_name: str,
    fn: Callable[[], tuple[str, dict[str, Any] | list[Any] | str]],
) -> dict[str, Any]:
    """
    Exécute un outil en capturant toute exception, mesure duration_ms
    et retourne un dictionnaire exploitable pour ToolMessage et ToolExecutionRecord.
    """
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()
    try:
        summary_for_llm, raw_output = fn()
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "tool_name": tool_name,
            "success": True,
            "summary_for_llm": summary_for_llm,
            "raw_output": raw_output,
            "duration_ms": duration_ms,
            "timestamp": ts,
        }
    except Exception as exc:
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        err_msg = f"Erreur dans {tool_name}: {type(exc).__name__}: {exc}"
        return {
            "tool_name": tool_name,
            "success": False,
            "summary_for_llm": err_msg,
            "raw_output": {"error": err_msg},
            "duration_ms": duration_ms,
            "timestamp": ts,
        }


def _resolve_team_id(user_team: str | int) -> int:
    """Résout un code équipe (ex: 'DEN'), un nom ('Nuggets') ou un team_id vers un team_id NBA."""
    if isinstance(user_team, int) or (isinstance(user_team, str) and user_team.isdigit()):
        return int(user_team)
    engine = _get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("""
                SELECT team_id FROM teams
                WHERE UPPER(abbreviation) = UPPER(:t)
                   OR team_name ILIKE :t_like
                LIMIT 1
            """),
            {"t": str(user_team).strip(), "t_like": f"%{str(user_team).strip()}%"},
        ).first()
    if not row:
        raise ValueError(f"Équipe introuvable en base : '{user_team}'")
    return int(row[0])


# ── Schémas d'entrée Pydantic explicites ──────────────────────────────────────


class SearchPlayersArgs(BaseModel):
    query: Optional[str] = Field(default=None, description="Nom approximatif du joueur (ex: 'Jokic')")
    team: Optional[str] = Field(default=None, description="Nom ou abréviation d'équipe (ex: 'DEN', 'Nuggets')")
    position: Optional[str] = Field(default=None, description="Poste (ex: 'Guard', 'Forward', 'Center')")
    max_cap_hit: Optional[int] = Field(default=None, ge=0, description="Plafond salarial en dollars")
    saison: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")
    limit: int = Field(default=20, ge=1, le=100, description="Nombre maximum de résultats")


class GetPlayerValueArgs(BaseModel):
    player_id: int = Field(..., description="Identifiant NBA exact du joueur (obtenu via tool_search_players)")
    saison: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")


class GetTeamStateArgs(BaseModel):
    team_id: int | str = Field(..., description="Code équipe (ex: 'DEN', 'BOS'), nom ('Nuggets') ou team_id numérique")
    saison: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")


class ProposeMovesArgs(BaseModel):
    team_id: int | str = Field(..., description="Code équipe (ex: 'DEN', 'BOS'), nom ('Nuggets') ou team_id numérique")
    saison: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")
    top_n: int = Field(default=10, ge=1, le=50, description="Nombre maximum de moves à retourner")
    include_trades: bool = Field(default=True, description="Inclure les trades")
    include_signs: bool = Field(default=True, description="Inclure les signatures")
    include_waives: bool = Field(default=True, description="Inclure les libérations")


class ProposeTradeForTargetArgs(BaseModel):
    user_team: str = Field(..., description="Code équipe (ex: 'DEN', 'BOS') ou team_id de la franchise utilisatrice")
    target_player_id: int = Field(..., description="Identifiant NBA du joueur cible à acquérir")
    saison: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")
    n_solutions: int = Field(default=3, ge=1, le=10, description="Nombre de packages de trade à proposer")


class FindComparablesArgs(BaseModel):
    player_id: int = Field(..., description="Identifiant NBA du joueur")
    season: str = Field(default="2025-26", description="Saison NBA au format YYYY-YY")
    mode: str = Field(default="current", description="'current' (joueurs actuels) ou 'historical' (à âge équivalent)")
    k: int = Field(default=5, ge=1, le=20, description="Nombre de comparables à retourner")
    age_window: float = Field(default=2.0, ge=0.5, le=5.0, description="Fenêtre d'âge en mode historical")
    role_filter: Optional[str] = Field(default=None, description="Filtre optionnel d'archétype")


class SearchRiskNewsArgs(BaseModel):
    player_id: int = Field(..., description="Identifiant NBA du joueur")
    player_name: str = Field(..., description="Nom complet du joueur")
    context: str = Field(
        default="injury trade rumor discipline",
        description="Mots-clés de contexte (blessure, rumeur de trade, discipline)",
    )
    ttl_hours: int = Field(default=24, ge=1, le=168, description="Durée de validité du cache en heures")


# ── Les 8 Outils LangGraph ────────────────────────────────────────────────────


@tool(args_schema=SearchPlayersArgs)
def tool_search_players(
    query: Optional[str] = None,
    team: Optional[str] = None,
    position: Optional[str] = None,
    max_cap_hit: Optional[int] = None,
    saison: str = "2025-26",
    limit: int = 20,
) -> dict[str, Any]:
    """Recherche des joueurs NBA en base PostgreSQL par nom, équipe, poste ou plafond salarial pour obtenir leur player_id exact."""

    def _run():
        resp = search_players(
            query=query,
            team=team,
            position=position,
            max_cap_hit=max_cap_hit,
            saison=saison,
            limit=limit,
        )
        if resp.erreur:
            raise RuntimeError(resp.erreur)
        lines = [f"{resp.total_found} joueur(s) trouvé(s) ({resp.saison}) :"]
        for p in resp.players:
            cap_str = f"{p.cap_hit:,}$" if p.cap_hit is not None else "N/A"
            lines.append(f"- {p.player_name} (id={p.player_id}, {p.team_name or '?'}, {p.position or '?'}, cap={cap_str})")
        return "\n".join(lines), resp.model_dump()

    return _execute_tool("tool_search_players", _run)


@tool(args_schema=GetPlayerValueArgs)
def tool_get_player_value(player_id: int, saison: str = "2025-26") -> dict[str, Any]:
    """Calcule la juste valeur marchande (en $), l'intervalle P10-P90, le surplus contractuel et les facteurs explicatifs d'un joueur."""

    def _run():
        resp = get_player_value(player_id=player_id, saison=saison)
        if resp.erreur and resp.valeur_dollars is None:
            raise ValueError(resp.erreur)
        summary = (
            f"{resp.player_name or player_id} ({resp.saison}) : "
            f"Valeur={resp.valeur_dollars:,}$ (P10={resp.p10_dollars:,}$, P90={resp.p90_dollars:,}$) | "
            f"Cap hit={resp.cap_hit:,}$ | Surplus={resp.surplus:,}$ | Signal={resp.signal}"
            if resp.cap_hit is not None and resp.valeur_dollars is not None
            else f"{resp.player_name or player_id} ({resp.saison}) : Valeur={resp.valeur_dollars}$ | Signal={resp.signal}"
        )
        return summary, resp.model_dump()

    return _execute_tool("tool_get_player_value", _run)


@tool(args_schema=GetTeamStateArgs)
def tool_get_team_state(team_id: int | str, saison: str = "2025-26") -> dict[str, Any]:
    """Retourne l'état financier CBA complet d'une franchise NBA (cap hit, cap space, tax, aprons, exceptions)."""

    def _run():
        resolved_id = _resolve_team_id(team_id)
        out = c4_tool_get_team_state({"team_id": resolved_id, "saison": saison})
        if not out.success:
            raise RuntimeError(out.error or "Erreur get_team_state")
        return out.to_agent_text(), out.model_dump()

    return _execute_tool("tool_get_team_state", _run)


@tool(args_schema=CheckMoveInput)
def tool_check_move(**kwargs: Any) -> dict[str, Any]:
    """Vérifie la légalité CBA d'un mouvement spécifique (TRADE, SIGN, WAIVE) et retourne les règles validées ou bloquantes."""

    def _run():
        if "team_id" in kwargs:
            kwargs["team_id"] = _resolve_team_id(kwargs["team_id"])
        out = c4_tool_check_move(kwargs)
        if not out.success:
            raise ValueError(out.error or "Erreur check_move")
        return out.to_agent_text(), out.model_dump()

    return _execute_tool("tool_check_move", _run)


@tool(args_schema=ProposeMovesArgs)
def tool_propose_moves(
    team_id: int | str,
    saison: str = "2025-26",
    top_n: int = 10,
    include_trades: bool = True,
    include_signs: bool = True,
    include_waives: bool = True,
) -> dict[str, Any]:
    """Propose les meilleurs mouvements CBA légaux (trades CP-SAT, signatures, libérations) triés par surplus value."""

    def _run():
        resolved_id = _resolve_team_id(team_id)
        out = c4_tool_propose_moves({
            "team_id": resolved_id,
            "saison": saison,
            "top_n": top_n,
            "include_trades": include_trades,
            "include_signs": include_signs,
            "include_waives": include_waives,
        })
        if not out.success:
            raise RuntimeError(out.error or "Erreur propose_moves")
        return out.to_agent_text(), out.model_dump()

    return _execute_tool("tool_propose_moves", _run)


@tool(args_schema=ProposeTradeForTargetArgs)
def tool_propose_trade_for_target(
    user_team: str,
    target_player_id: int,
    saison: str = "2025-26",
    n_solutions: int = 3,
) -> dict[str, Any]:
    """Génère des packages de trade légaux (via OR-Tools CP-SAT) pour acquérir un joueur cible depuis user_team."""

    def _run():
        team_id = _resolve_team_id(user_team)
        results = propose_trade_for_target(
            team_id=team_id,
            target_player_id=target_player_id,
            saison=saison,
            n_solutions=n_solutions,
        )
        if not results:
            return f"Aucun trade légal trouvé pour acquérir player_id={target_player_id} avec {user_team}.", []
        lines = [f"{len(results)} package(s) de trade trouvé(s) pour {user_team} -> player_id={target_player_id} :"]
        raw = [r.model_dump() for r in results]
        for idx, r in enumerate(results, 1):
            lines.append(f"{idx}. {r.summary} | value_delta={r.value_delta:,}$ ({r.value_signal})")
        return "\n".join(lines), raw

    return _execute_tool("tool_propose_trade_for_target", _run)


@tool(args_schema=FindComparablesArgs)
def tool_find_comparables(
    player_id: int,
    season: str = "2025-26",
    mode: str = "current",
    k: int = 5,
    age_window: float = 2.0,
    role_filter: Optional[str] = None,
) -> dict[str, Any]:
    """Identifie l'archétype de rôle d'un joueur et ses comparables statistiques (actuels ou historiques à âge équivalent)."""

    def _run():
        req = ComparableRequest(
            mode=ComparableMode(mode),
            player_id=player_id,
            season=season,
            k=k,
            age_window=age_window,
            role_filter=role_filter,
        )
        resp = c5_find(_get_engine(), req)
        lines = [
            f"Archétype: {resp.archetype} (conf={resp.archetype_conf:.2f}, niveau={resp.confidence}) | {resp.total_found} comparable(s)"
        ]
        for c in resp.comparables:
            lines.append(f"- {c.player_name} ({c.season}, age={c.age}, sim={c.similarity_pct}%, role={c.archetype})")
        return "\n".join(lines), resp.model_dump()

    return _execute_tool("tool_find_comparables", _run)


@tool(args_schema=SearchRiskNewsArgs)
def tool_search_risk_news(
    player_id: int,
    player_name: str,
    context: str = "injury trade rumor discipline",
    ttl_hours: int = 24,
) -> dict[str, Any]:
    """Recherche les actualités à risque (blessures, rumeurs de trade, discipline) d'un joueur avec cache PostgreSQL et URLs vérifiées."""

    def _run():
        resp = search_risk_news(
            player_id=player_id,
            player_name=player_name,
            context=context,
            ttl_hours=ttl_hours,
        )
        lines = [f"{len(resp.flags)} alerte(s) trouvée(s) pour {resp.player_name} (cache={resp.from_cache}) :"]
        for f in resp.flags:
            lines.append(f"- [{f.flag_type}] {f.description[:140]} ({f.source_url})")
        return "\n".join(lines), resp.model_dump()

    return _execute_tool("tool_search_risk_news", _run)


ALL_TOOLS = [
    tool_search_players,
    tool_get_player_value,
    tool_get_team_state,
    tool_check_move,
    tool_propose_moves,
    tool_propose_trade_for_target,
    tool_find_comparables,
    tool_search_risk_news,
]

TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}
