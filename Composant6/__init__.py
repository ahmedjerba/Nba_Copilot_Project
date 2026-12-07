"""
Composant6 / __init__.py
Point d'entrée public : run_copilot(query, user_team, saison, thread_id).
"""

from __future__ import annotations

import time
from typing import Optional

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from Composant6.graph import build_graph


class CopilotResponse(BaseModel):
    """Réponse structurée du Copilote Front-Office NBA."""

    answer: str
    needs_clarification: bool = False
    tools_called: list[str] = Field(default_factory=list)
    audit_passed: bool = True
    audit_errors: list[str] = Field(default_factory=list)
    total_duration_ms: float = 0.0
    user_team: Optional[str] = None


_GRAPH = None


def _get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_copilot(
    query: str,
    user_team: str | None = None,
    saison: str = "2025-26",
    thread_id: str = "default",
) -> CopilotResponse:
    """Exécute le graphe LangGraph du Copilote NBA et retourne une CopilotResponse."""
    t0 = time.perf_counter()
    graph = _get_graph()

    initial_state = {
        "messages": [HumanMessage(content=query)],
        "user_team": user_team,
        "saison": saison,
        "tool_ledger": [],
        "audit_errors": [],
        "audit_retries": 0,
        "step_count": 0,
        "needs_clarification": False,
        "clarification_question": None,
    }
    config = {"configurable": {"thread_id": thread_id}}
    final_state = graph.invoke(initial_state, config=config)

    total_duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    messages = final_state.get("messages", [])
    answer = str(messages[-1].content) if messages else ""
    ledger = final_state.get("tool_ledger", [])
    tools_called = [r.tool_name for r in ledger]
    audit_errors = final_state.get("audit_errors", [])

    return CopilotResponse(
        answer=answer,
        needs_clarification=bool(final_state.get("needs_clarification", False)),
        tools_called=tools_called,
        audit_passed=len(audit_errors) == 0,
        audit_errors=audit_errors,
        total_duration_ms=total_duration_ms,
        user_team=final_state.get("user_team", user_team),
    )


__all__ = ["CopilotResponse", "run_copilot"]
