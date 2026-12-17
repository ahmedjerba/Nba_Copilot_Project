"""Tests UI : bandeau NON_VERIFIE et page Cas d'étude."""

import json
from pathlib import Path
from app.ui_helpers import format_non_verifie_banner


def test_ui_non_verifie_banner_ownership_mismatch():
    fake_eval = {
        "overall_verdict": "NON_VERIFIE",
        "validation_errors": [
            {
                "code": "OWNERSHIP_MISMATCH",
                "player": "Jaylen Brown",
                "declared": "DEN",
                "actual": "BOS",
            }
        ],
    }
    msg = format_non_verifie_banner(fake_eval)
    assert msg is not None
    assert "NON VÉRIFIÉ" in msg
    assert "Jaylen Brown : équipe déclarée DEN, équipe en base BOS" in msg


def test_case_studies_json_matches_golden_verdicts():
    cases = json.loads(Path("app/data/case_studies.json").read_text(encoding="utf-8"))
    assert len(cases) == 3
    by_id = {c["id"]: c for c in cases}
    assert by_id["kyrie_2022_23"]["verdict_a"] == "OK"
    assert by_id["gobert_2022_23"]["verdict_a"] == "OK"
    assert by_id["towns_2024_25"]["verdict_a"] == "NON"
