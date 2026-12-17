"""
api / schemas.py
Réutilisation des schémas Pydantic existants (C1-C5) + schémas Scenario et ScenarioEvaluation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from Composant4.cba_service import CheckMoveOutput


class ValidationErrorItem(BaseModel):
    code: str = "OWNERSHIP_MISMATCH"
    player: str
    declared: str
    actual: str


class MoveCheckResponse(BaseModel):
    """Réponse enrichie pour POST /moves/check avec verdict CBA et règles non modélisées."""

    verdict: Literal["OK", "NON", "NON_VERIFIE"]
    cba_rule: Optional[str] = None
    rules_not_modeled: list[str] = Field(default_factory=list)
    validation_errors: list[ValidationErrorItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_as_of: Optional[str] = None
    generated_at: Optional[str] = None
    details: CheckMoveOutput


class TradeTargetRequest(BaseModel):
    team: str | int = Field(..., description="Code équipe (ex: 'DEN'), nom ('Nuggets') ou team_id")
    target_player_id: int = Field(..., gt=0)
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    n_solutions: int = Field(default=3, ge=1, le=10)


class ScenarioCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    team_id: int = Field(..., gt=0)
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    move_type: str = Field(default="trade", pattern=r"^(trade|sign|waive|extend)$")
    payload: dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None


class ScenarioUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    saison: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    move_type: Optional[str] = Field(default=None, pattern=r"^(trade|sign|waive|extend)$")
    payload: Optional[dict[str, Any]] = None
    notes: Optional[str] = None


class Scenario(BaseModel):
    id: int
    name: str
    team_id: int
    saison: str
    move_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None
    last_evaluation: Optional[dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


class ScenarioEvaluation(BaseModel):
    scenario_id: int
    verdict: Literal["OK", "NON", "NON_VERIFIE"]
    cba_rule: Optional[str] = None
    rules_not_modeled: list[str] = Field(default_factory=list)
    cap_hit_after: Optional[int] = None
    cap_space_after: Optional[int] = None
    value_delta: Optional[int] = None
    value_signal: Optional[str] = None
    details: Optional[CheckMoveOutput] = None


class ExpiringContractItem(BaseModel):
    player_id: int
    player_name: str
    cap_hit: int
    years_remaining: int


class SeasonCapProjection(BaseModel):
    saison: str
    total_cap_hit: int
    salary_cap: int
    cap_space: int
    luxury_tax_threshold: int
    distance_to_tax: int
    first_apron_threshold: Optional[int] = None
    distance_to_first_apron: Optional[int] = None
    second_apron_threshold: Optional[int] = None
    distance_to_second_apron: Optional[int] = None
    expiring_contracts: list[ExpiringContractItem] = Field(default_factory=list)


class CapProjectionResponse(BaseModel):
    team_id: int
    team_name: str
    abbreviation: str
    projections: list[SeasonCapProjection] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    data_as_of: str
    generated_at: Optional[str] = None


class TeamStateOverride(BaseModel):
    total_cap_hit: int = Field(..., ge=0)
    total_base_salary: int = Field(..., ge=0)
    nb_joueurs: int = Field(..., ge=0, le=20)


class TradeEvaluateRequest(BaseModel):
    team_a: str | int
    team_b: str | int
    players_a: list[int] = Field(default_factory=list, description="player_id sortants de team_a")
    players_b: list[int] = Field(default_factory=list, description="player_id sortants de team_b")
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    team_state_a: Optional[TeamStateOverride] = None
    team_state_b: Optional[TeamStateOverride] = None
    salary_overrides: dict[int, int] = Field(default_factory=dict)
    state_source: Literal["db_snapshot", "user_provided", "fixture"] = "db_snapshot"


class TradePlayerValuation(BaseModel):
    player_id: int
    player_name: str
    cap_hit: int
    valeur_dollars: Optional[int] = None
    p10_dollars: Optional[int] = None
    p90_dollars: Optional[int] = None
    surplus: Optional[int] = None
    signal: Optional[str] = None


class TradeSideSummary(BaseModel):
    team_id: int
    team_name: str
    verdict: Literal["OK", "NON", "NON_VERIFIE"]
    cba_rule: Optional[str] = None
    players_out: list[TradePlayerValuation] = Field(default_factory=list)
    total_salary_out: int
    total_value_out: int
    total_surplus_out: int
    cap_before: int
    cap_after: int
    cap_space_before: int
    cap_space_after: int


class TradeEvaluateResponse(BaseModel):
    saison: str
    overall_verdict: Literal["OK", "NON", "NON_VERIFIE"]
    state_source: Literal["db_snapshot", "user_provided", "fixture"] = "db_snapshot"
    team_a: TradeSideSummary
    team_b: TradeSideSummary
    validation_errors: list[ValidationErrorItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    rules_not_modeled: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    data_as_of: str
    generated_at: Optional[str] = None


class TradeFixRequest(BaseModel):
    team_a: str | int
    team_b: str | int
    players_a: list[int] = Field(default_factory=list)
    players_b: list[int] = Field(default_factory=list)
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    n_solutions: int = Field(default=3, ge=1, le=3)


class TradeFixAlternative(BaseModel):
    description: str
    players_out: list[str]
    players_in: list[str]
    salary_out: int
    salary_in: int
    value_delta: int
    verdict_team_a: Literal["OK", "NON", "NON_VERIFIE"]
    verdict_team_b: Literal["OK", "NON", "NON_VERIFIE"]
    legal_both: bool = False


class TradeFixResponse(BaseModel):
    saison: str
    verdict: Literal["OK", "NON", "NON_VERIFIE"] = "OK"
    cba_rule: Optional[str] = None
    validation_errors: list[ValidationErrorItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    message: Optional[str] = None
    alternatives: list[TradeFixAlternative] = Field(default_factory=list)
    rules_not_modeled: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    data_as_of: str
    generated_at: Optional[str] = None


class ScenarioCompareItem(BaseModel):
    scenario_id: int
    name: str
    saison: str
    verdict_team_a: str
    verdict_team_b: str
    cba_rule_a: str
    cba_rule_b: str
    cap_before_a: Optional[int] = None
    cap_after_a: Optional[int] = None
    distance_to_tax: Optional[int] = None
    distance_to_first_apron: Optional[int] = None
    distance_to_second_apron: Optional[int] = None
    net_surplus_a: Optional[int] = None
    conservative_p10_sum: Optional[int] = None
    conservative_p90_sum: Optional[int] = None
    conservative_interval_label: str = "intervalle conservateur : hypothèse de corrélation parfaite"
    contract_years_committed: int = 0
    risk_count: int = 0


class ScenarioCompareResponse(BaseModel):
    scenarios: list[ScenarioCompareItem] = Field(default_factory=list)
    data_as_of: str


class CopilotAskRequest(BaseModel):
    query: str = Field(..., min_length=1)
    user_team: Optional[str] = None
    saison: str = Field(default="2025-26", pattern=r"^\d{4}-\d{2}$")
    thread_id: str = "streamlit-ui"
