# README_FACTS — Faits vérifiés du dépôt `nba_copilot`

## a. Arborescence (profondeur 2)
- `api/` : API FastAPI, adaptateurs (`adapters/`), générateur de mémo PDF (`memo/`), migrations SQL (`migrations/`).
- `app/` : Interface Streamlit multi-pages (`Home.py`, `pages/1_Mon_equipe.py`, `pages/2_Trade_Lab.py`, `pages/3_Scenarios.py`, `pages/4_Cas_d_etude.py`).
- `Composant1/` : Ingestion NBA API + Spotrac, schémas PostgreSQL (`Ingestion/`) et recherche joueurs (`player_search.py`).
- `Composant2/` : Calcul des features statistiques et shrinkage bayésien (`Script_features.py`, `config_*.yaml`).
- `Composant3/` : Modèles de valorisation salariale (`Valorisation/`) et service `get_player_value`.
- `Composant4/` : Moteur de règles CBA (`ruleees.py`, `rules/cba_*.yaml`) et solveur OR-Tools CP-SAT (`optimizer.py`).
- `Composant5/` : Clustering de rôles (`role_engine.py`) et similarité cosinus 14D (`similarity.py`).
- `Composant6/` : Agent LangGraph (`graph.py`, `tools.py`, `auditor.py`, `risk_search.py`).
- `Composant7/` : Interfaces Streamlit de test initiales (`app_agent.py`, `app_tools.py`).
- `docs/` : Documentation d'audit, faits README et diagramme d'architecture.
- `scripts/` : Script d'audit de réalité `2025-26` (`audit_reality_2025_26.py`, `KNOWN_REALITY_GAPS.json`).
- `tests/` : Suite de tests `pytest` et fixtures `golden_trades/`.

## b. Commandes de lancement exécutées
1. Base de données PostgreSQL :
   `docker compose -f Composant1/Ingestion/docker-compose.yml up -d` → `Container nba_copilot_db Running` (port `5432`).
2. API FastAPI :
   `python -m uvicorn api.main:app --reload --port 8000` → `http://localhost:8000` (Swagger : `http://localhost:8000/docs`).
3. Interface Streamlit :
   `python -m streamlit run app/Home.py --server.port 8505` → `http://localhost:8505`.

## c. Endpoints FastAPI (OpenAPI)
- `GET /teams/{team}/state` — Get Team State
- `GET /teams/{team}/cap-projection` — Get Team Cap Projection
- `POST /moves/check` — Check Move
- `POST /moves/suggest` — Suggest Moves
- `POST /trades/targets` — Trade Targets
- `POST /trades/evaluate` — Evaluate Trade
- `POST /trades/fix` — Fix Trade
- `GET /players/search` — Api Search Players
- `GET /players/{player_id}/value` — Api Player Value
- `GET /players/{player_id}/comparables` — Api Player Comparables
- `POST /scenarios` — Create Scenario
- `GET /scenarios` — List Scenarios
- `GET /scenarios/compare` — Compare Scenarios
- `GET /scenarios/{scenario_id}` — Get Scenario
- `PUT /scenarios/{scenario_id}` — Update Scenario
- `DELETE /scenarios/{scenario_id}` — Delete Scenario
- `POST /scenarios/{scenario_id}/evaluate` — Evaluate Scenario
- `POST /scenarios/{scenario_id}/memo` — Export Scenario Memo

## d. Inventaire des tests & CI
- `tests/test_api.py` (6 tests, nécessite PostgreSQL)
- `tests/test_api_trade_lab.py` (4 tests, nécessite PostgreSQL)
- `tests/test_auditor.py` (4 tests, sans DB)
- `tests/test_c4_apron_null.py` (2 tests, nécessite PostgreSQL)
- `tests/test_c4_matching_tiers.py` (3 tests, sans DB)
- `tests/test_e2e_final.py` (6 tests dont 1 `xfail`, nécessite PostgreSQL)
- `tests/test_golden_trades.py` (3 tests, nécessite PostgreSQL)
- `tests/test_memo_consistency.py` (2 tests, nécessite PostgreSQL)
- `tests/test_reality_audit.py` (1 test, nécessite PostgreSQL)
- `tests/test_scenarios_memo.py` (4 tests, nécessite PostgreSQL)
- `tests/test_stabilization.py` (3 tests, nécessite PostgreSQL)
- `tests/test_validation_and_snapshot.py` (5 tests, nécessite PostgreSQL)
- **CI (`.github/workflows/ci.yml`)** : lance `python -m pytest tests/test_auditor.py tests/test_c4_matching_tiers.py -v` (tests sans DB).

## e. Métriques présentes dans le dépôt
- **Valorisation (`Composant3/Valorisation/models/model_market_v2.json`, `2026-10-21`)** : `mae_oos: 3024218` (incohérence : `train_and_evaluate_2025_26.py` y avait enregistré la MAE du Gradient Boosting au lieu du GLM ; `experimentation.py` cite `GLM actuel(v2) MAE OOS = 4,686,079$`).
- **Performance `target_pie` (`Composant3/models/README.md`)** : Ridge MAE = `0.0143` (2022), `0.0133` (2023), `0.0133` (2024) vs `last_year` (`0.0156` / `0.0154` / `0.0162`).
- **Agent (`Composant6/eval_suite.py` avec Groq)** : `3/5` scénarios réussis, `3/5` audit OK.

## f. Stack vérifiée
- Python `3.13.5`
- `fastapi 0.138.0`, `uvicorn 0.49.0`, `pydantic 2.12.5`, `sqlalchemy 2.0.46`, `langgraph 1.2.4`, `langchain-groq 1.2.1`, `ortools 9.15.6755`, `statsmodels 0.15.0`, `scikit-learn 1.7.1`, `streamlit 1.54.0`, `fpdf2 2.9.0`, `ddgs 9.16.1`.
- LLM (`Composant6/graph.py` & `.env`) : provider `groq`, planner `openai/gpt-oss-20b`, synthesizer `openai/gpt-oss-120b`.

## g. Sources de données
- `nba_api` (`LeagueDashPlayerStats`, `CommonPlayerInfo`)
- `Spotrac` (scraping HTML)
- `ddgs` (recherche web actualités)
- **Licence de republication : non vérifiée**.

## h. Golden trades, `KNOWN_LIMITS.md` & snapshot
- **Kyrie (`2022-23`)** : attendu `OK`, obtenu `OK` (contrôle négatif : attendu `NON`, obtenu `NON`).
- **Gobert (`2022-23`)** : attendu `OK`, obtenu `OK`.
- **Towns (`2024-25`)** : attendu `NON`, obtenu `NON` (`check_trade_matching` premier apron).
- **Snapshot (`data_snapshot_meta`)** : `2026-04-01`.
- **Limites (`api/KNOWN_LIMITS.md`)** : coussin `250 000 $` non appliqué sous le cap, mode bac à sable `2025-26`, seuil `0.25` du cap à vérifier, tampon `2024-25` non sourcé officiellement.
