-- GÉNÉRÉ par : alembic upgrade head --sql (ne pas éditer à la main)
-- Source de vérité : backend/migrations/versions/0001_phase1.py
-- Pour relecture uniquement. L'application se fait via Alembic avec personal_ai_migrator.
BEGIN;

CREATE TABLE public.alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_phase1

do $$
begin
  if current_user <> 'personal_ai_migrator' then
    raise exception 'Migration à exécuter avec personal_ai_migrator (actuel : %)', current_user;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'personal_ai_user') then
    raise exception 'Rôle personal_ai_user absent : exécuter sql/00_roles_superuser.sql';
  end if;
  if not exists (select 1 from pg_extension where extname = 'citext') then
    raise exception 'Extension citext absente : exécuter sql/00_roles_superuser.sql';
  end if;
  if not exists (select 1 from pg_extension where extname = 'pgcrypto') then
    raise exception 'Extension pgcrypto absente : exécuter sql/00_roles_superuser.sql';
  end if;
end $$;;

create schema app;
revoke all on schema app from public;
grant usage on schema app to personal_ai_user;

-- Utilisateur courant, positionné par l'API via set_config('app.user_id', ..., true).
create function app.current_user_id() returns uuid
  language sql stable parallel safe
  set search_path = pg_catalog
as $$ select nullif(current_setting('app.user_id', true), '')::uuid $$;

create function app.set_updated_at() returns trigger
  language plpgsql
  set search_path = pg_catalog
as $$ begin new.updated_at := now(); return new; end $$;

revoke all on function app.current_user_id() from public;
revoke all on function app.set_updated_at() from public;
grant execute on function app.current_user_id() to personal_ai_user;

create type app.message_role as enum ('system', 'user', 'assistant', 'tool');
create type app.tool_call_status as enum ('pending', 'running', 'succeeded', 'failed', 'rejected');
create type app.document_status as enum ('pending', 'ingested', 'failed');
create type app.memory_kind as enum ('fact', 'preference', 'instruction', 'summary');

create table app.users (
  id            uuid primary key default gen_random_uuid(),
  email         extensions.citext not null unique,
  display_name  text not null check (length(display_name) between 1 and 200),
  is_active     boolean not null default true,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create table app.conversations (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references app.users(id) on delete cascade,
  title       text check (length(title) <= 500),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  archived_at timestamptz,
  unique (id, user_id)
);
create index conversations_user_updated_idx on app.conversations (user_id, updated_at desc);

create table app.messages (
  id              uuid primary key default gen_random_uuid(),
  conversation_id uuid not null,
  user_id         uuid not null,
  role            app.message_role not null,
  content         text not null,
  metadata        jsonb not null default '{}'::jsonb check (jsonb_typeof(metadata) = 'object'),
  token_count     integer check (token_count >= 0),
  created_at      timestamptz not null default now(),
  unique (id, user_id),
  foreign key (conversation_id, user_id)
    references app.conversations (id, user_id) on delete cascade
);
create index messages_conversation_created_idx on app.messages (conversation_id, created_at);

create table app.memories (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references app.users(id) on delete cascade,
  kind              app.memory_kind not null,
  content           text not null check (length(content) between 1 and 10000),
  importance        smallint not null default 3 check (importance between 1 and 5),
  source_message_id uuid,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  expires_at        timestamptz,
  foreign key (source_message_id, user_id)
    references app.messages (id, user_id) on delete set null (source_message_id)
);
create index memories_user_kind_idx on app.memories (user_id, kind);

create table app.documents (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references app.users(id) on delete cascade,
  title        text not null check (length(title) between 1 and 500),
  source_uri   text,
  mime_type    text not null,
  sha256       text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  size_bytes   bigint not null check (size_bytes >= 0),
  storage_path text not null check (storage_path !~ '(^/|\.\.)'),
  status       app.document_status not null default 'pending',
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (user_id, sha256)
);

-- Secrets chiffrés côté application (AES-256-GCM). Jamais de clair en base.
create table app.secrets (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references app.users(id) on delete cascade,
  name        text not null check (name ~ '^[a-z][a-z0-9_.-]{0,99}$'),
  ciphertext  bytea not null check (length(ciphertext) >= 16),
  nonce       bytea not null check (length(nonce) = 12),
  key_version smallint not null check (key_version >= 1),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  unique (user_id, name)
);

-- Journal des outils typés appelés par l'orchestrateur (le modèle n'exécute jamais de SQL).
create table app.tool_calls (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references app.users(id) on delete cascade,
  conversation_id uuid,
  message_id      uuid,
  tool_name       text not null check (tool_name ~ '^[a-z][a-z0-9_.]{1,63}$'),
  arguments       jsonb not null default '{}'::jsonb check (jsonb_typeof(arguments) = 'object'),
  result          jsonb,
  status          app.tool_call_status not null default 'pending',
  error           text,
  started_at      timestamptz not null default now(),
  finished_at     timestamptz,
  check (finished_at is null or finished_at >= started_at),
  foreign key (conversation_id, user_id)
    references app.conversations (id, user_id) on delete cascade,
  foreign key (message_id, user_id)
    references app.messages (id, user_id) on delete set null (message_id)
);
create index tool_calls_user_started_idx on app.tool_calls (user_id, started_at desc);

