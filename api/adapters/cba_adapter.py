"""
api / adapters / cba_adapter.py
Adaptateurs autour de Composant4 (lecture seule) pour projections pluriannuelles,
évaluation bilatérale de trades et suggestions de correction.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import bindparam, text

from Composant3 import get_player_value
from Composant4.cba_loader import load_cba_rules
from Composant4.cba_service import tool_check_move, tool_get_team_state
from Composant4.engine import propose_trades_with_team
from api.config import get_engine

LATEST_CBA_SAISON = "2025-26"

RULES_NOT_MODELED = [
    "trade_exceptions_tpe",
    "sign_and_trade_hard_cap",
    "stepien_rule_future_picks",
    "draft_picks_protections_valuation",
    "mle_and_bi_annual_assumed_unused",
    "cpsat_pool_limited_to_top_50_salaries",
]


def data_as_of_now() -> str:
    """Retourne la date du snapshot en base (data_snapshot_meta), jamais la date du jour."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            row = conn.execute(text("SELECT MAX(ingested_at) FROM data_snapshot_meta")).scalar()
        if row is not None:
            return row.isoformat() if hasattr(row, "isoformat") else str(row)
    except Exception:
        pass
    return "2026-04-01"


def generated_at_now() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def check_ownership(
    players_a: list[int],
    players_b: list[int],
    tid_a: int,
    tid_b: int,
    contracts_map: dict[int, dict[str, Any]],
) -> list[dict[str, str]]:
    """Vérifie l'appartenance de chaque joueur à l'équipe déclarée."""
    if not players_a and not players_b:
        return []
    eng = get_engine()
    with eng.connect() as conn:
        abbr_map = {
            int(r[0]): str(r[1])
            for r in conn.execute(text("SELECT team_id, abbreviation FROM teams")).fetchall()
        }
    errors: list[dict[str, str]] = []
    for pids, tid in ((players_a, tid_a), (players_b, tid_b)):
        for pid in pids:
            db_tid = contracts_map.get(pid, {}).get("team_id")
            if db_tid and int(db_tid) != tid:
                pname = contracts_map.get(pid, {}).get("player_name", f"Player {pid}")
                errors.append({
                    "code": "OWNERSHIP_MISMATCH",
                    "player": pname,
                    "declared": abbr_map.get(tid, str(tid)),
                    "actual": abbr_map.get(int(db_tid), str(db_tid)),
                })
    return errors


def resolve_team_id_and_name(team: str | int) -> tuple[int, str, str]:
    engine = get_engine()
    with engine.connect() as conn:
        if isinstance(team, int) or (isinstance(team, str) and team.isdigit()):
            row = conn.execute(
                text("SELECT team_id, team_name, abbreviation FROM teams WHERE team_id = :tid LIMIT 1"),
                {"tid": int(team)},
            ).first()
        else:
            row = conn.execute(
                text("""
                    SELECT team_id, team_name, abbreviation FROM teams
                    WHERE UPPER(abbreviation) = UPPER(:t)
                       OR team_name ILIKE :t_like
                    LIMIT 1
                """),
                {"t": str(team).strip(), "t_like": f"%{str(team).strip()}%"},
            ).first()
    if not row:
        raise ValueError(f"Équipe introuvable : '{team}'")
    return int(row[0]), str(row[1]), str(row[2])


def load_rules_with_fallback(saison: str) -> tuple[dict[str, Any], list[str]]:
    assumptions: list[str] = []
    try:
        return load_cba_rules(saison), assumptions
    except FileNotFoundError:
        assumptions.append(
            f"Règles CBA absentes pour {saison} : seuils de {LATEST_CBA_SAISON} réutilisés."
        )
        return load_cba_rules(LATEST_CBA_SAISON), assumptions


def next_season(saison: str, offset: int) -> str:
    start = int(saison.split("-")[0]) + offset
    return f"{start}-{(start + 1) % 100:02d}"


