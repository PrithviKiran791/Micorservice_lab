-- Runs after Hibernate has created/updated the "users" table; every statement is safe to repeat.
-- Hibernate's "update" mode never widens an existing enum CHECK constraint, so the RESPONDER role
-- (added later) is allowed here explicitly.
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('USER', 'ADMIN', 'RESPONDER'));
