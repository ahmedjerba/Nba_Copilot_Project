# 🏀 NBA Front-Office Copilot

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.138-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.54-FF4B4B?logo=streamlit&logoColor=white)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent_Audité-1C3C3C)

> **Plateforme d'aide à la décision pour General Manager NBA** combinant économétrie contractuelle, optimisation combinatoire sous contraintes réglementaires (CBA), recherche de profils latents et agent copilote audité.

---

## 📌 Vision & Valeur Ajoutée

Un Front Office NBA opère sous **triple contrainte** :
1. **Économique** : maximiser le *surplus* contractuel ($\text{Valeur Marchande} - \text{Cap Hit}$) sans surpayer la variance statistique.
2. **Réglementaire (CBA)** : respecter des règles strictes et évolutives selon la saison (Salary Cap, Luxury Tax, First & Second Apron, tranches de *salary matching*, interdiction d'agrégation).
3. **Sportive** : identifier des profils compatibles ou substituables à âge équivalent.

**NBA Front-Office Copilot** unifie ces trois dimensions dans une architecture modulaire, testée sur des trades historiques réels et exposée via une API FastAPI et une interface Streamlit « Salle de Décision ».

### ✨ Ce qui distingue ce projet
- **Zéro hallucination numérique** : l'agent LangGraph et le générateur de mémo PDF s'appuient sur un auditeur déterministe (`auditor.py`) qui vérifie chaque montant et URL contre les sorties brutes des outils.
- **Règles CBA exactes et versionnées** : les seuils (`cap`, `tax`, `first_apron`, `second_apron`, tranches de *salary matching*) sont lus dynamiquement depuis des fichiers YAML par saison (`2021-22` → `2025-26`).
- **Traçabilité de bout en bout** : chaque évaluation et chaque mémo PDF consigne la source des salaires (`fixture`, `db`, `override`), la date du snapshot et l'état de l'équipe.
- **Architecture découplée** : le cœur mathématique (`Composant3`–`5`) est strictement séparé de la couche d'exposition (`api/` FastAPI) et de l'interface (`app/` Streamlit).

---

## 🏗️ Architecture Technique

```mermaid
flowchart TB
    subgraph Data["1. Données & Features (PostgreSQL)"]
        C1["Composant 1<br/>Ingestion & Résolution d'identité<br/>(2021-22 → 2025-26)"]
        C2["Composant 2<br/>Normalisation /100 poss.<br/>Shrinkage bayésien & Âge"]
        C1 --> C2
    end

    subgraph Core["2. Cœur Mathématique & Règles"]
        C3["Composant 3<br/>Valorisation ML<br/>Surplus + [P10, P90]"]
        C4["Composant 4<br/>Moteur CBA (YAML) +<br/>Optimiseur CP-SAT (OR-Tools)"]
        C5["Composant 5<br/>Comparables & Rôles<br/>UMAP + Cosinus + HDBSCAN"]
        C2 --> C3
        C2 --> C5
        C3 --> C4
    end

    subgraph Serving["3. Exposition & Décision"]
        API["FastAPI (api/)<br/>Validation d'appartenance & Mémo PDF"]
        UI["Streamlit (app/)<br/>Salle de Décision (9 pages)"]
        C6["Composant 6<br/>Agent LangGraph + Auditeur Déterministe"]
        C4 --> API
        C5 --> API
        C3 --> API
        API --> UI
        API --> C6
    end
```

---

## 🧮 Modélisation Mathématique & Algorithmique

### 1. Feature Engineering & Shrinkage (`Composant2/`)
- **Normalisation** : statistiques rapportées à **100 possessions** pour neutraliser le rythme (*pace*) des équipes.
- **Shrinkage bayésien** : régularisation des joueurs à faible temps de jeu vers la moyenne du poste/rôle afin d'éviter les artefacts d'échantillon.
- **Point-in-time & versioning** : séparation stricte des saisons (`2021-22` à `2025-26`) pour éviter toute fuite de données (*data leakage*).

### 2. Valorisation Contractuelle & Incertitude (`Composant3/`)
- **Modèles (`market_v2` & `hedonic_value_model`)** : régression régularisée (**Ridge / ElasticNet**) et **LightGBM**, avec estimation de l'incertitude par **régression quantile / bootstrap** ($[P_{10}, P_{90}]$).
- **Cible** : estimation de la valeur marchande annuelle $\hat{V}_i$ et du **surplus net** :
  $$\text{Surplus}_i = \hat{V}_i - \text{CapHit}_i$$
- **Quantification de l'incertitude** : intervalles $[P_{10}, P_{90}]$ exposés dans toute l'application et propagés de façon conservatrice lors de l'agrégation multi-joueurs.
- **Signal de marché** : détection automatique des joueurs proches du contrat maximum ($\text{CapHit} / \text{Cap} \ge 0.25$) où le plafond salarial limite l'expression du surplus réel.

### 3. Optimisation Combinatoire sous Contraintes CBA (`Composant4/`)
- **Solveur** : **CP-SAT (Google OR-Tools)** sur variables binaires $x_i \in \{0, 1\}$ (joueurs sortants) et $y_j \in \{0, 1\}$ (joueurs entrants) avec variables auxiliaires de franchise partenaire $z_t$.
- **Fonction objectif** :
  $$\max \sum_j \text{Surplus}_j \, y_j - \sum_i \text{Surplus}_i \, x_i - \lambda \left(\sum_i x_i + \sum_j y_j\right)$$
  où $\lambda$ favorise les packages simples (1v1, 2v1) à surplus équivalent, et où une contrainte d'exclusion diversifie les cibles proposées.
- **Contraintes exactes (pilotées par YAML saisonnier)** :
  - **Tranches de *salary matching*** selon la saison et le statut (sous le cap, non-contribuable, contribuable, sous le 1er apron, au-dessus du 2e apron).
  - **Règle Second Apron** : $100\%$ max en salaire entrant et interdiction d'agréger plusieurs salaires sortants ($\sum_i x_i \le 1$).
  - **Contrainte bilatérale** côté équipe partenaire et bornes d'effectif ($14 \le N_{\text{roster}} \le 15$).

### 4. Comparables & Clustering de Rôles (`Composant5/`)
- **Réduction de dimension** : **UMAP** (`c5_umap.pkl`) sur les vecteurs statistiques normalisés.
- **Similarité** : distance **cosinus** dans l'espace des features pour trouver les profils les plus proches (globaux ou à âge équivalent, en excluant le joueur lui-même avant troncature).
- **Clustering** : **HDBSCAN** (`c5_clusterer.pkl`) avec *soft assignment* pour identifier les archétypes de rôles sans fixer arbitrairement le nombre de clusters.

### 5. Agent Copilote & Auditeur Déterministe (`Composant6/`)
- **Orchestration** : graphe d'états **LangGraph** (Planificateur $\rightarrow$ Outils $\rightarrow$ Synthétiseur $\rightarrow$ Auditeur).
- **Garde-fou anti-hallucination** : `auditor.py` vérifie de manière **100 % déterministe** que chaque montant financier et chaque URL cités dans la réponse proviennent exactement des sorties brutes des outils (`tool_ledger`), avec boucle de correction automatique en cas d'écart.

---

## 🔌 API Décisionnelle (`api/`)

| Méthode | Endpoint | Rôle |
| :---: | :--- | :--- |
| `GET` | `/teams/{team}/state` | État cap, tax, aprons et effectif daté par saison |
| `GET` | `/teams/{team}/cap-projection` | Projection pluriannuelle sur 3 saisons + contrats expirants |
| `GET` | `/players/search` | Recherche tolérante aux noms et filtres par équipe/saison |
| `GET` | `/players/{id}/value` | Valorisation $[P_{10}, P_{90}]$, surplus et signal de marché |
| `GET` | `/players/{id}/comparables` | Profils similaires (global ou à âge équivalent) |
| `POST` | `/trades/evaluate` | Évaluation bilatérale CBA + valeur + validation d'appartenance |
| `POST` | `/trades/fix` | Ajustements minimaux pour rendre un trade illégal conforme |
| `POST` | `/trades/targets` | Packages CP-SAT pour acquérir un joueur cible |
| `POST` | `/moves/suggest` | Top suggestions diversifiées CP-SAT pour une franchise |
| `POST` | `/scenarios/{id}/memo` | Génération de Mémo PDF traçable (sans calcul LLM) |

---

## 🛡️ Fiabilité, Tests & Backtesting Historique

Le moteur est validé par une suite `pytest` couvrant les règles CBA aux bornes, la cohérence des mémos PDF, la validation d'appartenance des joueurs et des **golden trades historiques** :

| Cas historique | Saison | Verdict attendu | Ce que le test valide |
| :--- | :---: | :---: | :--- |
| **Kyrie Irving → Dallas** | 2022-23 | `OK` | Tranches de *salary matching* non-contribuable (~40,65 M$ max) + contrôle négatif `NON` |
| **Rudy Gobert → Minnesota** | 2022-23 | `OK` | Agrégation « 1 contre plusieurs » (4 joueurs sortants) + gestion des données manquantes |
| **Karl-Anthony Towns → New York** | 2024-25 | `NON` (2 équipes) | Règle du 1er apron (reçu $\le$ envoyé) + détection qu'une 3e équipe est requise |

---

## 📁 Structure du Dépôt

```text
nba_copilot/
├── Composant1/          # Ingestion PostgreSQL & résolution d'identité
├── Composant2/          # Feature engineering (/100 poss., shrinkage, âge)
├── Composant3/          # Modèles de valorisation & intervalles P10/P90
├── Composant4/          # Moteur CBA (YAML 2021-26) & optimiseur CP-SAT
├── Composant5/          # Comparables (cosinus) & rôles (UMAP + HDBSCAN)
├── Composant6/          # Agent copilote LangGraph & auditeur déterministe
├── api/                 # Backend FastAPI, adaptateurs, schémas & mémo PDF
├── app/                 # Frontend Streamlit « Salle de Décision » (9 pages)
├── tests/               # Suite pytest (CBA, API, golden trades, mémos)
├── docker-compose.yml   # Stack PostgreSQL + FastAPI + Streamlit
└── Dockerfile           # Image Python 3.13
```

---

## 🚀 Démarrage Rapide

### Avec Docker (recommandé)
```bash
docker compose up -d --build
```
- **Interface Streamlit** : http://localhost:8505
- **Documentation OpenAPI (FastAPI)** : http://localhost:8000/docs

### Tests
```bash
python -m pytest tests/ -v
```
