-- =====================================================================
-- Retour arrière de 00_roles_superuser.sql (superuser postgres).
--     sudo -u postgres psql -v ON_ERROR_STOP=1 -f /opt/cyber-ai/sql/00_rollback_superuser.sql
--
-- Prérequis : `alembic downgrade base` déjà fait (schéma app supprimé).
-- Rend la propriété de personal_ai_core à personal_ai_user (état du 28/11/2026),
-- supprime la base de test et le rôle personal_ai_migrator.
-- =====================================================================
\set ON_ERROR_STOP on

\connect personal_ai_core
select exists (select 1 from pg_namespace where nspname = 'app') as has_app \gset
\if :has_app
  \echo 'ERREUR : le schéma app existe encore. Lancer alembic downgrade base avant.'
  \quit
\endif
drop table if exists public.alembic_version;
drop extension if exists citext;
drop extension if exists pgcrypto;
drop schema if exists extensions;
alter schema public owner to pg_database_owner;
grant usage on schema public to public;
alter database personal_ai_core reset search_path;
alter database personal_ai_core owner to personal_ai_user;
revoke all on database personal_ai_core from personal_ai_migrator;
revoke all on database personal_ai_core from personal_ai_user;
grant connect, temporary on database personal_ai_core to public;

\connect postgres
drop database if exists personal_ai_core_test;
alter role personal_ai_user reset all;
drop role if exists personal_ai_migrator;