def load_contracts_for_players(
    player_ids: list[int],
    saison: str,
    salary_overrides: dict[int, int] | None = None,
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    if not player_ids:
        return {}, []
    engine = get_engine()
    assumptions: list[str] = []
    pids = [int(p) for p in player_ids]
    stmt_c = text("""
        SELECT c.player_id, p.player_name, c.cap_hit, c.base_salary, c.years_remaining
        FROM contracts c
        JOIN players p ON p.player_id = c.player_id
        WHERE c.player_id IN :pids AND c.saison = :saison
    """).bindparams(bindparam("pids", expanding=True))

    stmt_ps = text("""
        SELECT player_id, team_id, poss
        FROM player_stats
        WHERE player_id IN :pids AND saison = :saison
        ORDER BY poss DESC NULLS LAST
    """).bindparams(bindparam("pids", expanding=True))

    with engine.connect() as conn:
        c_rows = conn.execute(stmt_c, {"pids": pids, "saison": saison}).mappings().all()
        ps_rows = conn.execute(stmt_ps, {"pids": pids, "saison": saison}).mappings().all()

    ps_teams: dict[int, list[int]] = {}
    for r in ps_rows:
        ps_teams.setdefault(int(r["player_id"]), []).append(int(r["team_id"]))

    out: dict[int, dict[str, Any]] = {}
    for r in c_rows:
        pid = int(r["player_id"])
        d = dict(r)
        teams_for_saison = list(dict.fromkeys(ps_teams.get(pid, [])))
        if len(teams_for_saison) > 1:
            assumptions.append(
                f"{d['player_name']} ({pid}) a joué pour {len(teams_for_saison)} équipes en {saison} (transféré en cours de saison)."
            )
        d["team_id"] = teams_for_saison[0] if teams_for_saison else None
        if salary_overrides and pid in salary_overrides:
            d["cap_hit"] = int(salary_overrides[pid])
            d["base_salary"] = int(salary_overrides[pid])
        out[pid] = d
    if salary_overrides:
        for pid, sal in salary_overrides.items():
            if int(pid) not in out:
                out[int(pid)] = {
                    "player_id": int(pid),
                    "player_name": f"Player {pid}",
                    "team_id": None,
                    "cap_hit": int(sal),
                    "base_salary": int(sal),
                    "years_remaining": 1,
                }
    return out, assumptions


def evaluate_side_legality(
    team_id: int,
    saison: str,
    players_out: list[dict[str, Any]],
    players_in: list[dict[str, Any]],
    team_state_override: dict[str, int] | None = None,
) -> dict[str, Any]:
    if team_state_override is not None:
        total_cap_hit = int(team_state_override["total_cap_hit"])
        total_base_salary = int(team_state_override["total_base_salary"])
        nb_joueurs = int(team_state_override["nb_joueurs"])
        cap_space_before = 0
    else:
        state_out = tool_get_team_state({"team_id": team_id, "saison": saison})
        if not state_out.success:
            return {
                "verdict": "NON_VERIFIE",
                "cba_rule": state_out.error or "État salarial introuvable",
                "cap_before": 0,
                "cap_after": 0,
                "cap_space_before": 0,
                "cap_space_after": 0,
                "warnings": [],
            }
        total_cap_hit = state_out.total_cap_hit
        total_base_salary = state_out.total_base_salary
        nb_joueurs = state_out.nb_joueurs
        cap_space_before = state_out.cap_space

    chk = tool_check_move({
        "team_id": team_id,
        "saison": saison,
        "total_cap_hit": total_cap_hit,
        "total_base_salary": total_base_salary,
        "nb_joueurs": nb_joueurs,
        "move_type": "TRADE",
        "players_out": players_out,
        "players_in": players_in,
    })

    warnings: list[str] = []
    if not chk.success:
        verdict = "NON_VERIFIE"
        cba_rule = chk.error or "Erreur de validation CBA"
    elif chk.status == "legal":
        verdict = "OK"
        cba_rule = f"CBA {saison} (cba_{saison}.yaml) : toutes les règles modélisées sont respectées"
    elif chk.blocking_rule == "check_roster_size":
        # La taille du roster (min 14) n'est pas bloquante au moment du trade (14 jours pour compléter)
        verdict = "OK"
        cba_rule = "CBA : matching salarial respecté (alerte taille de roster)"
        warnings.append(f"check_roster_size: {chk.blocking_reason}")
    elif chk.blocking_reason and "NON_VERIFIE:" in chk.blocking_reason:
        verdict = "NON_VERIFIE"
        cba_rule = chk.blocking_reason
    else:
        verdict = "NON"
        cba_rule = f"{chk.blocking_rule}: {chk.blocking_reason}" if chk.blocking_rule else (chk.blocking_reason or "Règle CBA bloquante")

    return {
        "verdict": verdict,
        "cba_rule": cba_rule,
        "cap_before": total_cap_hit,
        "cap_after": chk.cap_hit_after if chk.success else total_cap_hit,
        "cap_space_before": cap_space_before,
        "cap_space_after": chk.cap_space_after if chk.success else cap_space_before,
        "warnings": warnings,
    }


def value_players_list(player_ids: list[int], contracts_map: dict[int, dict[str, Any]], saison: str) -> list[dict[str, Any]]:
    rules, _ = load_rules_with_fallback(saison)
    salary_cap = int(rules["thresholds"]["salary_cap"])
    results = []
    for pid in player_ids:
        c = contracts_map.get(pid, {})
        val = get_player_value(player_id=pid, saison=saison)
        cap_hit = int(c.get("cap_hit") if c.get("cap_hit") is not None else (val.cap_hit or 0))
        surplus = (val.valeur_dollars - cap_hit) if val.valeur_dollars is not None else None
        sig = val.signal
        # 0.25 correspond au niveau du contrat maximal le plus bas (0-6 ans d'expérience)
        if sig and ("SOUS-PAYÉ" in sig or "SUR-PAYÉ" in sig) and salary_cap > 0 and (cap_hit / salary_cap) >= 0.25:
            sig = f"{sig} (plafond de marché : surplus potentiellement sous-estimé)"
        results.append({
            "player_id": pid,
            "player_name": val.player_name or c.get("player_name") or f"Player {pid}",
            "cap_hit": cap_hit,
            "valeur_dollars": val.valeur_dollars,
            "p10_dollars": val.p10_dollars,
            "p90_dollars": val.p90_dollars,
            "surplus": surplus,
            "signal": sig,
        })
    return results


def fix_illegal_trade(
    team_a_id: int,
    team_b_id: int,
    saison: str,
    n_solutions: int = 3,
    players_a: list[int] | None = None,
    players_b: list[int] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    moves = propose_trades_with_team(
        team_id=team_a_id,
        partner_team_id=team_b_id,
        saison=saison,
        n_solutions=max(n_solutions * 3, 10),
    )
    req_a = set(players_a or [])
    req_b = set(players_b or [])

    all_alts = []
    for m in moves:
        out_ids = {c.player_id for c in m.move.players_out}
        in_ids = {c.player_id for c in m.move.players_in}
        if req_a and not req_a.issubset(out_ids):
            continue
        if req_b and not req_b.issubset(in_ids):
            continue
        p_out = [{"player_id": c.player_id, "player_name": c.player_name, "team_id": c.team_id, "cap_hit": c.cap_hit, "base_salary": c.base_salary, "years_remaining": c.years_remaining} for c in m.move.players_out]
        p_in = [{"player_id": c.player_id, "player_name": c.player_name, "team_id": c.team_id, "cap_hit": c.cap_hit, "base_salary": c.base_salary, "years_remaining": c.years_remaining} for c in m.move.players_in]
        leg_a = evaluate_side_legality(team_a_id, saison, p_out, p_in)
        leg_b = evaluate_side_legality(team_b_id, saison, p_in, p_out)
        legal_both = leg_a["verdict"] == "OK" and leg_b["verdict"] == "OK"
        all_alts.append({
            "description": m.move.description or m.summary,
            "players_out": [c.player_name for c in m.move.players_out],
            "players_in": [c.player_name for c in m.move.players_in],
            "salary_out": m.move.salary_out,
            "salary_in": m.move.salary_in,
            "value_delta": m.value_delta,
            "verdict_team_a": leg_a["verdict"],
            "verdict_team_b": leg_b["verdict"],
            "legal_both": legal_both,
        })
        if len(all_alts) >= n_solutions and legal_both:
            break

    if not all_alts and (req_a or req_b):
        return [], "Aucune solution trouvée incluant les joueurs sélectionnés dans le pool CP-SAT."

    both_ok = [a for a in all_alts if a["legal_both"]][:n_solutions]
    if both_ok:
        return both_ok, None
    return all_alts[:n_solutions], "Aucune solution bilatérale (équipes A et B au-dessus du premier apron : salaires entrants = sortants requis). Troisième équipe nécessaire."
