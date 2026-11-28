-- =====================================================================
-- Personal AI Core : préparation superuser (ARCHITECTURE.md §3 et §8)
--
-- À exécuter UNE fois, par un administrateur, avec le superuser postgres :
--     sudo -u postgres psql -v ON_ERROR_STOP=1 -f /opt/cyber-ai/sql/00_roles_superuser.sql
-- puis définir les mots de passe de façon interactive (jamais dans un fichier) :
--     sudo -u postgres psql -c '\password personal_ai_migrator'
--
-- Idempotent : peut être relancé sans effet de bord.
-- Ne touche qu'aux objets personal_ai*.
-- Retour arrière : sql/00_rollback_superuser.sql
-- =====================================================================
\set ON_ERROR_STOP on

select current_setting('is_superuser') = 'on' as is_superuser \gset
\if :is_superuser
\else
  \echo 'ERREUR : ce script doit être exécuté par un superuser (postgres).'
  \quit
\endif

-- ---------------------------------------------------------------------
-- Rôles
-- ---------------------------------------------------------------------
select 'create role personal_ai_migrator'
 where not exists (select 1 from pg_roles where rolname = 'personal_ai_migrator') \gexec
select 'create role personal_ai_user'
 where not exists (select 1 from pg_roles where rolname = 'personal_ai_user') \gexec

-- Propriétaire du schéma applicatif. Aucun privilège global.
alter role personal_ai_migrator
  login nosuperuser nocreatedb nocreaterole noreplication nobypassrls inherit
  connection limit 5;
alter role personal_ai_migrator set lock_timeout = '10s';

-- Rôle de l'API : DML uniquement, soumis à la RLS.
alter role personal_ai_user
  login nosuperuser nocreatedb nocreaterole noreplication nobypassrls noinherit
  connection limit 20;
alter role personal_ai_user set statement_timeout = '30s';
alter role personal_ai_user set idle_in_transaction_session_timeout = '60s';

-- Aucun lien d'appartenance entre les deux rôles.
select format('revoke %I from %I', r.rolname, m.rolname)
  from pg_auth_members am
  join pg_roles r on r.oid = am.roleid
  join pg_roles m on m.oid = am.member
 where r.rolname in ('personal_ai_migrator', 'personal_ai_user')
   and m.rolname in ('personal_ai_migrator', 'personal_ai_user') \gexec

-- ---------------------------------------------------------------------
-- Bases : production et test, toutes deux possédées par le migrator
-- ---------------------------------------------------------------------
select 'create database personal_ai_core owner personal_ai_migrator encoding ''UTF8'' template template0'
 where not exists (select 1 from pg_database where datname = 'personal_ai_core') \gexec
select 'create database personal_ai_core_test owner personal_ai_migrator encoding ''UTF8'' template template0'
 where not exists (select 1 from pg_database where datname = 'personal_ai_core_test') \gexec

\set db personal_ai_core
\ir 00_per_database.inc.sql
\set db personal_ai_core_test
\ir 00_per_database.inc.sql

\echo 'OK. Étape suivante : définir le mot de passe de personal_ai_migrator (\\password), puis MIGRATION_DATABASE_URL dans .env.'
