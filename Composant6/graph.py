"""
Composant6 / graph.py
Construction et compilation du StateGraph LangGraph + Checkpointer + Model Routing.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from Composant6.auditor import audit_response
from Composant6.prompts import (
    format_audit_correction_prompt,
    format_planner_prompt,
    format_synthesis_prompt,
)
from Composant6.state import AgentState, ToolExecutionRecord
from Composant6.tools import ALL_TOOLS, TOOLS_BY_NAME

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")


class MockCopilotLLM:
    """Modèle simulé permettant d'exécuter et de tester tout le graphe sans clé API."""

    def __init__(self, role: Literal["planner", "synthesizer"]):
        self.role = role
        self._bound_tools = []

    def bind_tools(self, tools: list[Any]) -> "MockCopilotLLM":
        self._bound_tools = tools
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        human_msgs = [m for m in messages if isinstance(m, HumanMessage)]
        tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
        sys_msgs = [m for m in messages if isinstance(m, SystemMessage)]
        query = (human_msgs[-1].content if human_msgs else "").lower()
        sys_text = sys_msgs[0].content if sys_msgs else ""

        if self.role == "planner":
            # Si des outils ont déjà été exécutés, on passe à la synthèse
            if tool_msgs:
                return AIMessage(content="PLAN_READY")

            # Détection clarification si user_team non spécifiée
            if "équipe de l'utilisateur (gm) : non spécifiée" in sys_text.lower():
                if any(k in query for k in ("propose", "trade", "mouvement", "notre équipe", "mon équipe")):
                    return AIMessage(
                        content=json.dumps({
                            "needs_clarification": True,
                            "clarification_question": (
                                "Pour quelle franchise NBA (ex: DEN, BOS, LAL) "
                                "souhaitez-vous effectuer cette analyse ?"
                            ),
                        })
                    )

            # Routage simulé des outils selon la requête
            if "check_move" in query or "légalité" in query or "trade précis" in query:
                return AIMessage(
                    content="",
                    tool_calls=[{
                        "id": "call_mock_check_move",
                        "name": "tool_check_move",
                        "args": {
                            "team_id": 1610612743,
                            "saison": "2025-26",
                            "total_cap_hit": 180_000_000,
                            "total_base_salary": 175_000_000,
                            "nb_joueurs": 14,
                            "move_type": "TRADE",
                            "salary_out": 20_000_000,
                            "salary_in": 22_000_000,
                        },
                    }],
                )

            if "propose_moves" in query or "mouvements optimisés" in query or "comparables" in query:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_mock_propose",
                            "name": "tool_propose_moves",
                            "args": {"team_id": 1610612743, "saison": "2025-26", "top_n": 3},
                        },
                        {
                            "id": "call_mock_comp",
                            "name": "tool_find_comparables",
                            "args": {"player_id": 203999, "season": "2025-26", "mode": "historical", "k": 3},
                        },
                    ],
                )

            # Scénario par défaut : recherche joueur
            return AIMessage(
                content="",
                tool_calls=[{
                    "id": "call_mock_search",
                    "name": "tool_search_players",
                    "args": {"position": "Forward", "max_cap_hit": 15_000_000, "saison": "2025-26", "limit": 5},
                }],
            )

        # Rôle synthesizer
        is_correction = "erreurs détectées par l'auditeur" in sys_text.lower()
        if "[mock_hallucination]" in query and not is_correction:
            return AIMessage(
                content="1. Synthèse & Recommandation\nLa valeur estimée est de 99.9 M$ pour 2025-26."
            )

        tool_summary = "\n".join(str(m.content) for m in tool_msgs) if tool_msgs else "Aucune donnée outil."
        return AIMessage(
            content=(
                "1. **Synthèse & Recommandation**\n"
                "Analyse basée exclusivement sur les données outils pour la saison 2025-26 :\n\n"
                f"{tool_summary}"
            )
        )


