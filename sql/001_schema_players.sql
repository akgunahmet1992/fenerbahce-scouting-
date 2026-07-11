-- TEK tablo: players. Bir satır = bir oyuncunun bir ligdeki bir sezonu.
-- Kimlik + kulüp + lig/sezon bağlamı + tüm Sofascore performans statları aynı
-- tabloda (denormalize; scouting analizi için sorgulaması/dışa aktarması kolay).
-- etl/sofascore_scraper.py tarafından doldurulur.

CREATE TABLE IF NOT EXISTS players (
    id                          BIGINT AUTO_INCREMENT PRIMARY KEY,

    -- Kimlik
    sofascore_id                BIGINT NOT NULL,
    name                        VARCHAR(150) NOT NULL,
    slug                        VARCHAR(150),
    short_name                  VARCHAR(100),
    position                    VARCHAR(4),          -- G / D / M / F
    detailed_positions          VARCHAR(100),
    date_of_birth               DATE,
    age                         SMALLINT,
    height_cm                   SMALLINT,
    preferred_foot              VARCHAR(20),
    country                     VARCHAR(100),
    jersey_number               VARCHAR(10),
    market_value_eur            DECIMAL(14, 2),
    profile_url                 VARCHAR(500),

    -- Kulüp + lig/sezon bağlamı
    team_id                     BIGINT,
    team_name                   VARCHAR(150),
    tournament_id               INT NOT NULL,
    tournament_name             VARCHAR(150),
    season_id                   INT NOT NULL,
    season_label                VARCHAR(20),

    -- Performans statları (Sofascore, sezon toplamı)
    rating                      DECIMAL(4, 2),
    goals                       SMALLINT,
    assists                     SMALLINT,
    expected_goals              DECIMAL(6, 2),
    expected_assists            DECIMAL(6, 2),
    minutes_played              INT,
    appearances                 SMALLINT,
    matches_started             SMALLINT,
    total_shots                 SMALLINT,
    shots_on_target             SMALLINT,
    big_chances_created         SMALLINT,
    big_chances_missed          SMALLINT,
    key_passes                  SMALLINT,
    accurate_passes             INT,
    accurate_passes_pct         DECIMAL(5, 2),
    total_passes                INT,
    successful_dribbles         SMALLINT,
    successful_dribbles_pct     DECIMAL(5, 2),
    tackles                     SMALLINT,
    interceptions               SMALLINT,
    clearances                  SMALLINT,
    blocked_shots               SMALLINT,
    dribbled_past               SMALLINT,
    was_fouled                  SMALLINT,
    yellow_cards                SMALLINT,
    red_cards                   SMALLINT,
    penalty_goals               SMALLINT,
    penalties_taken             SMALLINT,
    goals_assists_sum           SMALLINT,
    saves                       SMALLINT,
    goals_conceded              SMALLINT,
    clean_sheet                 SMALLINT,
    goals_prevented             DECIMAL(6, 2),
    saved_shots_inside_box      SMALLINT,
    aerial_duels_won            SMALLINT,
    aerial_duels_won_pct        DECIMAL(5, 2),
    possession_lost             SMALLINT,
    touches                     INT,

    -- Attribute Overview (Sofascore radar, 0-100; oyuncu-seviyesi, son 2 yıl).
    -- Saha oyuncuları: attacking/technical/tactical/defending/creativity.
    -- Kaleciler: tactical/gk_saves/gk_anticipation/gk_ball_distribution/gk_aerial.
    -- etl/enrich_attributes.py doldurur; attr_checked_at doldurulmuşsa denenmiş demektir.
    attr_attacking              DECIMAL(5, 2),
    attr_technical              DECIMAL(5, 2),
    attr_tactical               DECIMAL(5, 2),
    attr_defending              DECIMAL(5, 2),
    attr_creativity             DECIMAL(5, 2),
    attr_gk_saves               DECIMAL(5, 2),
    attr_gk_anticipation        DECIMAL(5, 2),
    attr_gk_ball_distribution   DECIMAL(5, 2),
    attr_gk_aerial              DECIMAL(5, 2),
    attr_checked_at             DATETIME,

    fetched_at                  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uq_player_tournament_season (sofascore_id, tournament_id, season_id),
    KEY idx_name (name),
    KEY idx_team (team_id),
    KEY idx_position (position),
    KEY idx_rating (rating),
    KEY idx_market_value (market_value_eur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
