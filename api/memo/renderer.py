"""
api / memo / renderer.py
Rendu déterministe du mémo Front-Office + recommandation par gabarit + résumé LLM optionnel.
"""

from __future__ import annotations

import re
from typing import Callable, Optional

from Composant6.auditor import audit_response
from Composant6.state import ToolExecutionRecord
from api.memo.builder import MemoFacts

_PLACEHOLDER_RE = re.compile(r"\[\[fact:([a-zA-Z0-9_]+)\]\]")
_LITERAL_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:[.,]\d+)?")


def verdict_label(code: str) -> str:
    if code == "OK":
        return "Légal selon les règles modélisées"
    if code == "NON":
        return "Illégal"
    return "Non vérifié"


def _build_deterministic_recommendation(facts: MemoFacts) -> str:
    if facts.overall_verdict == "NON_VERIFIE":
        return "Recommandation non disponible : scénario NON_VERIFIE (équipes ou données non vérifiées)."

    ta = facts.team_a
    width = ta.p90_sum_in - ta.p10_sum_in
    v_str = verdict_label(facts.overall_verdict)

    if width > 0 and abs(ta.delta_surplus) < width:
        sig_txt = "l'écart n'est pas significatif au regard de l'incertitude du modèle"
    elif ta.delta_surplus > 0:
        sig_txt = f"gain de surplus net estimé de {ta.delta_surplus:,} $ (avantageux)"
    elif ta.delta_surplus < 0:
        sig_txt = f"perte de surplus net estimée de {ta.delta_surplus:,} $"
    else:
        sig_txt = "surplus net neutre"

    top_limits = "; ".join(facts.limits_fr[:2]) if facts.limits_fr else "aucune limite majeure"
    return (
        f"Verdict : {v_str}. Pour {ta.team_name} : Δ salaire = {ta.delta_salary:+,} $, "
        f"Δ valeur = {ta.delta_value:+,} $, Δ surplus = {ta.delta_surplus:+,} $ "
        f"({sig_txt}). Limites principales : {top_limits}."
    )


