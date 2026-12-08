-- Superadmin recovery code - PostgreSQL 13+
-- Run as a DBA, connected to the application database.
-- The result shows the code. Only its SHA-256 hash is stored.
-- The code is single use and valid for 30 minutes.
WITH c AS (
    SELECT replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '') AS code
), ins AS (
    INSERT INTO superadmin_recovery (code_hash, created_at, expires_at)
    SELECT encode(sha256(convert_to(code, 'UTF8')), 'hex'), now(), now() + interval '30 minutes' FROM c
)
SELECT code AS recovery_code FROM c;
