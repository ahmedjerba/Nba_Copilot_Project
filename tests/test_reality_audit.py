"""Test de réalité : audit des 15 transferts de l'été 2025 face à la base 2025-26."""

from scripts.audit_reality_2025_26 import run_audit


def test_reality_audit_2025_26_runs_and_reports():
    results = run_audit()
    assert len(results) == 15
    assert all("source_url" in r and r["source_url"].startswith("https://") for r in results)
