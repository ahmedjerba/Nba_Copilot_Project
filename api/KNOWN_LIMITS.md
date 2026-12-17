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
9. **Absence de données `2026-27`** : la saison `2026-27` n'est pas ingérée dans `player_stats` ni dans `contracts` (exclue lors de `resolve_identity.py` / `merge_final.py`).
10. **Audit de couverture `player_stats` vs `contracts` (joueurs présents dans `player_stats` sans ligne dans `contracts`)** :
    - `2021-22` : 170 joueurs absents (ex: Zavier Simpson, Melvin Frazier Jr., Derrick Walton Jr., Jaylen Hoard, Wes Iwundu)
    - `2022-23` : 99 joueurs absents (ex: Jacob Gilyard, RaiQuan Gray, Skylar Mays, Louis King, KJ Martin — Leandro Bolmaro également absent)
    - `2023-24` : 128 joueurs absents (ex: Scotty Pippen Jr., Timmy Allen, Vít Krejčí, Killian Hayes, Zavier Simpson)
    - `2024-25` : 124 joueurs absents (ex: Killian Hayes, Marcus Bagley, Damion Baugh, Oshae Brissett, Keion Brooks Jr.)
    - `2025-26` : 137 joueurs absents (ex: Toby Okani, Andersson Garcia, Kennedy Chandler, Lucas Williamson, Julian Reese)
11. **Coussin de 250 000 $ sous le cap (`Composant4/ruleees.py`)** : `compute_max_receivable` ne l'ajoute pas (`cap=154 647 000`, attendu `44 897 000`, obtenu `44 647 000`, écart `250 000 $`). Erreur conservatrice (peut refuser un trade légal, n'en accepte jamais un illégal).
12. **Mode bac à sable (`2025-26`)** : données arrêtées au `2026-04-01`, saison `2025-26` terminée.
13. **Seuil contrat maximal (`0.25` du cap)** : à vérifier (correspond au niveau du contrat maximal le plus bas, 0-6 ans d'expérience).
14. **Tampon de matching `2024-25`** : `7,5 M$ / 29 M$` dans `cba_2024-25.yaml` vs indexation sur le cap (~7,75 M$) — non vérifié (source officielle non consultée).
15. **Tampon de matching 2024-25** : le YAML contient 7,5 M$ / 29 M$. Le tampon semble indexé sur le cap (même ratio qu'en 2025-26 : 8 527 000 / 7 500 000 = 154 647 000 / 136 021 000). Valeurs dérivées : ≈ 7,75 M$ et ≈ 30,0 M$ (seuil haut = 4 × (tampon − 250 000)). Non sourcé officiellement ; YAML inchangé. Impact : trades 2024-25 dont le salaire sortant est entre 7,5 M$ et 30 M$.
