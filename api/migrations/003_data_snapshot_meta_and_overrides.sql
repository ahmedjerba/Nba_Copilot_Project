-- Migration 003 : Méta-données de snapshot et table team_overrides
CREATE TABLE IF NOT EXISTS data_snapshot_meta (
    dataset_name         VARCHAR(50) PRIMARY KEY,
    source               VARCHAR(100) NOT NULL,
    ingested_at          DATE NOT NULL,
    last_game_date       DATE
);

INSERT INTO data_snapshot_meta (dataset_name, source, ingested_at, last_game_date)
VALUES
    ('contracts', 'Spotrac HTML', '2026-04-01', NULL),
    ('rosters', 'NBA API CommonPlayerInfo', '2026-04-01', NULL),
    ('player_stats', 'NBA API LeagueDashPlayerStats', '2026-04-01', '2026-04-01')
ON CONFLICT (dataset_name) DO NOTHING;

CREATE TABLE IF NOT EXISTS team_overrides (
    id          SERIAL PRIMARY KEY,
    player_id   INTEGER NOT NULL,
    saison      VARCHAR(7) NOT NULL,
    team_abbr   VARCHAR(5) NOT NULL,
    source_url  TEXT NOT NULL,
    verified_at DATE NOT NULL DEFAULT CURRENT_DATE,
    UNIQUE (player_id, saison)
);
