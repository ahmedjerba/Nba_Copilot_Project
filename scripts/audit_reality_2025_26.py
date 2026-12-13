"""
scripts / audit_reality_2025_26.py
Audit de réalité V2 : compare l'équipe en base (snapshot 2026-04-01, saison 2025-26)
à l'équipe attendue à la date du snapshot, avec matching exact insensible aux accents.
"""

from __future__ import annotations

from sqlalchemy import text
from Composant1 import search_players
from api.config import get_engine

# (nom_joueur, equipe_attendue_snapshot_2026_04_01, statut_si_ecart, source)
VERIFIED_SNAPSHOT_2026_04_01 = [
    ("Michael Porter Jr.", "BKN", "erreur de base", "source non vérifiée"),
    ("Cameron Johnson", "DEN", "erreur de base", "source non vérifiée"),
    ("Kevin Durant", "HOU", "erreur de base", "source non vérifiée"),
    ("Jalen Green", "PHX", "erreur de base", "source non vérifiée"),
    ("Dillon Brooks", "PHX", "erreur de base", "source non vérifiée"),
    ("Desmond Bane", "ORL", "erreur de base", "source non vérifiée"),
    ("Kentavious Caldwell-Pope", "MEM", "erreur de base", "source non vérifiée"),
    ("Cole Anthony", "MIL", "transfert postérieur", "source non vérifiée"),
    ("Jrue Holiday", "POR", "erreur de base", "source non vérifiée"),
    ("Anfernee Simons", "CHI", "transfert postérieur", "source non vérifiée"),
    ("Kristaps Porzingis", "GSW", "transfert postérieur", "source non vérifiée"),
    ("Terance Mann", "BKN", "erreur de base", "source non vérifiée"),
    ("Norman Powell", "MIA", "erreur de base", "source non vérifiée"),
    ("John Collins", "LAC", "erreur de base", "source non vérifiée"),
    ("Jordan Poole", "NOP", "erreur de base", "source non vérifiée"),
]


def run_audit() -> list[dict]:
    eng = get_engine()
    with eng.connect() as conn:
        abbr_by_name = {
            str(r[0]): str(r[1])
            for r in conn.execute(text("SELECT team_name, abbreviation FROM teams")).fetchall()
        }

    rows_out = []
    for name, expected_team, gap_status, source in VERIFIED_SNAPSHOT_2026_04_01:
        res = search_players(query=name, saison="2025-26", limit=1)
        if res.players:
            p = res.players[0]
            db_team = abbr_by_name.get(p.team_name or "", p.team_name or "N/A")
        else:
            db_team = "ABSENT"

        match = db_team == expected_team
        rows_out.append({
            "player": name,
            "db_team": db_team,
            "expected_team": expected_team,
            "status": "ok" if match else gap_status,
            "match": match,
            "source": source,
        })
    return rows_out


if __name__ == "__main__":
    results = run_audit()
    print(f"{'Joueur':<26} | {'Base':<6} | {'Attendu':<7} | {'Statut':<20} | Source")
    print("-" * 96)
    for r in results:
        print(f"{r['player']:<26} | {r['db_team']:<6} | {r['expected_team']:<7} | {r['status']:<20} | {r['source']}")
    mismatches = sum(1 for r in results if not r["match"])
    print(f"\nTotal : {len(results)} | Écarts : {mismatches}")
