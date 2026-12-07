"""
Composant6 / eval_suite.py
Banc d'essai exécutable du Copilote NBA (`python -m Composant6.eval_suite`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from Composant6 import CopilotResponse, run_copilot


@dataclass
class EvalScenario:
    name: str
    query: str
    user_team: str | None
    thread_id: str
    check: Callable[[CopilotResponse], bool]


SCENARIOS = [
    EvalScenario(
        name="1. Recherche ailier < 15 M$",
        query="Trouve-moi un ailier sous 15 M$ pour 2025-26.",
        user_team="DEN",
        thread_id="eval-1",
        check=lambda r: "tool_search_players" in r.tools_called and not r.needs_clarification,
    ),
    EvalScenario(
        name="2. Légalité CBA (check_move)",
        query="Vérifie la légalité CBA d'un trade précis de 20 M$ contre 22 M$ (check_move).",
        user_team="DEN",
        thread_id="eval-2",
        check=lambda r: "tool_check_move" in r.tools_called and r.audit_passed,
    ),
    EvalScenario(
        name="3. Moves optimisés + comparables",
        query="Propose des mouvements optimisés (propose_moves) et des comparables historiques.",
        user_team="DEN",
        thread_id="eval-3",
        check=lambda r: (
            "tool_propose_moves" in r.tools_called
            and "tool_find_comparables" in r.tools_called
            and r.audit_passed
        ),
    ),
    EvalScenario(
        name="4. Demande ambiguë (clarification)",
        query="Propose-moi un trade pour améliorer notre équipe.",
        user_team=None,
        thread_id="eval-4",
        check=lambda r: r.needs_clarification is True and len(r.tools_called) == 0,
    ),
    EvalScenario(
        name="5. Autocorrection auditeur",
        query="[MOCK_HALLUCINATION] Trouve-moi un ailier sous 15 M$ et donne sa valeur.",
        user_team="DEN",
        thread_id="eval-5",
        check=lambda r: r.audit_passed is True and "99.9" not in r.answer,
    ),
]


def main() -> None:
    print("=" * 88)
    print("NBA FRONT-OFFICE COPILOT — EVAL SUITE (Composant 6)")
    print("=" * 88)
    print(f"{'Scénario':<36} | {'Statut':<6} | {'Audit':<5} | {'Durée (ms)':>10} | Outils")
    print("-" * 88)

    passed_count = 0
    audit_ok_count = 0

    for sc in SCENARIOS:
        resp = run_copilot(
            query=sc.query,
            user_team=sc.user_team,
            saison="2025-26",
            thread_id=sc.thread_id,
        )
        ok = sc.check(resp)
        if ok:
            passed_count += 1
        if resp.audit_passed:
            audit_ok_count += 1

        status_str = "PASS" if ok else "FAIL"
        audit_str = "OK" if resp.audit_passed else "ERR"
        tools_str = ", ".join(resp.tools_called) if resp.tools_called else "(aucun)"
        print(
            f"{sc.name:<36} | {status_str:<6} | {audit_str:<5} | {resp.total_duration_ms:>10.1f} | {tools_str}"
        )

    print("-" * 88)
    print(
        f"Score global : {passed_count}/{len(SCENARIOS)} scénarios réussis | "
        f"Audit : {audit_ok_count}/{len(SCENARIOS)} validés"
    )
    print("=" * 88)


if __name__ == "__main__":
    main()
