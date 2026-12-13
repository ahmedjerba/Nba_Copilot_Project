"""Test de réalité strict : échoue si un nouvel écart apparaît ou si un écart connu disparaît."""

import json
from pathlib import Path
from scripts.audit_reality_2025_26 import run_audit


def test_reality_audit_2025_26_strict():
    known_gaps = json.loads(Path("scripts/KNOWN_REALITY_GAPS.json").read_text(encoding="utf-8"))
    results = run_audit()
    assert len(results) == 15

    actual_gaps = {r["player"]: r["db_team"] for r in results if not r["match"]}
    assert actual_gaps == known_gaps, (
        f"Écarts de réalité modifiés ! Attendus={known_gaps}, Obtenus={actual_gaps}"
    )
