-- Примеры EXPLAIN для отчёта (запускать в phpMyAdmin / MySQL)
-- База: komi_gastronomiya

EXPLAIN SELECT * FROM establishment
WHERE deleted_at IS NULL AND name LIKE '%кафе%'
ORDER BY name;

EXPLAIN SELECT d.*, e.name AS est_name
FROM dish d
JOIN establishment e ON e.id = d.establishment_id
WHERE d.deleted_at IS NULL
ORDER BY d.name;

EXPLAIN SELECT * FROM audit_log
ORDER BY created_at DESC
LIMIT 200;

EXPLAIN SELECT provider, cache_key, expires_at, hit_count
FROM api_cache
WHERE expires_at > NOW();

-- Показать индексы
SHOW INDEX FROM establishment;
SHOW INDEX FROM dish;
SHOW INDEX FROM audit_log;
SHOW INDEX FROM api_cache;
