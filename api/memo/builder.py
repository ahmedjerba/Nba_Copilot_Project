"""
api / memo / builder.py
Construit le dictionnaire typé MemoFacts à partir d'un scénario évalué.
Source unique de salaires, deltas, contexte CBA et traçabilité.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from Composant4.cba_loader import load_cba_rules
from Composant4.ruleees import compute_max_receivable
from Composant4.schemas import TeamPayroll

_LIMIT_LABELS_FR = {
    "trade_exceptions_tpe": "Trade Exceptions (TPE) non modélisées",
    "sign_and_trade_hard_cap": "Restrictions et hard cap Sign-and-Trade non modélisés",
    "stepien_rule_future_picks": "Règle Stepien sur les futurs tours de draft non modélisée",
    "draft_picks_protections_valuation": "Protections et valorisation des tours de draft non modélisées",
    "mle_and_bi_annual_assumed_unused": "MLE et Bi-Annual supposées non utilisées",
    "cpsat_pool_limited_to_top_50_salaries": "Pool CP-SAT limité aux 50 plus gros salaires de la ligue",
}


class PlayerFact(BaseModel):
    player_id: int
    player_name: str
    salary: int
    salary_source: str  # "fixture" | "db" | "override"
    valeur_dollars: int = 0
    p10_dollars: int = 0
    p90_dollars: int = 0
    surplus: int = 0


class TeamContextFact(BaseModel):
    team_name: str
    verdict: str
    cba_rule: str
    cap_before: int = 0
    cap_after: int = 0
    salary_out: int = 0
    salary_in: int = 0
    delta_salary: int = 0
    value_out: int = 0
    value_in: int = 0
    delta_value: int = 0
    surplus_out: int = 0
    surplus_in: int = 0
    delta_surplus: int = 0
    p10_sum_in: int = 0
    p90_sum_in: int = 0
    distance_to_tax_after: str = "non applicable"
    distance_to_apron1_after: str = "non applicable"
    distance_to_apron2_after: str = "non applicable"
    matching_margin: str = "non applicable"


class MemoFacts(BaseModel):
    scenario_id: int
    scenario_name: str
    saison: str
    overall_verdict: str
    team_a: TeamContextFact
    team_b: TeamContextFact
    players_a: list[PlayerFact] = Field(default_factory=list)
    players_b: list[PlayerFact] = Field(default_factory=list)
    picks_out: list[str] = Field(default_factory=list)
    picks_in: list[str] = Field(default_factory=list)
    risk_status: str = "non évalué"
    risks: list[dict[str, Any]] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limits_fr: list[str] = Field(default_factory=list)
    generated_at: str = ""
    data_season_label: str = ""
    state_source_label: str = ""
    cba_yaml_file: str = ""
    git_hash: str = "unknown"
    notes: Optional[str] = None
    raw_numbers: list[float] = Field(default_factory=list)


def _get_git_hash() -> str:
    try:
        h = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return f"{h}+modifié" if dirty else h
    except Exception:
        return "unknown"


def _fmt_dist(threshold: int | None, cap_val: int, label: str = "") -> str:
    if threshold is None:
        return "non applicable"
    diff = int(threshold) - cap_val
    m_val = abs(diff) / 1_000_000.0
    if diff >= 0:
        return f"en dessous de {label} de {m_val:.2f} M$ ({diff:,} $)"
    return f"au-dessus de {label} de {m_val:.2f} M$ ({diff:,} $)"


def build_facts(scenario: dict[str, Any], is_cpsat: bool = False) -> MemoFacts:
    ev = scenario.get("last_evaluation") or {}
    saison = str(scenario.get("saison", "2025-26"))
    state_src = str(ev.get("state_source", "db_snapshot"))
    payload = scenario.get("payload") or {}
    overrides = {int(k): int(v) for k, v in payload.get("salary_overrides", {}).items()}

    def _sal_src(pid: int) -> str:
        if state_src == "fixture":
            return "fixture"
        if pid in overrides:
            return "override"
        return "db"

    ta = ev.get("team_a") or {}
    tb = ev.get("team_b") or {}
    pa_raw = ta.get("players_out") or []
    pb_raw = tb.get("players_out") or []

    def _to_pf(p: dict[str, Any]) -> PlayerFact:
        pid = int(p.get("player_id", 0))
        sal = int(p.get("cap_hit", 0))
        val = int(p.get("valeur_dollars") or 0)
        return PlayerFact(
            player_id=pid,
            player_name=str(p.get("player_name", "")),
            salary=sal,
            salary_source=_sal_src(pid),
            valeur_dollars=val,
            p10_dollars=int(p.get("p10_dollars") or 0),
            p90_dollars=int(p.get("p90_dollars") or 0),
            surplus=val - sal,
        )

    players_a = [_to_pf(p) for p in pa_raw]
    players_b = [_to_pf(p) for p in pb_raw]

    sal_out_a = sum(p.salary for p in players_a)
    sal_out_b = sum(p.salary for p in players_b)
    val_out_a = sum(p.valeur_dollars for p in players_a)
    val_out_b = sum(p.valeur_dollars for p in players_b)
    sur_out_a = sum(p.surplus for p in players_a)
    sur_out_b = sum(p.surplus for p in players_b)

    cap_bef_a = int(ta.get("cap_before", 0))
    cap_aft_a = cap_bef_a - sal_out_a + sal_out_b if cap_bef_a else int(ta.get("cap_after", 0))
    cap_bef_b = int(tb.get("cap_before", 0))
    cap_aft_b = cap_bef_b - sal_out_b + sal_out_a if cap_bef_b else int(tb.get("cap_after", 0))

    try:
        rules = load_cba_rules(saison)
        thr = rules["thresholds"]
        cba_yaml_file = f"cba_{saison}.yaml"
    except FileNotFoundError:
        rules = None
        thr = {}
        cba_yaml_file = "non disponible"

    def _matching_margin(tid: int, tname: str, cap_bef: int, sal_out: int, sal_in: int) -> str:
        if not rules or cap_bef == 0:
            return "non applicable"
        st_obj = TeamPayroll(
            team_id=tid or 1,
            team_name=tname,
            saison=saison,
            total_cap_hit=cap_bef,
            total_base_salary=cap_bef,
            nb_joueurs=14,
        )
        max_rec, _ = compute_max_receivable(st_obj, sal_out, rules)
        if max_rec is None:
            return "non vérifié"
        return f"{max_rec - sal_in:,} $ (plafond {max_rec:,} $)"

    team_a_ctx = TeamContextFact(
        team_name=str(ta.get("team_name", f"Team {scenario.get('team_id', '')}")),
        verdict=str(ta.get("verdict", ev.get("overall_verdict", "NON_VERIFIE"))),
        cba_rule=str(ta.get("cba_rule", ev.get("cba_rule", "Non vérifié"))),
        cap_before=cap_bef_a,
        cap_after=cap_aft_a,
        salary_out=sal_out_a,
        salary_in=sal_out_b,
        delta_salary=sal_out_b - sal_out_a,
        value_out=val_out_a,
        value_in=val_out_b,
        delta_value=val_out_b - val_out_a,
        surplus_out=sur_out_a,
        surplus_in=sur_out_b,
        delta_surplus=sur_out_b - sur_out_a,
        p10_sum_in=sum(p.p10_dollars for p in players_b),
        p90_sum_in=sum(p.p90_dollars for p in players_b),
        distance_to_tax_after=_fmt_dist(thr.get("luxury_tax"), cap_aft_a),
        distance_to_apron1_after=_fmt_dist(thr.get("first_apron"), cap_aft_a),
        distance_to_apron2_after=_fmt_dist(thr.get("second_apron"), cap_aft_a),
        matching_margin=_matching_margin(int(ta.get("team_id", 0)), str(ta.get("team_name", "A")), cap_bef_a, sal_out_a, sal_out_b),
    )

    team_b_ctx = TeamContextFact(
        team_name=str(tb.get("team_name", "Partenaire")),
        verdict=str(tb.get("verdict", "NON_VERIFIE")),
        cba_rule=str(tb.get("cba_rule", "Non vérifié")),
        cap_before=cap_bef_b,
        cap_after=cap_aft_b,
        salary_out=sal_out_b,
        salary_in=sal_out_a,
        delta_salary=sal_out_a - sal_out_b,
        value_out=val_out_b,
        value_in=val_out_a,
        delta_value=val_out_a - val_out_b,
        surplus_out=sur_out_b,
        surplus_in=sur_out_a,
        delta_surplus=sur_out_a - sur_out_b,
        p10_sum_in=sum(p.p10_dollars for p in players_a),
        p90_sum_in=sum(p.p90_dollars for p in players_a),
        distance_to_tax_after=_fmt_dist(thr.get("luxury_tax"), cap_aft_b),
        distance_to_apron1_after=_fmt_dist(thr.get("first_apron"), cap_aft_b),
        distance_to_apron2_after=_fmt_dist(thr.get("second_apron"), cap_aft_b),
        matching_margin=_matching_margin(int(tb.get("team_id", 0)), str(tb.get("team_name", "B")), cap_bef_b, sal_out_b, sal_out_a),
    )

    raw_limits = list(ev.get("rules_not_modeled") or [])
    if not is_cpsat:
        raw_limits = [k for k in raw_limits if k != "cpsat_pool_limited_to_top_50_salaries"]
    limits_fr = list(dict.fromkeys(_LIMIT_LABELS_FR.get(k, k) for k in raw_limits))

    src_label_map = {
        "fixture": "fixture non vérifiée",
        "user_provided": "fourni par l'utilisateur",
        "db_snapshot": "db_snapshot",
    }

    facts = MemoFacts(
        scenario_id=int(scenario.get("id", 0)),
        scenario_name=str(scenario.get("name", "Scénario")),
        saison=saison,
        overall_verdict=str(ev.get("overall_verdict", "NON_VERIFIE")),
        team_a=team_a_ctx,
        team_b=team_b_ctx,
        players_a=players_a,
        players_b=players_b,
        picks_out=[str(x) for x in (ev.get("picks_out") or payload.get("picks_out") or [])],
        picks_in=[str(x) for x in (ev.get("picks_in") or payload.get("picks_in") or [])],
        risk_status=str(ev.get("risk_status", "non évalué (saison historique)")),
        risks=list(ev.get("risks") or []),
        assumptions=list(dict.fromkeys(ev.get("assumptions") or [])),
        limits_fr=limits_fr,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        data_season_label=f"saison {saison} (instantané)",
        state_source_label=src_label_map.get(state_src, state_src),
        cba_yaml_file=cba_yaml_file,
        git_hash=_get_git_hash(),
        notes=scenario.get("notes"),
    )

    facts.raw_numbers = [
        float(sal_out_a), float(sal_out_b),
        float(cap_bef_a), float(cap_aft_a),
        float(cap_bef_b), float(cap_aft_b),
        float(val_out_a), float(val_out_b),
        float(sur_out_a), float(sur_out_b),
        float(team_a_ctx.delta_salary), float(team_a_ctx.delta_value), float(team_a_ctx.delta_surplus),
        float(team_a_ctx.p10_sum_in), float(team_a_ctx.p90_sum_in),
        float(team_b_ctx.p10_sum_in), float(team_b_ctx.p90_sum_in),
    ]
    return facts
