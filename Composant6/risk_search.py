"""
Composant6 / risk_search.py
Pipeline search_risk_news + persistance dans la table PostgreSQL risk_flags.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

_log = logging.getLogger(__name__)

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


class RiskFlagItem(BaseModel):
    flag_type: str = Field(..., max_length=20, description="injury | trade_rumor | discipline | news")
    description: str
    source_url: str
    created_at: Optional[str] = None


class RiskSearchResponse(BaseModel):
    player_id: int
    player_name: str
    flags: list[RiskFlagItem] = Field(default_factory=list)
    from_cache: bool = False
    disclaimer: str = (
        "Sources web externes — vérifier la date et le contexte avant toute décision front-office."
    )


def _is_valid_http_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _infer_flag_type(text_blob: str) -> str:
    low = text_blob.lower()
    if any(k in low for k in ("injur", "acl", "ankle", "knee", "out for", "questionable", "rehab", "surgery")):
        return "injury"
    if any(k in low for k in ("trade", "rumor", "deal", "deadline", "shopped")):
        return "trade_rumor"
    if any(k in low for k in ("suspend", "fine", "discipline", "arrest", "violation")):
        return "discipline"
    return "news"


def _load_cached_flags(player_id: int, ttl_hours: int) -> list[RiskFlagItem]:
    try:
        engine = _get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT flag_type, description, source_url, created_at
                    FROM risk_flags
                    WHERE player_id = :pid
                      AND created_at >= NOW() - (:ttl * INTERVAL '1 hour')
                    ORDER BY created_at DESC
                """),
                {"pid": player_id, "ttl": ttl_hours},
            ).mappings().all()
        return [
            RiskFlagItem(
                flag_type=r["flag_type"] or "news",
                description=r["description"] or "",
                source_url=r["source_url"],
                created_at=r["created_at"].isoformat() if r["created_at"] else None,
            )
            for r in rows
            if _is_valid_http_url(r["source_url"])
        ]
    except Exception as exc:
        _log.warning("risk_flags cache read skipped (%s)", exc)
        return []


def _save_flags(player_id: int, flags: list[RiskFlagItem]) -> None:
    if not flags:
        return
    try:
        engine = _get_engine()
        with engine.begin() as conn:
            for f in flags:
                # Évite les doublons exacts récents (idempotence)
                exists = conn.execute(
                    text("""
                        SELECT 1 FROM risk_flags
                        WHERE player_id = :pid AND source_url = :url
                        LIMIT 1
                    """),
                    {"pid": player_id, "url": f.source_url},
                ).first()
                if not exists:
                    conn.execute(
                        text("""
                            INSERT INTO risk_flags (player_id, flag_type, description, source_url)
                            VALUES (:pid, :ftype, :desc, :url)
                        """),
                        {
                            "pid": player_id,
                            "ftype": f.flag_type[:20],
                            "desc": f.description,
                            "url": f.source_url,
                        },
                    )
    except Exception as exc:
        _log.warning("risk_flags DB persistence skipped (%s)", exc)


def _search_web_raw(query: str, max_results: int = 5) -> list[dict]:
    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        try:
            from tavily import TavilyClient

            client = TavilyClient(api_key=tavily_key)
            resp = client.search(query=query, max_results=max_results, topic="news")
            results = []
            for item in resp.get("results", []):
                results.append({
                    "title": item.get("title", ""),
                    "snippet": item.get("content", ""),
                    "url": item.get("url", ""),
                })
            return results
        except Exception as exc:
            _log.warning("Tavily search failed, falling back to DuckDuckGo (%s)", exc)

    try:
        from duckduckgo_search import DDGS

        results = []
        with DDGS() as ddgs:
            news_items = list(ddgs.news(query, max_results=max_results))
            for item in news_items:
                results.append({
                    "title": item.get("title", ""),
                    "snippet": item.get("body", ""),
                    "url": item.get("url", ""),
                })
            if not results:
                text_items = list(ddgs.text(query, max_results=max_results))
                for item in text_items:
                    results.append({
                        "title": item.get("title", ""),
                        "snippet": item.get("body", ""),
                        "url": item.get("href", ""),
                    })
        return results
    except Exception as exc:
        _log.warning("DuckDuckGo search failed (%s)", exc)
        return []


def search_risk_news(
    player_id: int,
    player_name: str,
    context: str = "injury trade rumor discipline",
    ttl_hours: int = 24,
) -> RiskSearchResponse:
    """
    Recherche les actualités à risque (blessures, rumeurs de trade, discipline)
    pour un joueur NBA, avec cache PostgreSQL (risk_flags) et garde-fou URL.
    """
    cached = _load_cached_flags(player_id, ttl_hours=ttl_hours)
    if cached:
        return RiskSearchResponse(
            player_id=player_id,
            player_name=player_name,
            flags=cached,
            from_cache=True,
        )

    query = f'"{player_name}" NBA {context}'.strip()
    raw_results = _search_web_raw(query, max_results=5)

    now_iso = datetime.now(timezone.utc).isoformat()
    valid_flags: list[RiskFlagItem] = []
    for item in raw_results:
        url = (item.get("url") or "").strip()
        if not _is_valid_http_url(url):
            continue
        title = (item.get("title") or "").strip()
        snippet = (item.get("snippet") or "").strip()
        desc = f"{title} — {snippet}".strip(" —") if title or snippet else url
        valid_flags.append(
            RiskFlagItem(
                flag_type=_infer_flag_type(f"{title} {snippet}"),
                description=desc[:1000],
                source_url=url,
                created_at=now_iso,
            )
        )

    _save_flags(player_id, valid_flags)

    return RiskSearchResponse(
        player_id=player_id,
        player_name=player_name,
        flags=valid_flags,
        from_cache=False,
    )
