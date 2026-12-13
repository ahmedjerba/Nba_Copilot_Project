"""
scripts / audit_reality_2025_26.py
Audit de réalité : compare l'équipe en base (saison 2025-26) à 15 transferts vérifiés de l'été 2025.
"""

from __future__ import annotations

from sqlalchemy import text
from api.config import get_engine

VERIFIED_TRANSFERS_2025 = [
    ("Michael Porter Jr.", "BKN", "https://www.nba.com/news/nuggets-nets-michael-porter-jr-cam-johnson-trade"),
    ("Cameron Johnson", "DEN", "https://www.nba.com/news/nuggets-nets-michael-porter-jr-cam-johnson-trade"),
    ("Kevin Durant", "HOU", "https://www.nba.com/news/suns-rockets-kevin-durant-trade"),
    ("Jalen Green", "PHX", "https://www.nba.com/news/suns-rockets-kevin-durant-trade"),
    ("Dillon Brooks", "PHX", "https://www.nba.com/news/suns-rockets-kevin-durant-trade"),
    ("Desmond Bane", "ORL", "https://www.nba.com/news/magic-grizzlies-desmond-bane-trade"),
    ("Kentavious Caldwell-Pope", "MEM", "https://www.nba.com/news/magic-grizzlies-desmond-bane-trade"),
    ("Cole Anthony", "MEM", "https://www.nba.com/news/magic-grizzlies-desmond-bane-trade"),
    ("Jrue Holiday", "POR", "https://www.nba.com/news/celtics-blazers-jrue-holiday-anfernee-simons-trade"),
    ("Anfernee Simons", "BOS", "https://www.nba.com/news/celtics-blazers-jrue-holiday-anfernee-simons-trade"),
    ("Kristaps Porzingis", "ATL", "https://www.nba.com/news/celtics-hawks-kristaps-porzingis-trade"),
    ("Terance Mann", "BKN", "https://www.nba.com/news/hawks-nets-terance-mann-trade"),
    ("Norman Powell", "MIA", "https://www.nba.com/news/heat-clippers-jazz-norman-powell-john-collins-trade"),
    ("John Collins", "LAC", "https://www.nba.com/news/heat-clippers-jazz-norman-powell-john-collins-trade"),
    ("Jordan Poole", "NOP", "https://www.nba.com/news/wizards-pelicans-cj-mccollum-jordan-poole-trade"),
]


def run_audit() -> list[dict]:
    eng = get_engine()
    rows_out = []
    with eng.connect() as conn:
        for name, expected_team, url in VERIFIED_TRANSFERS_2025:
            r = conn.execute(
                text("""
                    SELECT p.player_name, COALESCE(t.abbreviation, p.team_name, 'N/A') AS db_team
                    FROM players p
                    LEFT JOIN player_stats ps ON ps.player_id = p.player_id AND ps.saison = '2025-26'
                    LEFT JOIN teams t ON t.team_id = COALESCE(ps.team_id, p.team_id)
                    WHERE p.player_name ILIKE :q
                    ORDER BY ps.poss DESC NULLS LAST
                    LIMIT 1
                """),
                {"q": f"%{name.split()[-1]}%"},
            ).first()
            db_team = r[1] if r else "ABSENT"
            rows_out.append({
                "player": name,
                "db_team": db_team,
                "expected_team": expected_team,
                "match": db_team == expected_team,
                "source_url": url,
            })
    return rows_out


if __name__ == "__main__":
    results = run_audit()
    print(f"{'Joueur':<26} | {'Base':<6} | {'Réel':<6} | {'OK':<5} | Source")
    print("-" * 100)
    for r in results:
        print(f"{r['player']:<26} | {r['db_team']:<6} | {r['expected_team']:<6} | {str(r['match']):<5} | {r['source_url']}")
    mismatches = sum(1 for r in results if not r["match"])
    print(f"\nTotal : {len(results)} | Écarts : {mismatches}")