def render_deterministic_memo(facts: MemoFacts, summary_text: Optional[str] = None) -> str:
    """Génère le mémo structuré 100 % déterministe à partir de MemoFacts."""
    ta, tb = facts.team_a, facts.team_b
    reco_text = summary_text if summary_text else _build_deterministic_recommendation(facts)

    pa_lines = "\n".join(
        f"  - {p.player_name} : salaire={p.salary:,} $ ({p.salary_source}), valeur={p.valeur_dollars:,} $, surplus={p.surplus:+,} $"
        for p in facts.players_a
    ) or "  - Aucun joueur"
    pb_lines = "\n".join(
        f"  - {p.player_name} : salaire={p.salary:,} $ ({p.salary_source}), valeur={p.valeur_dollars:,} $, surplus={p.surplus:+,} $"
        for p in facts.players_b
    ) or "  - Aucun joueur"

    picks_txt = ""
    if facts.picks_out or facts.picks_in:
        picks_txt = (
            f"\nPicks (non évalués par le modèle) :\n"
            f"  - Envoyés : {', '.join(facts.picks_out) or 'Aucun'}\n"
            f"  - Reçus : {', '.join(facts.picks_in) or 'Aucun'}"
        )

    risks_lines = (
        "\n".join(f"- [{r.get('flag_type', 'news')}] {r.get('player_name', '')}: {r.get('description', '')} ({r.get('source_url', '')})" for r in facts.risks)
        if facts.risks
        else f"- Statut : {facts.risk_status}"
    )
    open_questions: list[str] = []
    if facts.picks_out:
        open_questions.append(
            f"{ta.team_name} envoie des tours non évalués : son avantage apparent est surestimé."
        )
    if facts.picks_in:
        open_questions.append(
            f"{tb.team_name} envoie des tours non évalués : son avantage apparent est surestimé."
        )
    if "non vérifiée" in facts.state_source_label:
        open_questions.append("État salarial des équipes issu d'une fixture non vérifiée.")
    if facts.saison != "2025-26":
        open_questions.append("Valeurs marchandes historiques non datées du jour exact du trade.")
    for p in facts.players_a + facts.players_b:
        if p.salary >= 38_000_000:
            open_questions.append(f"{p.player_name} proche du salaire maximum : plafond de marché applicable.")
    oq_lines = "\n".join(f"- {q}" for q in open_questions) if open_questions else "- Aucune question ouverte majeure."

    # Sensibilité Δ surplus par joueur
    dep_notes: list[str] = []
    for p in facts.players_a:
        if ta.delta_surplus != 0 and ((ta.delta_surplus > 0 and (ta.delta_surplus + p.surplus) <= 0) or (ta.delta_surplus < 0 and (ta.delta_surplus + p.surplus) >= 0)):
            dep_notes.append(f"Résultat dépendant de {p.player_name}")
    for p in facts.players_b:
        if ta.delta_surplus != 0 and ((ta.delta_surplus > 0 and (ta.delta_surplus - p.surplus) <= 0) or (ta.delta_surplus < 0 and (ta.delta_surplus - p.surplus) >= 0)):
            dep_notes.append(f"Résultat dépendant de {p.player_name}")
    dep_txt = (" | " + ", ".join(dep_notes)) if dep_notes else ""

    # Nettoyer les termes internes des hypothèses
    clean_assumptions = [
        a.replace(" (Composant 3)", "").replace(" (mle_used=False, bi_annual_used=False)", "")
        for a in facts.assumptions
    ]
    assumptions_lines = "\n".join(f"- {a}" for a in dict.fromkeys(clean_assumptions)) or "- Aucune."
    limits_lines = "\n".join(f"- {l}" for l in facts.limits_fr) or "- Aucune."

    return f"""MEMO FRONT-OFFICE NBA — {facts.scenario_name}

1. RECOMMANDATION ET CONTEXTE
Verdict global : {verdict_label(facts.overall_verdict)} ({facts.overall_verdict})
Recommandation : {reco_text}
Notes GM : {facts.notes or 'Aucune'}

2. TRANSACTION
{ta.team_name} envoie (Total : {ta.salary_out:,} $) :
{pa_lines}
{tb.team_name} envoie (Total : {tb.salary_out:,} $) :
{pb_lines}{picks_txt}

3. LÉGALITÉ CBA
- {ta.team_name} : {verdict_label(ta.verdict)} ({ta.verdict}) | Règle : {ta.cba_rule}
- {tb.team_name} : {verdict_label(tb.verdict)} ({tb.verdict}) | Règle : {tb.cba_rule}

4. CONTEXTE FINANCIER
- {ta.team_name} : Cap avant = {ta.cap_before:,} $ | Cap après = {ta.cap_after:,} $ | Dist. Tax = {ta.distance_to_tax_after} | Dist. 1er Apron = {ta.distance_to_apron1_after} | Dist. 2e Apron = {ta.distance_to_apron2_after} | Marge matching = {ta.matching_margin}
- {tb.team_name} : Cap avant = {tb.cap_before:,} $ | Cap après = {tb.cap_after:,} $ | Dist. Tax = {tb.distance_to_tax_after} | Dist. 1er Apron = {tb.distance_to_apron1_after} | Dist. 2e Apron = {tb.distance_to_apron2_after} | Marge matching = {tb.matching_margin}

5. DELTAS, VALEUR ET INCERTITUDE (facteurs globaux du modèle){dep_txt}
- {ta.team_name} : Salaire (env/reçu/Δ) = {ta.salary_out:,} $ / {ta.salary_in:,} $ / {ta.delta_salary:+,} $ | Valeur (env/reçu/Δ) = {ta.value_out:,} $ / {ta.value_in:,} $ / {ta.delta_value:+,} $ | Surplus (env/reçu/Δ) = {ta.surplus_out:,} $ / {ta.surplus_in:,} $ / {ta.delta_surplus:+,} $
- Intervalle conservateur reçu {ta.team_name} (hypothèse de corrélation parfaite) : [{ta.p10_sum_in:,} $ - {ta.p90_sum_in:,} $]
- {tb.team_name} : Salaire (env/reçu/Δ) = {tb.salary_out:,} $ / {tb.salary_in:,} $ / {tb.delta_salary:+,} $ | Valeur (env/reçu/Δ) = {tb.value_out:,} $ / {tb.value_in:,} $ / {tb.delta_value:+,} $ | Surplus (env/reçu/Δ) = {tb.surplus_out:,} $ / {tb.surplus_in:,} $ / {tb.delta_surplus:+,} $
- Intervalle conservateur reçu {tb.team_name} (hypothèse de corrélation parfaite) : [{tb.p10_sum_in:,} $ - {tb.p90_sum_in:,} $]

6. SIGNAUX DE RISQUE
{risks_lines}

7. QUESTIONS OUVERTES
{oq_lines}

8. HYPOTHÈSES ET RÈGLES NON MODÉLISÉES
Hypothèses :
{assumptions_lines}
Règles non modélisées :
{limits_lines}

9. TRAÇABILITÉ
- Mémo généré le : {facts.generated_at}
- Rosters et contrats arrêtés au : 2026-04-01 (saison 2025-26 terminée — mode bac à sable)
- Données : {facts.data_season_label}
- État des équipes : {facts.state_source_label}
- Fichier CBA YAML : {facts.cba_yaml_file}
- Hash git : {facts.git_hash}
"""


def render_llm_summary(
    facts: MemoFacts,
    llm_fn: Optional[Callable[[str], str]] = None,
) -> tuple[str, bool]:
    if llm_fn is None:
        return "résumé automatique indisponible", False

    fact_map = {
        "overall_verdict": verdict_label(facts.overall_verdict),
        "team_a_name": facts.team_a.team_name,
        "team_b_name": facts.team_b.team_name,
        "salary_out_a": f"{facts.team_a.salary_out:,} $",
        "salary_out_b": f"{facts.team_b.salary_out:,} $",
        "delta_salary_a": f"{facts.team_a.delta_salary:+,} $",
        "delta_value_a": f"{facts.team_a.delta_value:+,} $",
        "cba_rule_a": facts.team_a.cba_rule,
    }
    prompt = (
        "Rédige un résumé exécutif en 2 phrases sans AUCUN chiffre littéral. "
        f"Utilise uniquement les emplacements [[fact:cle]] parmi : {list(fact_map.keys())}."
    )

    ledger = [
        ToolExecutionRecord(
            tool_name="memo_facts",
            arguments={},
            raw_output={"numbers": facts.raw_numbers},
            summary_for_llm="",
            success=True,
            duration_ms=0.0,
            timestamp=facts.generated_at,
        )
    ]

    for _ in range(2):
        raw_out = llm_fn(prompt)
        stripped = _PLACEHOLDER_RE.sub("", raw_out)
        if _LITERAL_NUM_RE.search(stripped):
            continue

        substituted = _PLACEHOLDER_RE.sub(
            lambda m: fact_map.get(m.group(1), m.group(0)),
            raw_out,
        )
        audit_res = audit_response(substituted, ledger)
        if audit_res.passed:
            return substituted, True

    return "résumé automatique indisponible", False
