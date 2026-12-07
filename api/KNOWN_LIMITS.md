# Limitations connues des composants (gérées dans `api/adapters/`)

`Composant3/`, `Composant4/` et `Composant5/` sont en lecture seule. Les limitations suivantes sont contournées dans `api/adapters/` :

1. **Règles CBA futures (`Composant4/rules/`)** : seules les saisons `2021-22` à `2025-26` ont un fichier YAML. Pour `2026-27` et `2027-28`, `api/adapters/cba_adapter.py` réutilise les seuils de `2025-26` et le signale dans `assumptions`.
2. **Flags `mle_used` / `bi_annual_used` (`Composant4/engine.py`)** : `_load_team_state` hardcode ces flags à `False`. Signalé dans `rules_not_modeled` et `assumptions`.
3. **Pool CP-SAT limité (`Composant4/engine.py`)** : `_load_available_players` est limité aux 50 plus gros salaires de la ligue. Signalé dans `rules_not_modeled`.
4. **Facteurs d'explication (`Composant3/valuation_service.py`)** : `top_facteurs` reflète les poids globaux du modèle GLM (et non un SHAP local par joueur). L'UI affiche explicitement *"facteurs globaux du modèle"*.
5. **Règles CBA non modélisées** : `trade_exceptions_tpe`, `sign_and_trade_hard_cap`, `stepien_rule_future_picks`, `draft_picks_protections_valuation`.
6. **Équipe datée des joueurs (`players.team_id`)** : `players.team_id` reflète l'équipe la plus récente en base, pas l'équipe d'une saison passée. `api/adapters/cba_adapter.py` dérive désormais l'équipe depuis `player_stats` pour la saison demandée (et signale les joueurs transférés en cours de saison dans `assumptions`).
7. **Règle `check_roster_size` (`min 14 joueurs`)** : `Composant4/ruleees.py` vérifie `[14, 15]` joueurs à l'instant du trade. En NBA, une franchise dispose de 14 jours après un trade pour compléter son roster : `api/adapters/cba_adapter.py` convertit donc `check_roster_size` en `warnings` plutôt qu'en verdict bloquant `NON`.
8. **Écarts de données Spotrac vs historiques** : pour les saisons passées (ex: `2022-23`), certains salaires Spotrac en base diffèrent légèrement des salaires au jour exact du trade (ex: Gobert `2022-23` à `38.17M$` OK, mais `MIN_out` en base à `20.44M$` vs `35.4M$` réel car certains joueurs n'ont pas toutes leurs lignes `2022-23` rattachées à `MIN`). Utiliser `salary_overrides` et `team_state` pour les tests historiques datés.
