-- =====================================================================
-- Phase 2 : extension pgvector (ARCHITECTURE.md §12). Superuser postgres.
--
-- Prérequis (root) :  apt-get install -y postgresql-16-pgvector
--   (aucun redémarrage de PostgreSQL nécessaire)
-- Exécution (les fichiers de /opt/cyber-ai ne sont pas lisibles par postgres) :
--   install -d -m 755 /tmp/pai-sql && install -m 644 /opt/cyber-ai/sql/02_pgvector_superuser.sql /tmp/pai-sql/
--   sudo -u postgres psql -v ON_ERROR_STOP=1 -f /tmp/pai-sql/02_pgvector_superuser.sql
--   rm -rf /tmp/pai-sql
-- Retour arrière (après alembic downgrade 0002_admin_audit) :
--   dans chaque base : drop extension vector;
-- =====================================================================
\set ON_ERROR_STOP on

select current_setting('is_superuser') = 'on' as is_superuser \gset
\if :is_superuser
\else
  \echo 'ERREUR : ce script doit être exécuté par un superuser (postgres).'
  \quit
\endif

\connect personal_ai_core
create extension if not exists vector with schema extensions;
select extversion as vector_version from pg_extension where extname = 'vector';

\connect personal_ai_core_test
create extension if not exists vector with schema extensions;

\echo 'OK : pgvector installé dans personal_ai_core et personal_ai_core_test.'
