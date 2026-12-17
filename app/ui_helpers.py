"""Helpers d'affichage UI pour Trade Lab et Scénarios (testables sans serveur Streamlit)."""

from __future__ import annotations

from typing import Any


def format_non_verifie_banner(eval_data: dict[str, Any]) -> str | None:
    """
    Si eval_data contient validation_errors ou overall_verdict == 'NON_VERIFIE',
    retourne le message du bandeau orange (et interdit l'affichage des chiffres).
    """
    errs = eval_data.get("validation_errors") or []
    verdict = eval_data.get("overall_verdict")
    if not errs and verdict != "NON_VERIFIE":
        return None

    if errs:
        parts = [
            f"{e.get('player')} : équipe déclarée {e.get('declared')}, équipe en base {e.get('actual')}"
            for e in errs
        ]
        return "NON VÉRIFIÉ — " + " | ".join(parts)
    return "NON VÉRIFIÉ — Évaluation impossible avec les données disponibles."
