-- WP1.3+ yama: incidents ek kolonları + P4 tabloları (tek_komut.py büyük koşusu).
-- DİKKAT: MySQL'de ADD COLUMN IF NOT EXISTS yok. db.apply_schema() duplicate-column
-- hatasını STATEMENT bazında yutar -> her ADD COLUMN AYRI statement olmalı
-- (tek ALTER'da iki kolon birleşirse, ilki mevcutken ikincisi asla eklenmez).
USE fenerbahce;

-- RAPM (WP2.5) segment dilimleme icin uzatma dakikasi (period'daki 999 sentineli yazilmaz).
ALTER TABLE incidents ADD COLUMN added_time SMALLINT NULL;

-- VAR ile iptal edilen kart (rescinded=1) kart sayimlarindan dusulur.
ALTER TABLE incidents ADD COLUMN rescinded TINYINT(1) NULL;

-- WP4.1 haftalik form snapshot'i (opponent_adjust pencerelerinden doldurulur).
CREATE TABLE IF NOT EXISTS player_week_form (
    player_id         BIGINT NOT NULL,
    week_date         DATE NOT NULL,             -- snapshot haftasinin pazartesi tarihi
    team_id           BIGINT,
    season_id         INT,
    form5             DECIMAL(5,3),               -- son 5 mac dk-agirlikli duzeltilmis rating
    form10            DECIMAL(5,3),
    dk5               SMALLINT,
    dk10              SMALLINT,
    adj_rating_season DECIMAL(5,3),               -- sezon geneli duzeltilmis rating
    computed_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (player_id, week_date),
    KEY idx_pwf_week (week_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- WP3.2 takim stil kumeleri (k-means; etiket otomatik-betimsel, elle degistirilebilir).
CREATE TABLE IF NOT EXISTS team_style_clusters (
    team_id       BIGINT NOT NULL,
    season_id     INT NOT NULL,
    cluster_no    TINYINT,
    cluster_label VARCHAR(120),
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (team_id, season_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
