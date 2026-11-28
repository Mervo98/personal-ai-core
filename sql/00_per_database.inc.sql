-- Inclus par 00_roles_superuser.sql avec :db positionné. Ne pas lancer seul.
\connect :db

alter database :"db" owner to personal_ai_migrator;
revoke all on database :"db" from public;
grant connect on database :"db" to personal_ai_migrator;
grant connect on database :"db" to personal_ai_user;
alter database :"db" set search_path = app, extensions;

-- public : plus personne n'y crée d'objet, sauf le migrator (table alembic_version).
alter schema public owner to personal_ai_migrator;
revoke all on schema public from public;

-- Extensions dans un schéma dédié, utilisable mais non modifiable par l'API.
create schema if not exists extensions authorization personal_ai_migrator;
revoke all on schema extensions from public;
grant usage on schema extensions to personal_ai_user;
create extension if not exists pgcrypto with schema extensions;
create extension if not exists citext with schema extensions;
