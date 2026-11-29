"""Discuter avec l'assistant en ligne de commande (ARCHITECTURE.md §15).

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m cli.chat --email moi@example.org "ma question"
    ../.venv/bin/python -m cli.chat --email moi@example.org            # mode conversation
    ../.venv/bin/python -m cli.chat --email moi@example.org --list     # conversations récentes
    ../.venv/bin/python -m cli.chat --email moi@example.org --conversation <id> "suite"

La réponse s'affiche au fil de l'eau, précédée du statut des outils appelés.
"""
import argparse
import sys
import time
from uuid import UUID

from sqlalchemy import text

_TOOL_ICONS = {
    "knowledge.search": "\033[36m  🔍 Recherche",
    "knowledge.import_url": "\033[36m  📥 Import",
    "memory.save": "\033[33m  💾 Mémorisation",
    "memory.recall": "\033[33m  🧠 Rappel",
    "memory.list": "\033[33m  📋 Souvenirs",
    "shell.execute": "\033[35m  ⚡ Exécution",
}


def _on_tool(name: str, args: dict) -> None:
    icon_prefix = _TOOL_ICONS.get(name, f"\033[37m  🔧 {name}")
    detail = ""
    if name == "knowledge.search":
        detail = f" : {args.get('query', '')[:60]}"
    elif name == "memory.recall":
        detail = f" : {args.get('query', '')[:60]}"
    elif name == "shell.execute":
        detail = f" : {args.get('command', '')[:60]}"
    elif name == "knowledge.import_url":
        detail = f" : {args.get('url', '')[:60]}"
    elif name == "memory.save":
        detail = f" ({args.get('kind', 'fact')})"
    print(f"{icon_prefix}{detail}\033[0m", flush=True)


def _print_sources(ans) -> None:
    if ans.sources:
        print("\nSources :")
        for s in ans.sources:
            print(f"  [{s.number}] {s.title} — fragment {s.chunk_index} (pertinence {s.score:.2f})")
    elif ans.search_status == "not_called":
        pass
    elif ans.search_status != "succeeded":
        print("\n(Recherche dans les documents indisponible : réponse sans sources.)")
    else:
        print("\n(Aucun document pertinent trouvé.)")


def ask(engine, user_id, question, conversation_id):
    from orchestrator.chat import answer

    t0 = time.perf_counter()
    ans = answer(engine, user_id, question, conversation_id,
                 on_token=lambda tok: print(tok, end="", flush=True),
                 on_tool=_on_tool)
    print()
    _print_sources(ans)
    speed = ans.timings.get("predicted_per_second")
    n_tools = len(ans.tool_calls_info)
    stats = f"{time.perf_counter() - t0:.0f} s"
    if speed:
        stats += f", {speed:.1f} tok/s"
    if n_tools:
        stats += f", {n_tools} outil(s)"
    print(f"\n({stats} — conversation {ans.conversation_id})")
    return ans.conversation_id


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cli.chat")
    p.add_argument("--email", required=True)
    p.add_argument("--conversation", type=UUID)
    p.add_argument("--list", action="store_true", help="lister les conversations récentes")
    p.add_argument("question", nargs="?")
    args = p.parse_args(argv)

    from cli.admin import AdminError, admin_engine
    from cli.ingest import resolve_user
    from database.session import get_engine, user_session
    from orchestrator.llm import LLMError

    try:
        adm = admin_engine()
        try:
            user_id = resolve_user(adm, args.email)
        finally:
            adm.dispose()
        engine = get_engine()

        if args.list:
            with user_session(user_id, engine) as s:
                rows = s.execute(text(
                    "select c.id, c.updated_at, count(m.id), c.title from app.conversations c "
                    "left join app.messages m on m.conversation_id = c.id "
                    "group by c.id order by c.updated_at desc limit 20")).all()
            for cid, updated, n, title in rows:
                print(f"{cid}  {updated:%Y-%m-%d %H:%M}  {n:3} msg  {title}")
            return 0

        conv = args.conversation
        if args.question:
            ask(engine, user_id, args.question, conv)
            return 0

        print("Mode conversation. Ligne vide ou Ctrl-D pour quitter.")
        while True:
            try:
                q = input("\nVous > ").strip()
            except EOFError:
                break
            if not q:
                break
            print()
            conv = ask(engine, user_id, q, conv)
    except (AdminError, LLMError, LookupError, ValueError) as exc:
        print(f"\nErreur : {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrompu.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