def get_llm(role: Literal["planner", "synthesizer"]) -> Any:
    """
    Factory de LLM avec Model Routing :
    - 'planner' : modèle léger/rapide
    - 'synthesizer' : modèle puissant
    Retourne MockCopilotLLM si aucune clé API n'est configurée.
    """
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()

    if provider == "openai" and os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        model_name = "gpt-4o-mini" if role == "planner" else "gpt-4o"
        return ChatOpenAI(model=model_name, temperature=0)

    if provider == "google" and os.getenv("GOOGLE_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        model_name = "gemini-2.5-flash" if role == "planner" else "gemini-2.5-pro"
        return ChatGoogleGenerativeAI(model=model_name, temperature=0)

    if provider == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic

        model_name = "claude-3-5-haiku-latest" if role == "planner" else "claude-sonnet-4-20250514"
        return ChatAnthropic(model=model_name, temperature=0)

    if provider == "groq" and os.getenv("GROQ_API_KEY"):
        from langchain_groq import ChatGroq

        if role == "planner":
            model_name = os.getenv("GROQ_PLANNER_MODEL", "openai/gpt-oss-20b")
            return ChatGroq(model=model_name, temperature=0)
        model_name = os.getenv("GROQ_SYNTHESIZER_MODEL", "openai/gpt-oss-120b")
        return ChatGroq(model=model_name, temperature=0.1)

    return MockCopilotLLM(role=role)


def planner_node(state: AgentState) -> dict[str, Any]:
    """Nœud Planificateur : décide des outils à appeler ou demande une clarification."""
    if state.get("step_count", 0) >= 8:
        return {"messages": [AIMessage(content="PLAFOND_ETAPES_ATTEINT")]}

    base_llm = get_llm("planner")
    llm = base_llm.bind_tools(ALL_TOOLS)
    sys_msg = SystemMessage(
        content=format_planner_prompt(
            saison=state.get("saison", "2025-26"),
            user_team=state.get("user_team"),
        )
    )
    # Garde uniquement les 6 derniers messages pour éviter de dépasser la limite ITPM (ex: 7000 tokens sur Groq)
    recent_messages = list(state["messages"])[-6:]
    prompt_msgs = [sys_msg] + recent_messages
    try:
        response = llm.invoke(prompt_msgs)
    except Exception as exc:
        err_str = str(exc)
        if "tool_use_failed" in err_str or "commentary" in err_str:
            response = base_llm.invoke(prompt_msgs)
        else:
            raise

    # Détection d'une demande de clarification (JSON ou texte direct sans tool_calls ni outils exécutés)
    if not getattr(response, "tool_calls", None) and isinstance(response.content, str):
        try:
            payload = json.loads(response.content)
            if isinstance(payload, dict) and payload.get("needs_clarification"):
                question = payload.get("clarification_question", "Pouvez-vous préciser votre demande ?")
                return {
                    "messages": [AIMessage(content=question)],
                    "needs_clarification": True,
                    "clarification_question": question,
                    "step_count": state.get("step_count", 0) + 1,
                }
        except (json.JSONDecodeError, TypeError):
            pass

        if not state.get("tool_ledger") and state.get("user_team") is None and response.content.strip():
            return {
                "messages": [AIMessage(content=response.content.strip())],
                "needs_clarification": True,
                "clarification_question": response.content.strip(),
                "step_count": state.get("step_count", 0) + 1,
            }

    return {
        "messages": [response],
        "needs_clarification": False,
        "clarification_question": None,
        "step_count": state.get("step_count", 0) + 1,
    }


def tools_node(state: AgentState) -> dict[str, Any]:
    """Nœud Outils : exécute les tool_calls et enregistre chaque preuve dans tool_ledger."""
    last_msg = state["messages"][-1]
    tool_calls = getattr(last_msg, "tool_calls", []) or []
    new_messages: list[ToolMessage] = []
    new_records: list[ToolExecutionRecord] = []

    for tc in tool_calls:
        name = tc["name"]
        args = tc.get("args", {})
        call_id = tc.get("id", name)

        tool_fn = TOOLS_BY_NAME.get(name)
        if tool_fn is None:
            err_text = f"Outil inconnu : {name}"
            new_messages.append(ToolMessage(content=err_text, tool_call_id=call_id, name=name))
            new_records.append(
                ToolExecutionRecord(
                    tool_name=name,
                    arguments=args,
                    raw_output={"error": err_text},
                    summary_for_llm=err_text,
                    success=False,
                    duration_ms=0.0,
                    timestamp="",
                )
            )
            continue

        result = tool_fn.invoke(args)
        new_messages.append(
            ToolMessage(content=result["summary_for_llm"], tool_call_id=call_id, name=name)
        )
        new_records.append(
            ToolExecutionRecord(
                tool_name=name,
                arguments=args,
                raw_output=result["raw_output"],
                summary_for_llm=result["summary_for_llm"],
                success=result["success"],
                duration_ms=result["duration_ms"],
                timestamp=result["timestamp"],
            )
        )

    return {
        "messages": new_messages,
        "tool_ledger": new_records,
    }


def synthesizer_node(state: AgentState) -> dict[str, Any]:
    """Nœud Synthétiseur : rédige ou corrige la note exécutive Front-Office."""
    llm = get_llm("synthesizer")
    audit_errors = state.get("audit_errors") or []

    human_query = next(
        (str(m.content) for m in state["messages"] if isinstance(m, HumanMessage)),
        "",
    )
    ledger = state.get("tool_ledger", [])
    if ledger:
        ledger_lines = []
        for rec in ledger:
            status = "OK" if rec.success else "ERREUR"
            ledger_lines.append(f"[{rec.tool_name} | {status}]\n{rec.summary_for_llm}")
        context_block = "\n\n".join(ledger_lines)
    else:
        context_block = "Aucun outil exécuté."

    if audit_errors:
        last_ai = next(
            (m.content for m in reversed(state["messages"]) if isinstance(m, AIMessage)),
            "",
        )
        sys_content = format_audit_correction_prompt(str(last_ai), audit_errors)
    else:
        sys_content = format_synthesis_prompt(
            saison=state.get("saison", "2025-26"),
            user_team=state.get("user_team"),
        )

    user_msg = HumanMessage(
        content=f"Requête du GM : {human_query}\n\nDonnées issues des outils :\n{context_block}"
    )
    response = llm.invoke([SystemMessage(content=sys_content), user_msg])
    return {"messages": [response]}


def auditor_node(state: AgentState) -> dict[str, Any]:
    """Nœud Auditeur : vérifie les nombres et URLs du brouillon face au tool_ledger."""
    last_msg = state["messages"][-1]
    draft_text = str(getattr(last_msg, "content", ""))
    res = audit_response(draft_text, state.get("tool_ledger", []))

    if res.passed:
        return {"audit_errors": []}

    return {
        "audit_errors": res.errors,
        "audit_retries": state.get("audit_retries", 0) + 1,
    }


def _route_after_planner(state: AgentState) -> str:
    if state.get("needs_clarification"):
        return END
    last_msg = state["messages"][-1]
    if getattr(last_msg, "tool_calls", None):
        return "tools"
    return "synthesizer"


def _route_after_auditor(state: AgentState) -> str:
    if state.get("audit_errors") and state.get("audit_retries", 0) < 2:
        return "synthesizer"
    return END


def build_graph():
    """Construit et compile le StateGraph LangGraph avec MemorySaver."""
    builder = StateGraph(AgentState)
    builder.add_node("planner", planner_node)
    builder.add_node("tools", tools_node)
    builder.add_node("synthesizer", synthesizer_node)
    builder.add_node("auditor", auditor_node)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", _route_after_planner, {"tools": "tools", "synthesizer": "synthesizer", END: END})
    builder.add_edge("tools", "planner")
    builder.add_edge("synthesizer", "auditor")
    builder.add_conditional_edges("auditor", _route_after_auditor, {"synthesizer": "synthesizer", END: END})

    return builder.compile(checkpointer=MemorySaver())
