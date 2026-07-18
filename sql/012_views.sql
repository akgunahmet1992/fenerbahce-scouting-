-- WP4.3 — API-hazır görünümler (ileride site/dashboard bunları okur).
-- CREATE OR REPLACE VIEW doğal idempotent; apply_schema() her koşuda güvenle uygular.
-- Yalnız DB'de kalıcı tablolara dayanır (analytics csv çıktılarına DEĞİL).
USE fenerbahce;

CREATE OR REPLACE VIEW v_player_week_form AS
SELECT f.player_id, d.name, d.position, f.week_date, f.team_id, t.name AS team_name,
       f.season_id, f.form5, f.form10, f.dk5, f.dk10, f.adj_rating_season, f.computed_at
FROM player_week_form f
LEFT JOIN players_dim d ON d.player_id = f.player_id
LEFT JOIN teams_dim  t ON t.team_id  = f.team_id;

CREATE OR REPLACE VIEW v_team_style AS
SELECT c.team_id, t.name AS team_name, t.tournament_id, c.season_id,
       c.cluster_no, c.cluster_label, c.updated_at
FROM team_style_clusters c
LEFT JOIN teams_dim t ON t.team_id = c.team_id;

CREATE OR REPLACE VIEW v_matches AS
SELECT m.match_id, l.name AS league, m.season_label, m.round_num, m.match_date,
       th.name AS home_team, ta.name AS away_team, m.home_score, m.away_score, m.status
FROM matches m
LEFT JOIN leagues_dim l ON l.tournament_id = m.tournament_id
LEFT JOIN teams_dim th ON th.team_id = m.home_team_id
LEFT JOIN teams_dim ta ON ta.team_id = m.away_team_id;

CREATE OR REPLACE VIEW v_player_season AS
SELECT pm.player_id, d.name, d.position, m.tournament_id, m.season_id, m.season_label,
       COUNT(DISTINCT pm.match_id)                         AS matches,
       SUM(pm.minutes_played)                              AS minutes,
       SUM(pm.rating * pm.minutes_played) /
           NULLIF(SUM(CASE WHEN pm.rating IS NOT NULL
                           THEN pm.minutes_played END), 0) AS rating_dk,
       SUM(pm.goals)   AS goals,
       SUM(pm.assists) AS assists
FROM player_matches pm
JOIN matches m       ON m.match_id = pm.match_id
LEFT JOIN players_dim d ON d.player_id = pm.player_id
WHERE pm.minutes_played IS NOT NULL AND pm.minutes_played > 0
GROUP BY pm.player_id, d.name, d.position, m.tournament_id, m.season_id, m.season_label;
