-- Migration 001 : Création de la table scenarios pour sauvegarder et évaluer les scénarios Front-Office
CREATE TABLE IF NOT EXISTS scenarios (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(120) NOT NULL,
    team_id     INTEGER NOT NULL,
    saison      VARCHAR(7) NOT NULL DEFAULT '2025-26',
    move_type   VARCHAR(20) NOT NULL DEFAULT 'trade',
    payload     JSONB NOT NULL DEFAULT '{}'::jsonb,
    notes       TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scenarios_team_saison ON scenarios (team_id, saison);