-- Journal d'audit en ajout seul pour l'API.
create table app.audit_log (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references app.users(id) on delete cascade,
  action      text not null check (action ~ '^[a-z][a-z0-9_.]{1,99}$'),
  target_type text,
  target_id   uuid,
  details     jsonb not null default '{}'::jsonb check (jsonb_typeof(details) = 'object'),
  created_at  timestamptz not null default now()
);
create index audit_log_user_created_idx on app.audit_log (user_id, created_at desc);

create trigger users_updated_at before update on app.users
  for each row execute function app.set_updated_at();
create trigger conversations_updated_at before update on app.conversations
  for each row execute function app.set_updated_at();
create trigger memories_updated_at before update on app.memories
  for each row execute function app.set_updated_at();
create trigger documents_updated_at before update on app.documents
  for each row execute function app.set_updated_at();
create trigger secrets_updated_at before update on app.secrets
  for each row execute function app.set_updated_at();;

alter table app.users enable row level security;
alter table app.users force row level security;
create policy users_self on app.users to personal_ai_user using (id = app.current_user_id()) with check (id = app.current_user_id());
create policy users_admin on app.users to personal_ai_migrator using (true) with check (true);
alter table app.conversations enable row level security;
alter table app.conversations force row level security;
create policy conversations_owner on app.conversations to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.messages enable row level security;
alter table app.messages force row level security;
create policy messages_owner on app.messages to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.memories enable row level security;
alter table app.memories force row level security;
create policy memories_owner on app.memories to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.documents enable row level security;
alter table app.documents force row level security;
create policy documents_owner on app.documents to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.secrets enable row level security;
alter table app.secrets force row level security;
create policy secrets_owner on app.secrets to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.tool_calls enable row level security;
alter table app.tool_calls force row level security;
create policy tool_calls_owner on app.tool_calls to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());
alter table app.audit_log enable row level security;
alter table app.audit_log force row level security;
create policy audit_log_owner on app.audit_log to personal_ai_user using (user_id = app.current_user_id()) with check (user_id = app.current_user_id());;

grant select on app.users to personal_ai_user;
grant update (display_name) on app.users to personal_ai_user;
grant select, insert, update, delete on
  app.conversations, app.messages, app.memories, app.documents, app.secrets
  to personal_ai_user;
grant select, insert, update on app.tool_calls to personal_ai_user;
grant select, insert on app.audit_log to personal_ai_user;;

INSERT INTO public.alembic_version (version_num) VALUES ('0001_phase1') RETURNING public.alembic_version.version_num;

COMMIT;

