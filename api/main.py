"""
api / main.py
Application FastAPI exposant les composants C1, C3, C4, C5 et le CRUD /scenarios.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Response
from sqlalchemy import text

from Composant1 import SearchPlayersResponse, search_players
from Composant3 import PlayerValueResponse, get_player_value
from Composant4.cba_service import (
    CheckMoveInput,
    CheckMoveOutput,
    ProposeMovesInput,
    ProposeMovesOutput,
    TeamStateOutput,
    tool_check_move,
    tool_get_team_state,
    tool_propose_moves,
)
from Composant4.engine import propose_trade_for_target
from Composant4.schemas import MoveResult
from Composant5 import ComparableMode, ComparableRequest, ComparableResponse, find as c5_find
from api.adapters.cba_adapter import (
    RULES_NOT_MODELED,
    check_ownership,
    data_as_of_now,
    evaluate_side_legality,
    fix_illegal_trade,
    generated_at_now,
    load_contracts_for_players,
    load_rules_with_fallback,
    next_season,
    resolve_team_id_and_name,
    value_players_list,
)
from api.config import DEFAULT_SAISON, get_engine, logger
from api.schemas import (
    CapProjectionResponse,
    CopilotAskRequest,
    ExpiringContractItem,
    MoveCheckResponse,
    Scenario,
    ScenarioCompareItem,
    ScenarioCompareResponse,
    ScenarioCreate,
    ScenarioEvaluation,
    ScenarioUpdate,
    SeasonCapProjection,
    TradeEvaluateRequest,
    TradeEvaluateResponse,
    TradeFixAlternative,
    TradeFixRequest,
    TradeFixResponse,
    TradePlayerValuation,
    TradeSideSummary,
    TradeTargetRequest,
)

_MIGRATION_PATH = Path(__file__).resolve().parent / "migrations" / "001_create_scenarios.sql"
_MIGRATION_002_PATH = Path(__file__).resolve().parent / "migrations" / "002_add_last_evaluation.sql"
_MIGRATION_003_PATH = Path(__file__).resolve().parent / "migrations" / "003_data_snapshot_meta_and_overrides.sql"

_BASE_RULES_NOT_MODELED = [
    "trade_exceptions_tpe",
    "sign_and_trade_hard_cap",
    "stepien_rule_future_picks",
    "hard_cap_first_apron_triggers",
]


def _ensure_scenarios_table() -> None:
    try:
        sql1 = _MIGRATION_PATH.read_text(encoding="utf-8")
        sql2 = _MIGRATION_002_PATH.read_text(encoding="utf-8")
        sql3 = _MIGRATION_003_PATH.read_text(encoding="utf-8")
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(text(sql1))
            conn.execute(text(sql2))
            conn.execute(text(sql3))
        logger.info("Table scenarios vérifiée/créée.")
    except Exception as exc:
        logger.warning("Migration scenarios ignorée au démarrage (%s)", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_scenarios_table()
    yield


app = FastAPI(
    title="NBA Front-Office Copilot API",
    version="1.0.0",
    description="API REST autour des composants C1 (Recherche), C3 (Valorisation), C4 (CBA + OR-Tools), C5 (Comparables) et Scénarios.",
    lifespan=lifespan,
)


def _resolve_team_id(team: str | int) -> int:
    if isinstance(team, int) or (isinstance(team, str) and team.isdigit()):
        return int(team)
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("""
                SELECT team_id FROM teams
                WHERE UPPER(abbreviation) = UPPER(:t)
                   OR team_name ILIKE :t_like
                LIMIT 1
            """),
            {"t": str(team).strip(), "t_like": f"%{str(team).strip()}%"},
        ).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Équipe introuvable : '{team}'")
    return int(row[0])


def _build_move_verdict(out: CheckMoveOutput, has_picks: bool = False, saison: str = DEFAULT_SAISON) -> tuple[str, str, list[str]]:
    rules_not_modeled = list(_BASE_RULES_NOT_MODELED)
    if has_picks:
        rules_not_modeled.append("draft_picks_protections_valuation")

    if not out.success:
        return "NON_VERIFIE", out.error or "Erreur de validation CBA", rules_not_modeled
    if out.status == "legal":
        if saison == "2022-23":
            return "OK", "CBA 2022-23 (cba_2022-23.yaml) : règles modélisées respectées (aprons non applicables cette saison)", rules_not_modeled
        return "OK", f"CBA {saison} (cba_{saison}.yaml) : toutes les règles modélisées sont respectées", rules_not_modeled
    cba_rule = f"{out.blocking_rule}: {out.blocking_reason}" if out.blocking_rule else (out.blocking_reason or "Règle CBA bloquante")
    if "NON_VERIFIE" in cba_rule:
        return "NON_VERIFIE", cba_rule, rules_not_modeled
    return "NON", cba_rule, rules_not_modeled


# ── Teams & CBA (Composant 4) ─────────────────────────────────────────────────


@app.get("/teams/{team}/state", response_model=TeamStateOutput, tags=["CBA & Équipes"])
def get_team_state(team: str, saison: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$")):
    tid = _resolve_team_id(team)
    out = tool_get_team_state({"team_id": tid, "saison": saison})
    if not out.success:
        raise HTTPException(status_code=404, detail=out.error or "État financier introuvable")
    return out


@app.post("/moves/check", response_model=MoveCheckResponse, tags=["CBA & Équipes"])
def check_move(payload: CheckMoveInput):
    out = tool_check_move(payload.model_dump())
    verdict, cba_rule, rules_not_modeled = _build_move_verdict(
        out, has_picks=bool(payload.picks_in or payload.picks_out), saison=payload.saison
    )
    if not out.success:
        raise HTTPException(status_code=400, detail=out.error or "Input move invalide")

    val_errors = []
    warnings = []
    if payload.players_out:
        pids_out = [int(p["player_id"]) for p in payload.players_out if p.get("player_id")]
        if pids_out:
            cmap, _ = load_contracts_for_players(pids_out, payload.saison)
            val_errors = check_ownership(pids_out, [], payload.team_id, payload.team_id, cmap)
            if val_errors:
                verdict = "NON_VERIFIE"
                cba_rule = None
                warnings.append("indicatif, équipes non vérifiées")

    return MoveCheckResponse(
        verdict=verdict,
        cba_rule=cba_rule,
        rules_not_modeled=rules_not_modeled,
        validation_errors=val_errors,
        warnings=warnings,
        data_as_of=data_as_of_now(),
        generated_at=generated_at_now(),
        details=out,
    )


@app.post("/moves/suggest", response_model=ProposeMovesOutput, tags=["CBA & Équipes"])
def suggest_moves(payload: ProposeMovesInput):
    out = tool_propose_moves(payload.model_dump())
    if not out.success:
        raise HTTPException(status_code=400, detail=out.error or "Erreur lors de la génération de moves")
    return out


@app.post("/trades/targets", response_model=list[MoveResult], tags=["CBA & Équipes"])
def trade_targets(payload: TradeTargetRequest):
    tid = _resolve_team_id(payload.team)
    try:
        return propose_trade_for_target(
            team_id=tid,
            target_player_id=payload.target_player_id,
            saison=payload.saison,
            n_solutions=payload.n_solutions,
        )
    except Exception as exc:
        logger.error("Erreur /trades/targets : %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


# ── Players (Composants 1, 3, 5) ──────────────────────────────────────────────


@app.get("/players/search", response_model=SearchPlayersResponse, tags=["Joueurs"])
def api_search_players(
    query: Optional[str] = None,
    team: Optional[str] = None,
    position: Optional[str] = None,
    max_cap_hit: Optional[int] = Query(default=None, ge=0),
    saison: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$"),
    limit: int = Query(default=20, ge=1, le=100),
):
    res = search_players(
        query=query,
        team=team,
        position=position,
        max_cap_hit=max_cap_hit,
        saison=saison,
        limit=limit,
    )
    if res.erreur:
        raise HTTPException(status_code=500, detail=res.erreur)
    return res


@app.get("/players/{player_id}/value", response_model=PlayerValueResponse, tags=["Joueurs"])
def api_player_value(
    player_id: int,
    saison: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$"),
):
    res = get_player_value(player_id=player_id, saison=saison)
    if res.erreur and res.valeur_dollars is None:
        raise HTTPException(status_code=404, detail=res.erreur)
    return res


@app.get("/players/{player_id}/comparables", response_model=ComparableResponse, tags=["Joueurs"])
def api_player_comparables(
    player_id: int,
    season: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$"),
    mode: ComparableMode = ComparableMode.current,
    k: int = Query(default=5, ge=1, le=20),
    age_window: float = Query(default=2.0, ge=0.5, le=5.0),
    role_filter: Optional[str] = None,
):
    try:
        req = ComparableRequest(
            mode=mode,
            player_id=player_id,
            season=season,
            k=min(k + 3, 20),
            age_window=age_window,
            role_filter=role_filter,
        )
        resp = c5_find(get_engine(), req)
        filtered = [c for c in resp.comparables if c.player_id != player_id][:k]
        resp.comparables = filtered
        resp.total_found = len(filtered)
        return resp
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error("Erreur /players/%s/comparables : %s", player_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ── CRUD /scenarios ───────────────────────────────────────────────────────────


@app.post("/scenarios", response_model=Scenario, status_code=201, tags=["Scénarios"])
def create_scenario(body: ScenarioCreate):
    engine = get_engine()
    with engine.begin() as conn:
        row = conn.execute(
            text("""
                INSERT INTO scenarios (name, team_id, saison, move_type, payload, notes)
                VALUES (:name, :team_id, :saison, :move_type, CAST(:payload AS jsonb), :notes)
                RETURNING id, name, team_id, saison, move_type, payload, notes, last_evaluation, created_at, updated_at
            """),
            {
                "name": body.name,
                "team_id": body.team_id,
                "saison": body.saison,
                "move_type": body.move_type,
                "payload": json.dumps(body.payload),
                "notes": body.notes,
            },
        ).mappings().first()
    return Scenario(**dict(row))


@app.get("/scenarios", response_model=list[Scenario], tags=["Scénarios"])
def list_scenarios(team_id: Optional[int] = None):
    engine = get_engine()
    with engine.connect() as conn:
        if team_id is not None:
            rows = conn.execute(
                text("SELECT * FROM scenarios WHERE team_id = :tid ORDER BY updated_at DESC"),
                {"tid": team_id},
            ).mappings().all()
        else:
            rows = conn.execute(text("SELECT * FROM scenarios ORDER BY updated_at DESC")).mappings().all()
    return [Scenario(**dict(r)) for r in rows]


@app.get("/scenarios/compare", response_model=ScenarioCompareResponse, tags=["Scénarios"])
def compare_scenarios(ids: str = Query(..., description="IDs séparés par des virgules (2 à 3), ex: 1,2")):
    id_list = [int(x.strip()) for x in ids.split(",") if x.strip().isdigit()]
    if len(id_list) < 2 or len(id_list) > 3:
        raise HTTPException(status_code=400, detail="Fournir 2 à 3 IDs de scénarios valides.")

    items: list[ScenarioCompareItem] = []
    for sid in id_list:
        sc = get_scenario(sid)
        ev = sc.last_evaluation
        if not ev:
            evaluate_scenario(sid)
            sc = get_scenario(sid)
            ev = sc.last_evaluation or {}

        ta = ev.get("team_a", {})
        tb = ev.get("team_b", {})
        cap_proj = ev.get("cap_projection_first", {})
        risks = ev.get("risks", [])

        p_in = tb.get("players_out", [])
        p_out = ta.get("players_out", [])
        surplus_in = sum((p.get("surplus") or 0) for p in p_in)
        surplus_out = sum((p.get("surplus") or 0) for p in p_out)
        p10_sum = sum((p.get("p10_dollars") or 0) for p in p_in)
        p90_sum = sum((p.get("p90_dollars") or 0) for p in p_in)

        items.append(
            ScenarioCompareItem(
                scenario_id=sc.id,
                name=sc.name,
                saison=sc.saison,
                verdict_team_a=ta.get("verdict", "NON_VERIFIE"),
                verdict_team_b=tb.get("verdict", "NON_VERIFIE"),
                cba_rule_a=ta.get("cba_rule", ""),
                cba_rule_b=tb.get("cba_rule", ""),
                cap_before_a=ta.get("cap_before"),
                cap_after_a=ta.get("cap_after"),
                distance_to_tax=cap_proj.get("distance_to_tax"),
                distance_to_first_apron=cap_proj.get("distance_to_first_apron"),
                distance_to_second_apron=cap_proj.get("distance_to_second_apron"),
                net_surplus_a=surplus_in - surplus_out,
                conservative_p10_sum=p10_sum,
                conservative_p90_sum=p90_sum,
                contract_years_committed=len(p_in),
                risk_count=len(risks),
            )
        )
    return ScenarioCompareResponse(scenarios=items, data_as_of=data_as_of_now())


@app.get("/scenarios/{scenario_id}", response_model=Scenario, tags=["Scénarios"])
def get_scenario(scenario_id: int):
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM scenarios WHERE id = :id"),
            {"id": scenario_id},
        ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Scénario {scenario_id} introuvable")
    return Scenario(**dict(row))


@app.put("/scenarios/{scenario_id}", response_model=Scenario, tags=["Scénarios"])
def update_scenario(scenario_id: int, body: ScenarioUpdate):
    existing = get_scenario(scenario_id)
    engine = get_engine()
    with engine.begin() as conn:
        row = conn.execute(
            text("""
                UPDATE scenarios
                SET name = :name,
                    saison = :saison,
                    move_type = :move_type,
                    payload = CAST(:payload AS jsonb),
                    notes = :notes,
                    updated_at = NOW()
                WHERE id = :id
                RETURNING id, name, team_id, saison, move_type, payload, notes, created_at, updated_at
            """),
            {
                "id": scenario_id,
                "name": body.name if body.name is not None else existing.name,
                "saison": body.saison if body.saison is not None else existing.saison,
                "move_type": body.move_type if body.move_type is not None else existing.move_type,
                "payload": json.dumps(body.payload if body.payload is not None else existing.payload),
                "notes": body.notes if body.notes is not None else existing.notes,
            },
        ).mappings().first()
    return Scenario(**dict(row))


@app.delete("/scenarios/{scenario_id}", status_code=204, tags=["Scénarios"])
def delete_scenario(scenario_id: int):
    engine = get_engine()
    with engine.begin() as conn:
        res = conn.execute(text("DELETE FROM scenarios WHERE id = :id"), {"id": scenario_id})
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Scénario {scenario_id} introuvable")
    return None


@app.post("/scenarios/{scenario_id}/evaluate", response_model=ScenarioEvaluation, tags=["Scénarios"])
def evaluate_scenario(scenario_id: int):
    sc = get_scenario(scenario_id)
    move_payload = dict(sc.payload)

    # Cas 1 : scénario Trade Lab complet (team_a, team_b, players_a, players_b)
    if "team_b" in move_payload and ("players_a" in move_payload or "players_b" in move_payload):
        req = TradeEvaluateRequest(
            team_a=move_payload.get("team_a", sc.team_id),
            team_b=move_payload["team_b"],
            players_a=move_payload.get("players_a", []),
            players_b=move_payload.get("players_b", []),
            saison=sc.saison,
            team_state_a=move_payload.get("team_state_a"),
            team_state_b=move_payload.get("team_state_b"),
            salary_overrides={int(k): int(v) for k, v in move_payload.get("salary_overrides", {}).items()},
            state_source=move_payload.get("state_source", "db_snapshot"),
        )
        trade_res = evaluate_trade(req)
        cap_proj = get_team_cap_projection(str(sc.team_id), base_saison=sc.saison, seasons=1)
        cap_first = cap_proj.projections[0].model_dump() if cap_proj.projections else {}

        risks = []
        if sc.saison != DEFAULT_SAISON:
            risk_status = "non évalué (saison historique)"
        else:
            from api.adapters.risk_adapter import fetch_player_risks

            any_failed = False
            for p in trade_res.team_a.players_out + trade_res.team_b.players_out:
                p_risks, ok = fetch_player_risks(p.player_id, p.player_name)
                if not ok:
                    any_failed = True
                risks.extend(p_risks)
            if any_failed and not risks:
                risk_status = "recherche indisponible"
            elif risks:
                risk_status = f"signaux : {len(risks)} alerte(s)"
            else:
                risk_status = "aucun signal trouvé"

        snapshot = trade_res.model_dump()
        snapshot["cap_projection_first"] = cap_first
        snapshot["risks"] = risks
        snapshot["risk_status"] = risk_status
        snapshot["picks_out"] = move_payload.get("picks_out", [])
        snapshot["picks_in"] = move_payload.get("picks_in", [])

        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE scenarios SET last_evaluation = CAST(:ev AS jsonb), updated_at = NOW() WHERE id = :id"),
                {"ev": json.dumps(snapshot), "id": sc.id},
            )

        return ScenarioEvaluation(
            scenario_id=sc.id,
            verdict=trade_res.overall_verdict,
            cba_rule=trade_res.team_a.cba_rule,
            rules_not_modeled=trade_res.rules_not_modeled,
            cap_hit_after=trade_res.team_a.cap_after,
            cap_space_after=trade_res.team_a.cap_space_after,
            value_delta=trade_res.team_b.total_value_out - trade_res.team_a.total_value_out,
        )

    # Cas 2 : scénario move simple (check_move)
    move_payload.setdefault("team_id", sc.team_id)
    move_payload.setdefault("saison", sc.saison)
    move_payload.setdefault("move_type", sc.move_type.upper())

    if "total_cap_hit" not in move_payload or "nb_joueurs" not in move_payload:
        state_out = tool_get_team_state({"team_id": sc.team_id, "saison": sc.saison})
        if state_out.success:
            move_payload.setdefault("total_cap_hit", state_out.total_cap_hit)
            move_payload.setdefault("total_base_salary", state_out.total_base_salary)
            move_payload.setdefault("nb_joueurs", state_out.nb_joueurs)

    out = tool_check_move(move_payload)
    verdict, cba_rule, rules_not_modeled = _build_move_verdict(
        out, has_picks=bool(move_payload.get("picks_in") or move_payload.get("picks_out"))
    )
    snapshot = {
        "overall_verdict": verdict,
        "cba_rule": cba_rule,
        "rules_not_modeled": rules_not_modeled,
        "data_as_of": data_as_of_now(),
        "state_source": "db_snapshot",
    }
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE scenarios SET last_evaluation = CAST(:ev AS jsonb), updated_at = NOW() WHERE id = :id"),
            {"ev": json.dumps(snapshot), "id": sc.id},
        )
    return ScenarioEvaluation(
        scenario_id=sc.id,
        verdict=verdict,
        cba_rule=cba_rule,
        rules_not_modeled=rules_not_modeled,
        cap_hit_after=out.cap_hit_after if out.success else None,
        cap_space_after=out.cap_space_after if out.success else None,
        value_delta=out.value_delta if out.success else None,
        value_signal=out.value_signal if out.success else None,
        details=out if out.success else None,
    )


# ── Cap Projection, Trade Evaluate & Trade Fix ────────────────────────────────


@app.get("/teams/{team}/cap-projection", response_model=CapProjectionResponse, tags=["CBA & Équipes"])
def get_team_cap_projection(
    team: str,
    base_saison: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$"),
    seasons: int = Query(default=3, ge=1, le=5),
):
    try:
        tid, tname, abbr = resolve_team_id_and_name(team)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    engine = get_engine()
    projections: list[SeasonCapProjection] = []
    assumptions: list[str] = [
        "Masse salariale future estimée à partir des contrats actifs (years_remaining) si team_payrolls est absent."
    ]

    with engine.connect() as conn:
        base_contracts = conn.execute(
            text("""
                WITH ps_season AS (
                    SELECT DISTINCT ON (player_id) player_id, team_id
                    FROM player_stats
                    WHERE saison = :saison
                    ORDER BY player_id, poss DESC NULLS LAST
                )
                SELECT c.player_id, p.player_name, c.cap_hit, c.years_remaining
                FROM contracts c
                JOIN players p ON p.player_id = c.player_id
                JOIN ps_season ps ON ps.player_id = c.player_id
                WHERE ps.team_id = :tid AND c.saison = :saison
                ORDER BY c.cap_hit DESC
            """),
            {"tid": tid, "saison": base_saison},
        ).mappings().all()

        for i in range(seasons):
            s = next_season(base_saison, i)
            rules, r_assumptions = load_rules_with_fallback(s)
            assumptions.extend(r_assumptions)
            thr = rules["thresholds"]

            tp_row = conn.execute(
                text("SELECT total_cap_hit FROM team_payrolls WHERE team_id = :tid AND saison = :saison"),
                {"tid": tid, "saison": s},
            ).first()

            if tp_row:
                total_cap_hit = int(tp_row[0])
            else:
                total_cap_hit = sum(
                    int(c["cap_hit"]) for c in base_contracts if (c["years_remaining"] or 1) > i
                )

            expiring = [
                ExpiringContractItem(
                    player_id=int(c["player_id"]),
                    player_name=str(c["player_name"]),
                    cap_hit=int(c["cap_hit"]),
                    years_remaining=int(c["years_remaining"] or 1) - i,
                )
                for c in base_contracts
                if (c["years_remaining"] or 1) - i == 1
            ]

            cap = int(thr["salary_cap"])
            tax = int(thr["luxury_tax"])
            apron1 = thr.get("first_apron")
            apron2 = thr.get("second_apron")

            projections.append(
                SeasonCapProjection(
                    saison=s,
                    total_cap_hit=total_cap_hit,
                    salary_cap=cap,
                    cap_space=cap - total_cap_hit,
                    luxury_tax_threshold=tax,
                    distance_to_tax=tax - total_cap_hit,
                    first_apron_threshold=int(apron1) if apron1 else None,
                    distance_to_first_apron=(int(apron1) - total_cap_hit) if apron1 else None,
                    second_apron_threshold=int(apron2) if apron2 else None,
                    distance_to_second_apron=(int(apron2) - total_cap_hit) if apron2 else None,
                    expiring_contracts=expiring,
                )
            )

    return CapProjectionResponse(
        team_id=tid,
        team_name=tname,
        abbreviation=abbr,
        projections=projections,
        assumptions=list(dict.fromkeys(assumptions)),
        data_as_of=data_as_of_now(),
    )


@app.post("/trades/evaluate", response_model=TradeEvaluateResponse, tags=["CBA & Équipes"])
def evaluate_trade(payload: TradeEvaluateRequest):
    try:
        tid_a, name_a, abbr_a = resolve_team_id_and_name(payload.team_a)
        tid_b, name_b, abbr_b = resolve_team_id_and_name(payload.team_b)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    all_pids = list(set(payload.players_a + payload.players_b))
    contracts_map, data_assumptions = load_contracts_for_players(
        all_pids, payload.saison, salary_overrides=payload.salary_overrides or None
    )

    def _to_c4_list(pids: list[int], default_tid: int) -> list[dict]:
        return [
            {
                "player_id": pid,
                "player_name": contracts_map.get(pid, {}).get("player_name", f"Player {pid}"),
                "team_id": default_tid if payload.state_source == "fixture" else (contracts_map.get(pid, {}).get("team_id") or default_tid),
                "cap_hit": contracts_map.get(pid, {}).get("cap_hit", 0),
                "base_salary": contracts_map.get(pid, {}).get("base_salary", 0),
                "years_remaining": contracts_map.get(pid, {}).get("years_remaining", 1),
            }
            for pid in pids
        ]

    c4_a = _to_c4_list(payload.players_a, tid_a)
    c4_b = _to_c4_list(payload.players_b, tid_b)

    state_a_ovr = payload.team_state_a.model_dump() if payload.team_state_a else None
    state_b_ovr = payload.team_state_b.model_dump() if payload.team_state_b else None
    state_source = payload.state_source
    if state_a_ovr is not None and state_b_ovr is not None and state_source == "db_snapshot":
        state_source = "user_provided"

    leg_a = evaluate_side_legality(tid_a, payload.saison, c4_a, c4_b, team_state_override=state_a_ovr)
    leg_b = evaluate_side_legality(tid_b, payload.saison, c4_b, c4_a, team_state_override=state_b_ovr)

    # Validation d'appartenance (exemptée pour les fixtures)
    val_errors: list[dict] = []
    ownership_warnings: list[str] = []
    if payload.state_source != "fixture":
        val_errors = check_ownership(payload.players_a, payload.players_b, tid_a, tid_b, contracts_map)
        if val_errors:
            ownership_warnings.append("indicatif, équipes non vérifiées")
            for err in val_errors:
                if err["declared"] == abbr_a:
                    leg_a["verdict"] = "NON_VERIFIE"
                    leg_a["cba_rule"] = None
                if err["declared"] == abbr_b:
                    leg_b["verdict"] = "NON_VERIFIE"
                    leg_b["cba_rule"] = None

    vals_a = [TradePlayerValuation(**v) for v in value_players_list(payload.players_a, contracts_map, payload.saison)]
    vals_b = [TradePlayerValuation(**v) for v in value_players_list(payload.players_b, contracts_map, payload.saison)]

    if leg_a["verdict"] == "NON_VERIFIE" or leg_b["verdict"] == "NON_VERIFIE":
        overall = "NON_VERIFIE"
    elif leg_a["verdict"] == "OK" and leg_b["verdict"] == "OK":
        overall = "OK"
    elif leg_a["verdict"] == "NON" or leg_b["verdict"] == "NON":
        overall = "NON"
    else:
        overall = "NON_VERIFIE"

    assumptions = [
        "MLE et Bi-Annual supposées non utilisées (mle_used=False, bi_annual_used=False).",
        "Facteurs globaux du modèle utilisés pour la valorisation (Composant 3).",
    ] + data_assumptions
    if state_source == "db_snapshot" and payload.saison != DEFAULT_SAISON:
        assumptions.append("état de l'équipe non daté du trade")

    warnings = list(leg_a.get("warnings", [])) + list(leg_b.get("warnings", [])) + ownership_warnings

    return TradeEvaluateResponse(
        saison=payload.saison,
        overall_verdict=overall,
        state_source=state_source,
        team_a=TradeSideSummary(
            team_id=tid_a,
            team_name=name_a,
            verdict=leg_a["verdict"],
            cba_rule=leg_a["cba_rule"],
            players_out=vals_a,
            total_salary_out=sum(v.cap_hit for v in vals_a),
            total_value_out=sum(v.valeur_dollars or 0 for v in vals_a),
            total_surplus_out=sum(v.surplus or 0 for v in vals_a),
            cap_before=leg_a["cap_before"],
            cap_after=leg_a["cap_after"],
            cap_space_before=leg_a["cap_space_before"],
            cap_space_after=leg_a["cap_space_after"],
        ),
        team_b=TradeSideSummary(
            team_id=tid_b,
            team_name=name_b,
            verdict=leg_b["verdict"],
            cba_rule=leg_b["cba_rule"],
            players_out=vals_b,
            total_salary_out=sum(v.cap_hit for v in vals_b),
            total_value_out=sum(v.valeur_dollars or 0 for v in vals_b),
            total_surplus_out=sum(v.surplus or 0 for v in vals_b),
            cap_before=leg_b["cap_before"],
            cap_after=leg_b["cap_after"],
            cap_space_before=leg_b["cap_space_before"],
            cap_space_after=leg_b["cap_space_after"],
        ),
        validation_errors=val_errors,
        rules_not_modeled=RULES_NOT_MODELED,
        warnings=warnings,
        assumptions=assumptions,
        data_as_of=data_as_of_now(),
        generated_at=generated_at_now(),
    )


@app.post("/trades/fix", response_model=TradeFixResponse, tags=["CBA & Équipes"])
def fix_trade(payload: TradeFixRequest):
    try:
        tid_a, _, _ = resolve_team_id_and_name(payload.team_a)
        tid_b, _, _ = resolve_team_id_and_name(payload.team_b)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    alts, msg = fix_illegal_trade(
        tid_a,
        tid_b,
        payload.saison,
        n_solutions=payload.n_solutions,
        players_a=payload.players_a or None,
        players_b=payload.players_b or None,
    )
    return TradeFixResponse(
        saison=payload.saison,
        verdict="OK" if any(a["legal_both"] for a in alts) else "NON",
        cba_rule=None,
        message=msg,
        alternatives=[TradeFixAlternative(**a) for a in alts],
        rules_not_modeled=RULES_NOT_MODELED,
        assumptions=[
            "Optimisation CP-SAT limitée aux 50 plus gros salaires disponibles (Composant 4).",
        ],
        data_as_of=data_as_of_now(),
        generated_at=generated_at_now(),
    )


@app.post("/scenarios/{scenario_id}/memo", tags=["Scénarios"])
def export_scenario_memo(scenario_id: int):
    sc = get_scenario(scenario_id)
    if not sc.last_evaluation:
        evaluate_scenario(scenario_id)
        sc = get_scenario(scenario_id)

    from api.memo import build_facts, render_deterministic_memo, render_memo_pdf
    from api.memo.renderer import verdict_label

    facts = build_facts(sc.model_dump())
    memo_text = render_deterministic_memo(facts)
    banner = (
        f"Verdict : {verdict_label(facts.overall_verdict)} | "
        f"Δ salaire : {facts.team_a.delta_salary:+,} $ | "
        f"Δ valeur : {facts.team_a.delta_value:+,} $ | "
        f"Limites : {len(facts.limits_fr)}"
    )
    pdf_bytes = render_memo_pdf(memo_text, title=f"Mémo — {sc.name}", banner=banner)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="memo_scenario_{scenario_id}.pdf"'},
    )


@app.get("/players/{player_id}/profile", tags=["Joueurs"])
def api_player_profile(
    player_id: int,
    saison: str = Query(default=DEFAULT_SAISON, pattern=r"^\d{4}-\d{2}$"),
):
    eng = get_engine()
    with eng.connect() as conn:
        row = conn.execute(
            text("""
                SELECT pf.pts_per100_shrunk, pf.ast_per100_shrunk, pf.reb_per100_shrunk,
                       pf.stl_per100_shrunk, pf.blk_per100_shrunk, pf.ts_pct, pf.usg_pct,
                       pf.three_rate, pf.pie, pf.net_rating, p.player_name, p.position
                FROM player_features pf
                JOIN players p ON p.player_id = pf.player_id
                WHERE pf.player_id = :pid AND pf.saison = :saison
                LIMIT 1
            """),
            {"pid": player_id, "saison": saison},
        ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Profil introuvable pour player_id={player_id} ({saison})")
    return dict(row)


@app.post("/copilot/ask", tags=["Copilote"])
def api_copilot_ask(payload: CopilotAskRequest):
    from Composant6 import run_copilot

    resp = run_copilot(
        query=payload.query,
        user_team=payload.user_team,
        saison=payload.saison,
        thread_id=payload.thread_id,
    )
    return resp.model_dump()
