-- v2.3: ileri-dönük hız/kondisyon kolonları (anahtar adları alan_raporu.json
-- envanterinde doğrulandı: topSpeed / kilometersCovered / numberOfSprints).
-- Tarihsel maçlar NULL kalır (yeniden çekim yok); haftalık delta doldurur →
-- veri biriktikçe Hiz/Kondisyon attribute'ları açılır.
-- Kural: her ADD COLUMN AYRI statement.
USE fenerbahce;

ALTER TABLE player_matches ADD COLUMN top_speed DECIMAL(5,2) NULL;

ALTER TABLE player_matches ADD COLUMN km_covered DECIMAL(5,2) NULL;

ALTER TABLE player_matches ADD COLUMN sprint_sayisi SMALLINT NULL;
