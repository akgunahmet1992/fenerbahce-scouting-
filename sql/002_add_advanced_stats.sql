-- Gelişmiş scouting için `players` tablosuna ek Sofascore alanları + Understat
-- xG zenginleştirme kolonları. MySQL'de `ADD COLUMN IF NOT EXISTS` YOK; bu dosya
-- TEK SEFERLİK çalıştırılır (kolonlar zaten varsa hata verir — o zaman ilgili
-- satırları atla). MySQL Workbench'te:  USE fenerbahce; <bu dosyayı çalıştır>
USE fenerbahce;

ALTER TABLE players
    -- Pas / oyun kurulumu
    ADD COLUMN accurate_long_balls        SMALLINT      AFTER total_passes,
    ADD COLUMN accurate_long_balls_pct    DECIMAL(5,2)  AFTER accurate_long_balls,
    ADD COLUMN total_crosses              SMALLINT      AFTER accurate_long_balls_pct,
    ADD COLUMN accurate_crosses           SMALLINT      AFTER total_crosses,
    ADD COLUMN accurate_crosses_pct       DECIMAL(5,2)  AFTER accurate_crosses,
    ADD COLUMN passes_own_half            INT           AFTER accurate_crosses_pct,
    ADD COLUMN passes_opp_half            INT           AFTER passes_own_half,
    -- through_balls YOK: Sofascore season-statistics bu alanı döndürmüyor (probe Gün 1)
    ADD COLUMN pass_to_assist             SMALLINT      AFTER passes_opp_half,
    -- İkili mücadele
    ADD COLUMN total_duels_won            SMALLINT      AFTER pass_to_assist,
    ADD COLUMN total_duels_won_pct        DECIMAL(5,2)  AFTER total_duels_won,
    ADD COLUMN ground_duels_won           SMALLINT      AFTER total_duels_won_pct,
    ADD COLUMN ground_duels_won_pct       DECIMAL(5,2)  AFTER ground_duels_won,
    -- Savunma / güvenlik
    ADD COLUMN ball_recovery              SMALLINT      AFTER ground_duels_won_pct,
    ADD COLUMN possession_won_att_third   SMALLINT      AFTER ball_recovery,
    ADD COLUMN dispossessed               SMALLINT      AFTER possession_won_att_third,
    ADD COLUMN fouls                      SMALLINT      AFTER dispossessed,
    ADD COLUMN offsides                   SMALLINT      AFTER fouls,
    ADD COLUMN error_lead_to_shot         SMALLINT      AFTER offsides,
    ADD COLUMN error_lead_to_goal         SMALLINT      AFTER error_lead_to_shot,
    ADD COLUMN penalty_won                SMALLINT      AFTER error_lead_to_goal,
    ADD COLUMN penalty_conceded           SMALLINT      AFTER penalty_won,
    -- Şut detayı
    ADD COLUMN shots_inside_box           SMALLINT      AFTER penalty_conceded,
    ADD COLUMN goals_inside_box           SMALLINT      AFTER shots_inside_box,
    ADD COLUMN headed_goals               SMALLINT      AFTER goals_inside_box,
    ADD COLUMN hit_woodwork               SMALLINT      AFTER headed_goals,
    -- Kaleci detayı
    ADD COLUMN high_claims                SMALLINT      AFTER hit_woodwork,
    ADD COLUMN punches                    SMALLINT      AFTER high_claims,
    ADD COLUMN penalties_saved            SMALLINT      AFTER punches,
    ADD COLUMN runs_out                   SMALLINT      AFTER penalties_saved,
    ADD COLUMN accurate_goal_kicks        SMALLINT      AFTER runs_out,
    -- Understat xG zenginleştirme (etl/enrich_understat.py doldurur)
    ADD COLUMN understat_xg               DECIMAL(6,2)  AFTER accurate_goal_kicks,
    ADD COLUMN understat_npxg             DECIMAL(6,2)  AFTER understat_xg,
    ADD COLUMN understat_xa               DECIMAL(6,2)  AFTER understat_npxg,
    ADD COLUMN understat_xg_chain         DECIMAL(6,2)  AFTER understat_xa,
    ADD COLUMN understat_xg_buildup       DECIMAL(6,2)  AFTER understat_xg_chain,
    ADD COLUMN understat_shots            SMALLINT      AFTER understat_xg_buildup,
    ADD COLUMN understat_key_passes       SMALLINT      AFTER understat_shots,
    ADD COLUMN understat_matched          TINYINT       AFTER understat_key_passes;
