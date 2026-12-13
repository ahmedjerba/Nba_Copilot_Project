"""Tests unitaires aux bornes de chaque tranche de salary matching par saison (C4)."""

from Composant4.cba_loader import load_cba_rules
from Composant4.ruleees import compute_max_receivable
from Composant4.schemas import TeamPayroll


def _state(cap_hit: int, saison: str) -> TeamPayroll:
    return TeamPayroll(
        team_id=1610612743,
        team_name="Test",
        saison=saison,
        total_cap_hit=cap_hit,
        total_base_salary=cap_hit,
        nb_joueurs=14,
    )


def test_2022_23_taxpayer_and_non_taxpayer_tiers():
    rules = load_cba_rules("2022-23")
    # Contribuable (> 150,267,000$) : 125% + 100k$
    st_tax = _state(160_000_000, "2022-23")
    max_rec, _ = compute_max_receivable(st_tax, 10_000_000, rules)
    assert max_rec == 12_600_000

    # Non-contribuable (entre 123,655,000 et 150,267,000)
    st_nontax = _state(135_000_000, "2022-23")
    assert compute_max_receivable(st_nontax, 6_000_000, rules)[0] == int(6_000_000 * 1.75) + 100_000
    assert compute_max_receivable(st_nontax, 10_000_000, rules)[0] == 15_000_000
    assert compute_max_receivable(st_nontax, 32_439_848, rules)[0] == int(32_439_848 * 1.25) + 100_000


def test_2023_24_and_2024_25_tiers():
    for saison, apron1_pct in (("2023-24", 1.10), ("2024-25", 1.00)):
        rules = load_cba_rules(saison)
        st_under = _state(150_000_000, saison)
        assert compute_max_receivable(st_under, 7_500_000, rules)[0] == 15_250_000
        assert compute_max_receivable(st_under, 20_000_000, rules)[0] == 27_500_000
        assert compute_max_receivable(st_under, 30_000_000, rules)[0] == 37_750_000

        st_over = _state(185_000_000, saison)
        assert compute_max_receivable(st_over, 40_000_000, rules)[0] == int(40_000_000 * apron1_pct)


def test_2021_22_unverified_and_2025_26_tiers():
    rules_21 = load_cba_rules("2021-22")
    st_21 = _state(160_000_000, "2021-22")
    assert compute_max_receivable(st_21, 20_000_000, rules_21)[0] is None

    rules_25 = load_cba_rules("2025-26")
    st_under = _state(160_000_000, "2025-26")
    assert compute_max_receivable(st_under, 8_527_000, rules_25)[0] == int(8_527_000 * 2.00) + 250_000
    assert compute_max_receivable(st_under, 20_000_000, rules_25)[0] == 28_527_000
    assert compute_max_receivable(st_under, 35_000_000, rules_25)[0] == int(35_000_000 * 1.25) + 250_000
