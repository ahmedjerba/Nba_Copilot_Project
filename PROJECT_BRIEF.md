# PROJECT_BRIEF — NBA Front-Office Copilot (`nba_copilot`)

---

## 1. VUE D'ENSEMBLE

- **Objectif** : Fournir à un General Manager (GM) ou analyste Front-Office NBA un copilote décisionnel capable d'évaluer la juste valeur marchande d'un joueur (et son surplus contractuel), de vérifier la légalité salariale d'un mouvement sous les règles du Collective Bargaining Agreement (CBA 2023-2029), d'optimiser des packages de trade sous contraintes, d'identifier des comparables statistiques et d'agréger des signaux de risque récents (blessures, rumeurs).
- **État actuel** : **MVP fonctionnel en local** (données 2021-22 à 2025-26 ingérées en PostgreSQL, modèles ML entraînés et sérialisés, moteur CBA CP-SAT opérationnel, graphe LangGraph fonctionnel avec Groq/Mock, et deux interfaces Streamlit locales).
- **Ce qui marche de bout en bout aujourd'hui** :
  - L'ingestion PostgreSQL (`Composant1`) et le calcul de features (`Composant2`).
  - L'évaluation salariale `get_player_value` (`Composant3`), la vérification/optimisation CBA `is_legal` / `propose_moves` (`Composant4`), et la recherche de comparables `find` (`Composant5`).
  - L'exécution directe des outils sans LLM via `Composant7/app_tools.py` et l'orchestration LangGraph via `Composant6.run_copilot` / `Composant7/app_agent.py` (avec limites de fiabilité sur le *tool calling* et l'audit avec les modèles Groq gratuits).

---

## 2. ARCHITECTURE

```text
[NBA API + Spotrac HTML]
          │
          ▼
   Composant 1 (Ingestion) ──► PostgreSQL (nba_copilot : players, player_stats, contracts, team_payrolls, risk_flags)
          │
          ▼
   Composant 2 (Features)  ──► player_features (feature_version='v1.0', shrinkage bayésien)
          │
          ├──────────────────────────┬──────────────────────────┐
          ▼                          ▼                          ▼
   Composant 3                Composant 4                Composant 5
   (Valorisation)             (Moteur CBA)               (Comparables & Rôles)
   BetaValuationModel         ruleees.py + OR-Tools      UMAP + HDBSCAN + Cosinus 14D
          │                          │                          │
          └──────────────────────────┴──────────────────────────┘
                                     │
                                     ▼
   Composant 6 (Agent LangGraph : planner → tools → synthesizer → auditor)
                                     │
                                     ▼
   Composant 7 (Interfaces Streamlit : app_agent.py [LLM] & app_tools.py [Direct])
```

| Composant | Rôle | Entrées / Sorties | Fichiers clés | Technos | Dépendances | État |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Composant1** | Ingestion stats/contrats & recherche joueurs | CSV/API/HTML → PostgreSQL ; `SearchPlayersRequest` → `SearchPlayersResponse` | `Ingestion/init.sql`, `Ingestion/script.py`, `script3.py`, `player_search.py` | `nba_api`, `BeautifulSoup`, `psycopg2`, `sqlalchemy`, `pydantic` | Aucune | **Fonctionnel** (scripts `merge_contracts.py` et `merge_stats.py` sont des placeholders) |
| **Composant2** | Calcul des features statistiques shrinkées | `player_stats` + `players` → `player_features` | `Script_features.py`, `config_features.yaml`, `config_postes.yaml` | `pandas`, `numpy`, `pyyaml`, `psycopg2` | C1 (`player_stats`, `players`) | **Partiel** (`config_postes.yaml` non branché) |
| **Composant3** | Valorisation salariale & surplus value | `(player_id, saison)` → `PlayerValueResponse` | `valuation_service.py`, `schemas.py`, `Valorisation/model.py`, `Valorisation/feature_engineering.py` | `statsmodels`, `scikit-learn`, `pandas`, `pydantic` | C1, C2 (`player_features`) | **Fonctionnel** (SHAP absent en prod) |
| **Composant4** | Vérification & optimisation CBA | `ProposeMovesInput` / `CheckMoveInput` → `MoveResult` / `EngineResult` | `ruleees.py`, `optimizer.py`, `engine.py`, `cba_service.py`, `schemas.py`, `rules/cba_*.yaml` | `ortools` (CP-SAT), `pydantic`, `pyyaml`, `sqlalchemy` | C1 (`contracts`, `team_payrolls`), C3 (`get_bulk_valuations`) | **Fonctionnel** (`test_composant4.py` présent) |
| **Composant5** | Clustering de rôles & comparables | `ComparableRequest` → `ComparableResponse` | `role_engine.py`, `similarity.py`, `comparable_service.py`, `validator.py` | `scikit-learn`, `umap-learn`, `hdbscan`, `sqlalchemy` | C2 (`player_features`) | **Fonctionnel** (`trajectory.py` et `embedder.py` vides ; `umap` bloqué sous NumPy 2.5) |
| **Composant6** | Agent copilote LangGraph anti-hallucination | `(query, user_team, saison, thread_id)` → `CopilotResponse` | `graph.py`, `tools.py`, `auditor.py`, `prompts.py`, `risk_search.py`, `state.py`, `eval_suite.py` | `langgraph`, `langchain-core`, `langchain-groq`, `duckduckgo-search` | C1, C3, C4, C5 | **Partiel** (`3/5` sur `eval_suite.py` avec Groq) |
| **Composant7** | Interfaces Streamlit de test (avec/sans LLM) | UI Web locale → `run_copilot` ou services C1–C5 | `app_agent.py`, `app_tools.py` | `streamlit` | C1, C3, C4, C5, C6 | **Fonctionnel** (prototype local) |
| **models / docs** | Anciens artefacts et documentation d'audit | `.pkl`, `.json`, `.md` | `docs/AUDIT_ET_PLAN_REMEDIATION.md`, `docs/spike-decision.md` | — | — | `spike-decision.md` vide (`0` octet) |

---

## 3. DONNÉES

- **Sources** :
  - **NBA API** (`nba_api`) : `LeagueDashPlayerStats` (Per100, PerGame, Advanced) et `CommonPlayerInfo`.
  - **Spotrac** (scraping HTML) : salaires (`base_salary`, `cap_hit`), durée (`contract_length`), valeur totale (`contract_value`).
- **Période couverte et volume** :
  - 5 saisons NBA : `2021-22`, `2022-23`, `2023-24`, `2024-25`, `2025-26`.
  - `Composant1/data/raw/nba_api_complet.csv` : **2 867 lignes × 52 colonnes** (`0,73 MB`).
  - `Composant1/data/raw/spotrac_raw.csv` : **4 557 lignes × 8 colonnes**.
  - `Composant1/data/final/player_stats_contracts.csv` : **2 876 lignes × 85 colonnes** (`1,17 MB`).
  - `Composant1/data/raw/player_id_map.csv` : **772 joueurs mappés**.
- **Pipeline de nettoyage et feature engineering** :
  - Résolution d'identité (`Composant1/scripts/merge/resolve_identity.py`) : normalisation Unicode NFD sans accents, suppression des suffixes (`jr/sr/ii/iii/iv`), match exact + 18 corrections manuelles.
  - Shrinkage bayésien empirique continu (`Composant2/Script_features.py`, `config_features.yaml`) : `(poss * stat + k * mu_saison) / (poss + k)` avec `k ∈ [450, 1000]` sur 17 stats `*_per100`, calcul de `age_at_date`, `peak_distance`, `saisons_experience`, `three_rate`, `free_throw_rate`, `assist_rate`, `turnover_rate`, `trend_pts`, `trend_pie`.
  - Feature engineering valorisation (`Composant3/Valorisation/feature_engineering.py`) : **45 features numériques + 1 catégorielle (`position`)** incluant rareté par poste, interactions et polyvalence.
- **Stockage** :
  - **PostgreSQL 16** (`Composant1/Ingestion/docker-compose.yml`, base `nba_copilot`, port `5432`) : tables `teams`, `players`, `player_id_map`, `player_stats`, `contracts`, `team_payrolls`, `player_features`, `player_archetypes`, `risk_flags`, `watchlist_entries`, `alerts`.
  - Fichiers plats CSV dans `Composant1/data/` et caches JSON/HTML dans `Composant1/cache/` (NBA API, Spotrac, Basketball-Reference, HoopsHype).
- **Problèmes connus** :
  - **Absence de paramètre `as_of_date`** dans `Script_features.py` : recalcul batch sur toutes les saisons.
  - **Écart YAML / SQL** : 6 métriques de `config_features.yaml` (`ast_to`, `ast_ratio`, `tm_tov_pct`, `fgm_adv`, `fga_adv`, `fg_pct_adv`) sont absentes de `player_features`.
  - **Scripts placeholders** : `Composant1/scripts/merge/merge_contracts.py` et `merge_stats.py` ne sont pas implémentés.
  - **Environnement Python 3.13 / NumPy 2.5** : `umap-learn` échoue à l'import (`Numba needs NumPy 2.4 or less. Got NumPy 2.5`), rendant `role_engine.build_and_save_roles()` inutilisable sans downgrade NumPy.

---

## 4. MODÈLES ML

### A. Modèle de valorisation salariale (`BetaValuationModel` — Production)
- **Cible** : `cap_hit_pct = cap_hit / salary_cap` ∈ `(0, 1)`, entraîné sur le segment `"market"` (`0.001 <= cap_hit_pct <= 0.30`).
- **Features** : 45 features numériques (stats shrinkées, rareté par poste, âge, interactions) + `position`.
- **Algorithme** : GLM Binomial avec lien Logit (`statsmodels`) et régularisation L2 (`alpha=0.01`, `L1_wt=0.0`), pondération temporelle (`1.0, 1.5, 2.0, 2.5` sur `2021-22` à `2024-25`).
- **Incertitude & explicabilité** : Bootstrap résiduel (200 tirages, quantiles P10/P90) ; top 5 coefficients globaux du GLM (SHAP non implémenté en prod).
- **Métriques** : `model_market_v2.json` affiche `mae_oos: 3024218` (`3,02 M$`), mais `train_and_evaluate_2025_26.py` y avait enregistré par erreur la MAE du `GradientBoostingRegressor` (bug corrigé dans le script, JSON non régénéré). Les scripts `experimentation.py` citent une référence `GLM actuel(v2) MAE OOS = 4,686,079$`.
- **Sauvegarde** : `Composant3/Valorisation/models/model_market_v2.pkl` (`3,73 MB`), chargé paresseusement via `model_registry.load_model()`.

### B. Modèle historique de performance (`Ridge` sur `target_pie` — Déprécié/Backtest)
- **Cible** : `target_pie` (PIE à `N+1`).
- **Validation** : Walk-forward temporel sur 3 plis (`2022`, `2023`, `2024`).
- **Métriques (`Composant3/models/README.md`)** : Ridge MAE = `0.0143` (2022), `0.0133` (2023), `0.0133` (2024) vs baseline `last_year` (`0.0156` / `0.0154` / `0.0162`) et `mean_reversion` (`0.0154` / `0.0144` / `0.0154`). Baseline `age_curve` cassée (MAE `0.368–0.399`).
- **Sauvegarde** : `models/ridge_pie_final.pkl` et `models/quantile_final.pkl`.

### C. Clustering de rôles & Similarité (`Composant5`)
- **Algorithme** : `RobustScaler` (14 features) → `UMAP(n_components=2, metric="cosine")` → `HDBSCAN(min_cluster_size=40, min_samples=3, eom)` + rattrapage des outliers par soft membership (`>= 0.10`) et centroïdes cosinus 14D. Similarité via `NearestNeighbors(metric="cosine")` en 14D.
- **Sauvegarde** : `Composant5/models/c5_umap.pkl` (`0,64 MB`), `c5_clusterer.pkl`, `c5_role_scaler.pkl`, `c5_cluster_centroids.pkl`, `c5_archetype_names.pkl`.
- **Limites** : `UMAP 2D` introduit de la distorsion avant clustering (~14,7 % d'outliers HDBSCAN bruts sur 2 277 profils dans `results_3d.txt`) ; `umap` ne s'importe pas sous NumPy 2.5.

---

## 5. AGENT / LLM

- **Framework & Providers** : **LangGraph** (`StateGraph` + `MemorySaver`) et `langchain-core`. Routing configurable dans `Composant6/graph.py` (`get_llm(role)`) : `groq` (actif dans `.env` : `openai/gpt-oss-20b` pour `planner`, `openai/gpt-oss-120b` pour `synthesizer`), `openai`, `google`, `anthropic`, ou `MockCopilotLLM`.
- **Prompt système complet (`PLANNER_SYSTEM_PROMPT`, `Composant6/prompts.py`)** :
```text
Tu es l'orchestrateur du Copilote Front-Office NBA.
Saison active : {saison}
Équipe de l'utilisateur (GM) : {user_team}

Règles strictes d'orchestration et de chaînage d'outils :
1. NE JAMAIS deviner un `player_id` : passe toujours par `tool_search_players` en premier.
2. Les outils d'équipe (`tool_get_team_state`, `tool_propose_moves`, `tool_check_move`, `tool_propose_trade_for_target`) acceptent directement l'abréviation (ex: "DEN", "BOS") ou le nom ("Nuggets") dans `team_id` : passe TOUJOURS l'abréviation (ex: "{user_team}") telle quelle, JAMAIS un entier deviné (comme 1 ou 25), et NE JAMAIS demander l'ID numérique à l'utilisateur.
3. Pour vérifier un trade avec `tool_check_move`, si la masse salariale (`total_cap_hit`, `total_base_salary`, `nb_joueurs`) n'est pas fournie dans la requête, appelle d'abord `tool_get_team_state` pour l'équipe active.
4. Lorsqu'on cherche un joueur à recruter ou évaluer, enchaîne systématiquement `tool_search_players` → `tool_get_player_value` → `tool_search_risk_news` sur le ou les meilleurs candidats avant de passer à la synthèse.
5. Règle de clarification : uniquement si `user_team` est `Non spécifiée (None)` ET non mentionnée dans le message pour une action d'équipe (trade, moves), n'appelle AUCUN outil et pose directement une question de clarification claire au GM.
6. Ne fabrique jamais de chiffres : appuie-toi exclusivement sur les sorties des outils exécutés.
```
- **Outils exposés (`Composant6/tools.py`)** :
  1. `tool_search_players` (`query, team, position, max_cap_hit, saison, limit`) → `Composant1.search_players`
  2. `tool_get_player_value` (`player_id, saison`) → `Composant3.get_player_value`
  3. `tool_get_team_state` (`team_id, saison`) → `Composant4.cba_service.tool_get_team_state`
  4. `tool_check_move` (`CheckMoveInput` — 18 champs) → `Composant4.cba_service.tool_check_move`
  5. `tool_propose_moves` (`team_id, saison, top_n, include_trades, include_signs, include_waives`) → `Composant4.cba_service.tool_propose_moves`
  6. `tool_propose_trade_for_target` (`user_team, target_player_id, saison, n_solutions`) → `Composant4.engine.propose_trade_for_target`
  7. `tool_find_comparables` (`player_id, season, mode, k, age_window, role_filter`) → `Composant5.find`
  8. `tool_search_risk_news` (`player_id, player_name, context, ttl_hours`) → `Composant6.risk_search.search_risk_news`
- **Logique de décision & garde-fous** :
  - Boucle `planner → tools → planner` (plafond `step_count >= 8`), puis `synthesizer → auditor`.
  - `auditor.py` vérifie de manière déterministe que tous les nombres (tolérance 1,5 %, conversions `M$`/`k$`/`%`) et toutes les URLs du brouillon proviennent du `tool_ledger` (`audit_retries < 2`).
  - Exemples issus de `eval_suite.py` (run réel Groq) :
    - *Requête 1* : `"Trouve-moi un ailier sous 15 M$ pour 2025-26."` (`DEN`) → appelle `tool_search_players`, `Audit: OK`, `PASS`.
    - *Requête 4* : `"Propose-moi un trade pour améliorer notre équipe."` (`None`) → `needs_clarification=True`, `tools_called=[]`, `PASS`.
    - *Requête 2* : `"Vérifie la légalité CBA d'un trade précis de 20 M$ contre 22 M$"` (`DEN`) → appelle `tool_get_team_state`, `tool_check_move`, mais `Audit: ERR` (nombres formulés hors format détecté par l'auditeur).

---

## 6. ÉVALUATION

- **Tests unitaires (`tests/`)** :
  - `tests/test_stabilization.py` : **3 tests** (`test_search_players_schema_and_call`, `test_get_player_value_schema_and_call`, `test_check_move_trade_with_salary_amounts_and_mini_mle`) → **3/3 PASSED**.
  - `tests/test_auditor.py` : **4 tests** (arrondi légitime, salaire halluciné, URL inventée, ignorance saisons/listes) → **4/4 PASSED**.
- **Tests d'intégration composants** :
  - `Composant4/test_composant4.py` : 12 tests séquentiels (DB, C3, OR-Tools, `is_legal`, `propose_moves`).
  - `Composant5/test_comparable_service.py` : 5 scénarios sur 6 joueurs (`exit code 0`).
  - `Composant1`, `Composant2`, `Composant3` : **aucun test unitaire dédié**.
- **Jeu d'évaluation Agent (`Composant6/eval_suite.py`)** :
  - 5 scénarios exécutés avec Groq (`qwen/qwen3.8-27b` + `openai/gpt-oss-120b`) : **3/5 PASS** (`Audit: 3/5 OK`). Scénarios 1, 4, 5 passent ; Scénario 2 échoue à l'audit ; Scénario 3 omet `tool_find_comparables` et échoue à l'audit.
- **Backtesting sur trades/drafts réels** : **NON FAIT** (seul le backtest `target_pie` dans `Composant3` et `Composant5/validator.py` existe).

---

## 7. INGÉNIERIE

- **Qualité du code** : Schémas Pydantic v2 bien typés dans C3, C4, C5, C6 ; mais présence de scripts procéduraux sans `main()` dans C1 (`script.py`, `script2.py`, `script3.py`) et C2 (`Script_features.py`).
- **Dépendances & Conteneurs** : `requirements.txt` à la racine ; `Composant1/Ingestion/docker-compose.yml` pour PostgreSQL 16. Pas de `pyproject.toml`.
- **Secrets** : Centralisés dans `.env` (gitignoré) et documentés dans `.env.example`. Aucun secret exposé dans le code Python.
- **CI/CD & Logs** : **NON PRÉSENT** (pas de `.github/workflows`, pas de `README.md` racine).
- **Fichiers lourds** : Modèles `.pkl` (jusqu'à `3,73 MB` pour `model_market_v2.pkl`), CSV (`1,17 MB` × 2) et 10 PNGs de visualisation (`0,94` à `1,71 MB`) dans `Composant5/`.
- **Commandes exactes vérifiées** :
  - Base de données : `docker compose -f Composant1/Ingestion/docker-compose.yml up -d`
  - Tests unitaires : `python -m pytest tests/ -v` (**7/7 PASSED**)
  - Eval suite agent : `python -m Composant6.eval_suite`
  - Interfaces Streamlit : `python -m streamlit run Composant7/app_tools.py --server.port 8501` et `python -m streamlit run Composant7/app_agent.py --server.port 8502`

---

## 8. INTERFACE ET DÉMO

- **UI locale** : Deux applications Streamlit dans `Composant7/` :
  - `Composant7/app_tools.py` : test direct sans LLM des Composants 1, 3, 4, 5 (recherche par nom insensible aux accents, choix d'équipe et de saison).
  - `Composant7/app_agent.py` : chat avec l'agent LangGraph (`run_copilot`), affichant la réponse, les outils appelés, le statut d'audit et la latence.
- **Démo déployée** : **NON PRÉSENT** (exécution locale uniquement).

---

## 9. AUTO-CRITIQUE HONNÊTE

### 5 Points forts réels
1. **Moteur CBA déterministe + CP-SAT (`Composant4`)** : règles NBA 2023-2029 (aprons, salary matching, exceptions) couplées à OR-Tools pour générer des trades légaux.
2. **Audit déterministe anti-hallucination (`Composant6/auditor.py`)** : vérification Python pure des nombres et URLs contre le `tool_ledger`.
3. **Architecture modulaire claire** : séparation nette entre données (C1/C2), valorisation (C3), règles (C4), similarité (C5) et orchestration (C6).
4. **Shrinkage bayésien empirique (`Composant2`)** : lissage statistique rigoureux par volume de possessions.
5. **Interfaces de test rapides (`Composant7`)** : permettent de valider chaque brique avec et sans LLM.

### 10 Faiblesses / Risques majeurs
1. **Fragilité du *tool calling* sur modèles Groq gratuits** (`qwen3.8-27b` limité à 7 000 ITPM, `gpt-oss-120b` sujet à `tool_use_failed`).
2. **Incompatibilité `umap-learn` / `numba` avec `NumPy 2.5`** dans l'environnement actuel (impossible de ré-entraîner C5).
3. **`auditor.py` parfois trop strict** sur les nombres écrits en lettres (`"20 millions"`) ou reformulés.
4. **Pas de `README.md` racine ni de CI/CD** (`.github/workflows` absent).
5. **Aucun test unitaire sur C1, C2 et la partie entraînement de C3**.
6. **Bug d'explicabilité C3** : `get_player_value` retourne les coefficients *globaux* du GLM, pas une explication *locale* (SHAP absent en prod).
7. **`team_id` / `mle_used` / `bi_annual_used`** : `engine.py` (`Composant4`) hardcode `mle_used=False` et `bi_annual_used=False`, et limite `_load_available_players` aux 50 plus gros salaires.
8. **Scripts `merge_contracts.py` et `merge_stats.py` vides** (placeholders) dans `Composant1`.
9. **Artefacts lourds et PNGs** stockés directement dans le répertoire de travail (`Composant5/*.png`).
10. **Pas de backtest sur de vrais trades NBA passés**.

### Dette technique prioritaire
1. Aligner `numpy<2.5` dans `requirements.txt` pour débloquer `umap-learn`.
2. Implémenter SHAP local dans `Composant3/valuation_service.py` et assouplir `auditor.py` sur les montants en lettres (`millions`).
3. Ajouter un `README.md` racine et une CI GitHub Actions lançant `pytest tests/`.

---

## 10. INVENTAIRE POUR LE CV

- **Accompli avec chiffres vérifiables** :
  - Pipeline d'ingestion NBA API + Spotrac sur **5 saisons (2021-22 à 2025-26)**, **2 876 lignes** stats-contrats et **772 joueurs** résolus en PostgreSQL.
  - Modèle de valorisation salariale GLM Binomial Logit + Ridge sur **45 features** (`model_market_v2.pkl`).
  - Moteur de règles CBA (2021-22 à 2025-26) avec solveur **OR-Tools CP-SAT** générant des trades légaux multi-joueurs.
  - Moteur de clustering et similarité cosinus en **14D** (UMAP + HDBSCAN + soft assignment).
  - Agent **LangGraph** à 4 nœuds avec **8 outils** typés Pydantic et auditeur déterministe anti-hallucination.
- **Technologies réellement utilisées** : Python 3.13, PostgreSQL 16, SQLAlchemy, Pydantic v2, Pandas, Scikit-learn, Statsmodels, OR-Tools, LangGraph, LangChain, Groq, Streamlit, Pytest, Docker.
- **Ce qui manque pour un recruteur** : `README.md` racine avec captures d'écran, CI/CD, démo déployée (Streamlit Cloud / HuggingFace), et `5/5` sur `eval_suite.py` avec un modèle *tool calling* stable.

---

## 11. EXTRAITS DE CODE

### 1. Boucle LangGraph (`Composant6/graph.py`)
```python
def build_graph():
    """Construit et compile le StateGraph LangGraph avec MemorySaver."""
    builder = StateGraph(AgentState)
    builder.add_node("planner", planner_node)
    builder.add_node("tools", tools_node)
    builder.add_node("synthesizer", synthesizer_node)
    builder.add_node("auditor", auditor_node)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", _route_after_planner, {"tools": "tools", "synthesizer": "synthesizer", END: END})
    builder.add_edge("tools", "planner")
    builder.add_edge("synthesizer", "auditor")
    builder.add_conditional_edges("auditor", _route_after_auditor, {"synthesizer": "synthesizer", END: END})

    return builder.compile(checkpointer=MemorySaver())
```

### 2. Auditeur déterministe (`Composant6/auditor.py`)
```python
def _matches_any_candidate(val: float, candidates: list[float], tol: float = 0.015) -> bool:
    """Vérifie si val correspond à au moins un candidat avec tolérance relative de 1.5 %."""
    for c in candidates:
        if c == 0.0:
            if abs(val) <= 1e-6:
                return True
        elif abs(val - c) / max(abs(c), 1e-9) <= tol:
            return True
    return False
```

### 3. Définition d'outil LangGraph (`Composant6/tools.py`)
```python
@tool(args_schema=GetPlayerValueArgs)
def tool_get_player_value(player_id: int, saison: str = "2025-26") -> dict[str, Any]:
    """Calcule la juste valeur marchande (en $), l'intervalle P10-P90, le surplus contractuel et les facteurs explicatifs d'un joueur."""
    def _run():
        resp = get_player_value(player_id=player_id, saison=saison)
        if resp.erreur and resp.valeur_dollars is None:
            raise ValueError(resp.erreur)
        summary = (
            f"{resp.player_name or player_id} ({resp.saison}) : "
            f"Valeur={resp.valeur_dollars:,}$ (P10={resp.p10_dollars:,}$, P90={resp.p90_dollars:,}$) | "
            f"Cap hit={resp.cap_hit:,}$ | Surplus={resp.surplus:,}$ | Signal={resp.signal}"
            if resp.cap_hit is not None and resp.valeur_dollars is not None
            else f"{resp.player_name or player_id} ({resp.saison}) : Valeur={resp.valeur_dollars}$ | Signal={resp.signal}"
        )
        return summary, resp.model_dump()
    return _execute_tool("tool_get_player_value", _run)
```

### 4. Règle CBA Second Apron (`Composant4/ruleees.py`)
```python
    second_apron = rules["thresholds"].get("second_apron")
    if second_apron and state.total_cap_hit > second_apron:
        max_receivable = salary_out
        rule_label = f"au-dessus du second apron (max = 100% salary_out = {salary_out:,}$)"
    elif state.total_cap_hit <= cap:
        cap_space = cap - state.total_cap_hit
        matching_limit = int(salary_out * (1 + pct)) + flat
        max_receivable = max(salary_out + cap_space, matching_limit)
        rule_label = f"sous le cap (max absorption cap space/matching = {max_receivable:,}$)"
    else:
        max_receivable = salary_out + above_flat
        rule_label = f"au-dessus du cap (max = salary_out + {above_flat:,}$)"
```

### 5. Shrinkage bayésien (`Composant2/Script_features.py`)
```python
def shrink_metric(stat, poss, moyenne, k):
    if pd.isna(stat) or poss <= 0:
        return moyenne
    return (poss * stat + k * moyenne) / (poss + k)
```

---

## 12. ARBORESCENCE (profondeur 3)

```text
nba_copilot/
├── .env / .env.example
├── requirements.txt
├── PROJECT_BRIEF.md
├── Composant1/
│   ├── __init__.py, player_search.py, README.md
│   ├── Ingestion/ (docker-compose.yml, init.sql, script.py, script2.py, script3.py, player_stats_contracts.csv [1.17 MB])
│   ├── data/ (raw/ [nba_api_complet.csv 0.73 MB, player_stats_merged.csv 1.07 MB], final/ [player_stats_contracts.csv 1.17 MB])
│   └── scripts/ (nba_api/, spotrac/, merge/)
├── Composant2/
│   ├── Script_features.py, config_features.yaml, config_postes.yaml, recherche_config.ipynb
├── Composant3/
│   ├── __init__.py, config.py, schemas.py, valuation_service.py, etape1.ipynb [0.52 MB]
│   ├── Valorisation/ (model.py, feature_engineering.py, model_registry.py, train_and_evaluate_2025_26.py, models/ [model_market_v2.pkl 3.73 MB, model_market_v1.pkl 2.09 MB, model_all_seg_v3.pkl 2.09 MB, model_middle_v1.pkl 1.01 MB])
│   ├── backtest/, baselines/, data/, evaluation/, models/
├── Composant4/
│   ├── __init__.py, cba_loader.py, cba_service.py, config.py, engine.py, optimizer.py, ruleees.py, schemas.py, test_composant4.py
│   └── rules/ (cba_2021-22.yaml .. cba_2025-26.yaml)
├── Composant5/
│   ├── __init__.py, comparable_service.py, config.py, embedder.py, feature_store.py, role_engine.py, similarity.py, trajectory.py, validator.py
│   ├── models/ (c5_umap.pkl [0.64 MB], c5_clusterer.pkl, c5_role_scaler.pkl, c5_cluster_centroids.pkl, c5_archetype_names.pkl)
│   └── viz_*.png (10 fichiers, 0.94 à 1.71 MB chacun)
├── Composant6/
│   ├── __init__.py, state.py, tools.py, risk_search.py, prompts.py, auditor.py, graph.py, eval_suite.py
├── Composant7/
│   ├── __init__.py, app_agent.py, app_tools.py
├── docs/
│   ├── AUDIT_ET_PLAN_REMEDIATION.md, spike-decision.md [0 octet]
├── models/
│   └── nba_joueurs_actifs.json, quantile_final.pkl, ridge_pie_final.pkl
└── tests/
    └── test_auditor.py, test_stabilization.py
```

---

### Questions sans réponse faute d'information dans le repo
- **Résultats exacts de `Composant3/Valorisation/experimentation.py` et `experimentation_v2.py`** : aucun fichier de log ou JSON de sortie n'est sauvegardé dans le repo.
- **Historique Git complet des commits** : non inspecté dans ce brief.
