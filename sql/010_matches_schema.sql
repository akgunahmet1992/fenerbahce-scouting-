-- WP1.1 (BLUEPRINT.md §C/§D/P1) — Maç-verisi DB v2: yıldız şema.
-- Mevcut `players` tablosu DOKUNULMADAN kalır (v1 raporları kırılmaz —
-- "player_seasons" rolünde yaşamaya devam eder). Bu dosya SADECE yeni tablolar
-- kurar. CREATE TABLE IF NOT EXISTS -> idempotent, tekrar çalıştırma güvenli.
-- Sütun adları Sofascore alan adlarına göre WP1.2 (endpoint probe) sonrası
-- ALTER TABLE ile genişletilebilir (bkz. sql/002, sql/003 deseni).
USE fenerbahce;

-- ============================== DIM tablolar ==============================

CREATE TABLE IF NOT EXISTS leagues_dim (
    tournament_id       INT PRIMARY KEY,          -- Sofascore unique-tournament id
    name                VARCHAR(150),
    country             VARCHAR(100),
    bridge_coefficient  DECIMAL(6,3),              -- WP2.2 lig-köprüsü katsayısı (ridge)
    clubelo_coefficient DECIMAL(6,3),              -- config/league_strength.yaml'dan kopya (sanity/prior)
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS teams_dim (
    team_id             BIGINT PRIMARY KEY,        -- Sofascore team id
    name                VARCHAR(150),
    tournament_id       INT,                        -- birincil/en güncel lig (bilgi amaçlı)
    country             VARCHAR(100),
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_teams_tournament (tournament_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS players_dim (
    player_id           BIGINT PRIMARY KEY,        -- = players.sofascore_id (aynı ID şeması)
    name                VARCHAR(150),
    date_of_birth       DATE,
    position            VARCHAR(4),
    detailed_positions  VARCHAR(100),
    preferred_foot      VARCHAR(20),
    height_cm           SMALLINT,
    country             VARCHAR(100),
    tm_profile_url      VARCHAR(500),
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================== FACT tablolar ==============================

CREATE TABLE IF NOT EXISTS matches (
    match_id             BIGINT PRIMARY KEY,       -- Sofascore event id
    tournament_id        INT NOT NULL,
    season_id            INT NOT NULL,
    season_label         VARCHAR(20),
    round_num            SMALLINT,
    match_date           DATETIME,
    home_team_id         BIGINT,
    away_team_id         BIGINT,
    home_score           SMALLINT,
    away_score           SMALLINT,
    status               VARCHAR(20),               -- ör. finished/postponed/canceled
    -- Alt-kaynak bazlı checkpoint (attr_checked_at deseni): her biri ayrı
    -- ayrı işlenir/başarısız olabilir, WP1.3'ün resumable ilerlemesini sağlar.
    lineups_fetched_at   DATETIME,
    stats_fetched_at     DATETIME,
    incidents_fetched_at DATETIME,
    fetched_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_matches_tournament_season (tournament_id, season_id),
    KEY idx_matches_date (match_date),
    KEY idx_matches_home (home_team_id),
    KEY idx_matches_away (away_team_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS team_matches (
    match_id             BIGINT NOT NULL,
    team_id              BIGINT NOT NULL,
    is_home              TINYINT(1),
    possession_pct       DECIMAL(5,2),
    total_shots          SMALLINT,
    shots_on_target      SMALLINT,
    corners              SMALLINT,
    fouls                SMALLINT,
    yellow_cards         SMALLINT,
    red_cards            SMALLINT,
    total_passes         INT,
    accurate_passes      INT,
    accurate_passes_pct  DECIMAL(5,2),
    big_chances          SMALLINT,
    offsides             SMALLINT,
    PRIMARY KEY (match_id, team_id),
    KEY idx_team_matches_team (team_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS player_matches (
    match_id             BIGINT NOT NULL,
    player_id            BIGINT NOT NULL,
    team_id              BIGINT,
    position             VARCHAR(10),               -- bu maçtaki başlangıç mevkisi
    is_starter           TINYINT(1),
    minutes_played       SMALLINT,
    rating               DECIMAL(4,2),
    goals                SMALLINT,
    assists              SMALLINT,
    expected_goals       DECIMAL(5,2),
    expected_assists     DECIMAL(5,2),
    total_shots          SMALLINT,
    shots_on_target      SMALLINT,
    key_passes           SMALLINT,
    total_passes         SMALLINT,
    accurate_passes      SMALLINT,
    tackles              SMALLINT,
    interceptions        SMALLINT,
    duels_won            SMALLINT,
    touches              SMALLINT,
    yellow_cards         TINYINT,
    red_cards            TINYINT,
    PRIMARY KEY (match_id, player_id),
    KEY idx_player_matches_player (player_id),
    KEY idx_player_matches_team (team_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS incidents (
    id                   BIGINT AUTO_INCREMENT PRIMARY KEY,
    match_id             BIGINT NOT NULL,
    minute               SMALLINT,
    incident_type        VARCHAR(30),               -- goal/penalty/yellow_card/red_card/substitution/own_goal/var_decision...
    team_id              BIGINT,
    player_id            BIGINT,                     -- ana aktör: golcü, kart gören, oyuna giren
    related_player_id    BIGINT,                     -- ikincil aktör: asist veren / oyundan çıkan
    KEY idx_incidents_match (match_id),
    KEY idx_incidents_player (player_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
