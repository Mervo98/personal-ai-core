"""Phase 1 : schéma app, RLS par utilisateur, privilèges de l'API.

Revision ID: 0001_phase1
Revises:
Create Date: 2026-11-28

Voir ARCHITECTURE.md §3 (rôles), §4 (schéma et RLS), §5 (chiffrement).
Prérequis (sql/00_roles_superuser.sql, exécuté par postgres) :
  - rôles personal_ai_migrator et personal_ai_user ;
  - base possédée par personal_ai_migrator ;
  - schéma `extensions` avec citext et pgcrypto.
"""
from alembic import context, op

revision = "0001_phase1"
down_revision = None
branch_labels = None
depends_on = None

API = "personal_ai_user"
MIGRATOR = "personal_ai_migrator"

# Tables métier, toutes avec user_id, RLS activée et forcée.
TENANT_TABLES = (
    "conversations",
    "messages",
    "memories",
    "documents",
    "secrets",
    "tool_calls",
    "audit_log",
)

PRECHECK = f"""
do $$
begin
  if current_user <> '{MIGRATOR}' then
    raise exception 'Migration à exécuter avec {MIGRATOR} (actuel : %)', current_user;
  end if;
  if not exists (select 1 from pg_roles where rolname = '{API}') then
    raise exception 'Rôle {API} absent : exécuter sql/00_roles_superuser.sql';
  end if;
  if not exists (select 1 from pg_extension where extname = 'citext') then
    raise exception 'Extension citext absente : exécuter sql/00_roles_superuser.sql';
  end if;
  if not exists (select 1 from pg_extension where extname = 'pgcrypto') then
    raise exception 'Extension pgcrypto absente : exécuter sql/00_roles_superuser.sql';
  end if;
end $$;
"""

SCHEMA = f"""
create schema app;
revoke all on schema app from public;
grant usage on schema app to {API};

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
grant execute on function app.current_user_id() to {API};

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
  metadata        jsonb not null default '{{}}'::jsonb check (jsonb_typeof(metadata) = 'object'),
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
  sha256       text not null check (sha256 ~ '^[0-9a-f]{{64}}$'),
  size_bytes   bigint not null check (size_bytes >= 0),
  storage_path text not null check (storage_path !~ '(^/|\\.\\.)'),
  status       app.document_status not null default 'pending',
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (user_id, sha256)
);

-- Secrets chiffrés côté application (AES-256-GCM). Jamais de clair en base.
create table app.secrets (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references app.users(id) on delete cascade,
  name        text not null check (name ~ '^[a-z][a-z0-9_.-]{{0,99}}$'),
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
  tool_name       text not null check (tool_name ~ '^[a-z][a-z0-9_.]{{1,63}}$'),
  arguments       jsonb not null default '{{}}'::jsonb check (jsonb_typeof(arguments) = 'object'),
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
  action      text not null check (action ~ '^[a-z][a-z0-9_.]{{1,99}}$'),
  target_type text,
  target_id   uuid,
  details     jsonb not null default '{{}}'::jsonb check (jsonb_typeof(details) = 'object'),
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
  for each row execute function app.set_updated_at();
"""


def _rls_sql() -> str:
    parts = [
        # users : chacun ne voit que sa ligne ; création/désactivation réservées au migrator.
        "alter table app.users enable row level security;",
        "alter table app.users force row level security;",
        f"create policy users_self on app.users to {API} "
        "using (id = app.current_user_id()) with check (id = app.current_user_id());",
        f"create policy users_admin on app.users to {MIGRATOR} using (true) with check (true);",
    ]
    for t in TENANT_TABLES:
        parts += [
            f"alter table app.{t} enable row level security;",
            f"alter table app.{t} force row level security;",
            f"create policy {t}_owner on app.{t} to {API} "
            "using (user_id = app.current_user_id()) "
            "with check (user_id = app.current_user_id());",
        ]
    return "\n".join(parts)


GRANTS = f"""
grant select on app.users to {API};
grant update (display_name) on app.users to {API};
grant select, insert, update, delete on
  app.conversations, app.messages, app.memories, app.documents, app.secrets
  to {API};
grant select, insert, update on app.tool_calls to {API};
grant select, insert on app.audit_log to {API};
"""


def upgrade() -> None:
    op.execute(PRECHECK)
    op.execute(SCHEMA)
    op.execute(_rls_sql())
    op.execute(GRANTS)


def downgrade() -> None:
    x = context.get_x_argument(as_dictionary=True)
    if x.get("allow_data_loss") != "yes":
        op.execute(
            """
            do $$
            begin
              if exists (select 1 from app.users) then
                raise exception 'app.users contient des données : relancer avec -x allow_data_loss=yes';
              end if;
            end $$;
            """
        )
    op.execute("drop schema app cascade;")
