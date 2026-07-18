-- v2.1: FIFA-tarzi rating tarihcesi + FM rolleri icin ileri-donuk mac kolonlari.
-- Kural: her ADD COLUMN AYRI statement (db.apply_schema duplicate'i statement
-- bazinda yutar). Mevcut kolon RENAME/DROP edilmez.
USE fenerbahce;

-- Haftalik 0-100 rating tarihcesi (analytics/rating_tracker.py doldurur).
CREATE TABLE IF NOT EXISTS player_rating_history (
    player_id   BIGINT NOT NULL,
    week_date   DATE NOT NULL,
    rating100   DECIMAL(5,2),
    delta       DECIMAL(5,2),                -- onceki haftaya gore degisim
    kaynak      VARCHAR(40),                 -- kalite ekseninin adi
    computed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (player_id, week_date),
    KEY idx_prh_week (week_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Ileri-donuk player_matches kolonlari (rol analizi v3 icin; anahtar adlari
-- alan_raporu.json envanterinde DOGRULANDI). Tarihsel maclar NULL kalir —
-- yeniden cekim YOK; haftalik delta yeni maclarda doldurur.
ALTER TABLE player_matches ADD COLUMN accurate_long_balls SMALLINT NULL;

ALTER TABLE player_matches ADD COLUMN clearances SMALLINT NULL;

ALTER TABLE player_matches ADD COLUMN aerial_won SMALLINT NULL;

ALTER TABLE player_matches ADD COLUMN ball_recovery SMALLINT NULL;

ALTER TABLE player_matches ADD COLUMN total_crosses SMALLINT NULL;

ALTER TABLE player_matches ADD COLUMN dribbles_won SMALLINT NULL;
