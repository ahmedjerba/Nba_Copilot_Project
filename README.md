# 🏀 NBA Front-Office Copilot

**Plateforme d'aide à la décision pour General Manager NBA** combinant valorisation économétrique des contrats, optimisation combinatoire sous contraintes du *Collective Bargaining Agreement* (CBA), recherche de profils similaires par réduction de dimension et agent copilote.

---

## 🎯 Problématique & Approche

Un Front Office NBA doit arbitrer en permanence entre **performance sportive**, **surplus contractuel** et **contraintes réglementaires strictes** (Salary Cap, Luxury Tax, First & Second Apron).

Ce projet modélise ces trois dimensions dans un pipeline unifié :

```mermaid
flowchart LR
    DB[(PostgreSQL<br/>2021-22 → 2025-26)] --> C2[Feature Engineering<br/>Shrinkage & Par 100 poss.]
    C2 --> C3[Valorisation ML<br/>Surplus + P10/P90]
    C2 --> C5[Comparables & Rôles<br/>PCA + Cosinus + HDBSCAN]
    C3 --> C4[Moteur CBA & CP-SAT<br/>OR-Tools + Règles YAML]
    C4 --> API[FastAPI<br/>API Décisionnelle]
    C5 --> API
    API --> UI[Streamlit<br/>Salle de Décision]
    API --> C6[Agent Copilote<br/>LangGraph + Auditeur]
```

---

## 🧮 Cœur Mathématique & Data

### 1. Valorisation des Contrats (`Composant3/`)
- **Objectif** : Estimer la valeur marchande juste d'un joueur et en déduire son **surplus contractuel** ($\text{Surplus} = \hat{V} - \text{Cap Hit}$).
- **Modèle** : Régression régularisée / Gradient Boosting avec intervalles d'incertitude $[P_{10}, P_{90}]$ pour éviter les décisions sur-confiantes.
- **Features (`Composant2/`)** : Statistiques normalisées par 100 possessions, *shrinkage* bayésien sur les faibles temps de jeu, courbes d'âge et tendances inter-saisons.

### 2. Optimisation Combinatoire sous Contraintes CBA (`Composant4/`)
- **Solveur** : Programmation par contraintes **CP-SAT (Google OR-Tools)**.
- **Objectif** : Maximiser le surplus net d'un échange ($\sum \text{Surplus}_{\text{in}} - \sum \text{Surplus}_{\text{out}}$) tout en favorisant les packages simples.
- **Contraintes exactes (YAML par saison 2021-22 → 2025-26)** :
  - Tranches de *salary matching* selon le statut (sous le cap, contribuable, sous le 1er apron, au-dessus du 2e apron).
  - Interdiction d'agréger des salaires sortants au-dessus du 2e apron.
  - Contrainte bilatérale réaliste côté équipe partenaire et bornes d'effectif (14–15 joueurs).

### 3. Comparables & Rôles (`Composant5/`)
- **Espace latent** : Réduction de dimension (PCA) sur les profils statistiques normalisés.
- **Similarité** : Distance cosinus pour identifier les profils proches (globaux ou à âge équivalent) et clustering de rôles (HDBSCAN).

### 4. Copilote & Garde-fous (`Composant6/`)
- **Orchestration** : Graphe d'états **LangGraph** avec séparation Planificateur / Synthétiseur.
- **Auditeur déterministe** : Vérifie que **100 % des montants et URLs** cités proviennent des sorties brutes des outils (zéro hallucination numérique).

---

## 🖥️ Interface « Salle de Décision » (`app/` + `api/`)

- **Vue d'ensemble** : Jauge cap/tax/aprons, projection pluriannuelle sur 3 saisons, contrats expirants.
- **Joueurs & Comparer** : Recherche, valorisation $P_{10}$–$P_{90}$, surplus et comparaison radar face-à-face.
- **Marché (CP-SAT)** : Suggestions de trades diversifiées avec indicateur de consentement partenaire et ciblage de joueur.
- **Trade Lab & Scénarios** : Évaluation bilatérale, correction automatique des trades illégaux, comparaison de scénarios et export **Mémo PDF**.
- **Cas d'étude** : Backtests sur trades historiques réels (Kyrie Irving 2022-23, Rudy Gobert 2022-23, Karl-Anthony Towns 2024-25).

---

## 🚀 Démarrage Rapide (Docker)

```bash
# Lancer PostgreSQL, l'API FastAPI et l'interface Streamlit
docker compose up -d --build
```

- **Interface Streamlit** : http://localhost:8505
- **Documentation API (OpenAPI)** : http://localhost:8000/docs

### Tests
```bash
python -m pytest tests/ -v
```
