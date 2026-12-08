-- Superadmin recovery code - MySQL 8
-- Run as a DBA, connected to the application database (e.g. USE hotel;).
-- The result grid shows the code. Only its SHA-256 hash is stored.
-- The code is single use and valid for 30 minutes.
SET @code = LOWER(HEX(RANDOM_BYTES(20)));
INSERT INTO superadmin_recovery (code_hash, created_at, expires_at)
VALUES (SHA2(@code, 256), UTC_TIMESTAMP(6), UTC_TIMESTAMP(6) + INTERVAL 30 MINUTE);
SELECT @code AS recovery_code;
