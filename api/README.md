# NBA Front-Office Copilot — API FastAPI (`api/`)

API REST exposant les composants existants (`Composant1`, `Composant3`, `Composant4`, `Composant5`) et un CRUD `/scenarios` persisté dans PostgreSQL.

## Prérequis

- Base PostgreSQL démarrée (`docker compose -f Composant1/Ingestion/docker-compose.yml up -d`)
- Variables `.env` configurées (`DB_URL` ou `POSTGRES_*`)

## Lancement

```powershell
# Démarrer l'API en mode développement
python -m uvicorn api.main:app --reload --port 8000
```

- Documentation interactive Swagger / OpenAPI : `http://localhost:8000/docs`
- Schéma ReDoc : `http://localhost:8000/redoc`

## Migration SQL

La table `scenarios` est créée automatiquement au démarrage via [001_create_scenarios.sql](migrations/001_create_scenarios.sql).
