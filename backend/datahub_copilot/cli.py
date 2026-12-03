"""Command-line interface.

datahub-copilot index            build (or rebuild) the vector index
datahub-copilot serve            start the API + web UI
datahub-copilot ask "question"   one-shot question in the terminal
datahub-copilot retrieve "text"  show what the retriever finds
"""

from __future__ import annotations

import argparse
import logging
import sys


def _settings(args):
    from .config import Settings

    overrides = {}
    if getattr(args, "backend", None):
        overrides["llm_backend"] = args.backend
    if getattr(args, "adapter", None):
        overrides["adapter_path"] = args.adapter
    return Settings(**overrides)


def cmd_index(args) -> None:
    from .catalog import Catalog
    from .index import CachedEmbedder, VectorIndex, make_embedder

    settings = _settings(args)
    catalog = Catalog.load(settings.data_dir)
    print(f"Catalog ({settings.data_source}): {catalog.stats()}")
    index = VectorIndex(
        settings.resolved_index_dir,
        CachedEmbedder(
            make_embedder(settings.embedding_model, settings.embedding_device), settings.embedding_cache_dir
        ),
        catalog,
    )
    if index.is_built() and not args.force:
        print(f"Index already up to date in {settings.resolved_index_dir} (use --force to rebuild).")
        return
    counts = index.build()
    print(f"Index written to {settings.resolved_index_dir}: {counts}")


def cmd_serve(args) -> None:
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(_settings(args)), host=args.host, port=args.port)


def cmd_ask(args) -> None:
    from .pipeline import ChatOptions, DataHubCopilot
    from .prompting import ChatMessage

    engine = DataHubCopilot.from_settings(_settings(args))
    options = ChatOptions(use_rag=not args.no_rag, use_adapter=engine.llm.has_adapter)
    for event in engine.chat([ChatMessage("user", args.question)], options):
        if event["type"] == "sources" and args.show_sources:
            for item in event["items"]:
                print(
                    f"  [{item['origin']:<9}] {item['kind']:<8} {item['title']}  ({item['score']})",
                    file=sys.stderr,
                )
        elif event["type"] == "token":
            print(event["text"], end="", flush=True)
    print()


def cmd_retrieve(args) -> None:
    from .pipeline import DataHubCopilot

    engine = DataHubCopilot.from_settings(_settings(args))
    result = engine.retrieve(args.query)
    print("Entities:", {k: v for k, v in result.entities.summary().items() if v})
    for item in result.items:
        print(f"  [{item.origin:<9}] {item.kind:<8} {item.title}  ({item.score:.3f})")
    if args.context:
        print("\n" + result.context)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(
        prog="datahub-copilot", description="DataHub Copilot - DataHub business-rule copilot"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("index", help="build the vector index")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("serve", help="run the API and web UI")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--backend", choices=["mock", "hf"])
    p.add_argument("--adapter")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("ask", help="ask a question")
    p.add_argument("question")
    p.add_argument("--backend", choices=["mock", "hf"])
    p.add_argument("--adapter")
    p.add_argument("--no-rag", action="store_true")
    p.add_argument("--show-sources", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("retrieve", help="inspect retrieval results")
    p.add_argument("query")
    p.add_argument("--context", action="store_true", help="print the rendered prompt context")
    p.set_defaults(func=cmd_retrieve)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
