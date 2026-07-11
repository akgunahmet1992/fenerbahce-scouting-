-- Transfermarkt zenginleştirmesi: sözleşme bitişi (Bosman fırsatları), net
-- mevki etiketi, piyasa değeri TRENDİ (Sofascore sadece güncel değeri verir).
-- Oyuncu-seviyesi (attr_* ile aynı desen) — bir oyuncunun tüm sezon satırlarına
-- aynı değer yazılır. MySQL'de ADD COLUMN IF NOT EXISTS yok; db.py'deki
-- apply_schema() "Duplicate column" hatasını yakalayıp atladığı için bu dosya
-- tekrar çalıştırılsa da güvenlidir.
USE fenerbahce;

ALTER TABLE players
    ADD COLUMN tm_profile_url        VARCHAR(500)  AFTER understat_matched,
    ADD COLUMN tm_position_label     VARCHAR(50)   AFTER tm_profile_url,
    ADD COLUMN tm_contract_expiry    DATE          AFTER tm_position_label,
    ADD COLUMN tm_market_value_eur   DECIMAL(14,2) AFTER tm_contract_expiry,
    ADD COLUMN tm_value_6m_ago_eur   DECIMAL(14,2) AFTER tm_market_value_eur,
    ADD COLUMN tm_value_1y_ago_eur   DECIMAL(14,2) AFTER tm_value_6m_ago_eur,
    ADD COLUMN tm_value_trend_pct    DECIMAL(6,2)  AFTER tm_value_1y_ago_eur,
    ADD COLUMN tm_match_confidence   DECIMAL(5,2)  AFTER tm_value_trend_pct,
    ADD COLUMN tm_checked_at         DATETIME      AFTER tm_match_confidence;
