"""
Composant6 / state.py
Définition Pydantic / TypedDict de AgentState & ToolExecutionRecord.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Optional, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class ToolExecutionRecord(BaseModel):
    """Enregistrement d'exécution d'un outil pour le journal de preuves et l'auditeur."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    raw_output: dict[str, Any] | list[Any] | str
    summary_for_llm: str
    success: bool
    duration_ms: float
    timestamp: str


class AgentState(TypedDict):
    """État partagé du graphe LangGraph pour le Copilote Front-Office NBA."""

    messages: Annotated[list[AnyMessage], add_messages]
    user_team: Optional[str]
    saison: str
    tool_ledger: Annotated[list[ToolExecutionRecord], operator.add]
    audit_errors: list[str]
    audit_retries: int
    step_count: int
    needs_clarification: bool
    clarification_question: Optional[str]
