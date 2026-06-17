# universe_basic_lsp/workspace_indexer.py
"""
Index an entire workspace directory into Neo4j.
Run this once (or re-run on demand) to build the cross-file graph.
"""

from __future__ import annotations
import hashlib
import logging
import os
from pathlib import Path

from .parser import create_parser
from .graph_extractor import extract_graph_payload
from .graph_store import GraphStore

logger = logging.getLogger(__name__)

# File extensions treated as PickBasic source
PICKBASIC_EXTENSIONS = {".bas", ".b", ".sub", ".fn", ".subroutine", ".function"}


def index_workspace(root_dir: str, store: GraphStore) -> dict:
    """
    Walk root_dir, parse every PickBasic file, write to Neo4j.
    Returns a summary dict: {parsed, skipped, errors}
    """
    parser   = create_parser()
    root     = Path(root_dir).resolve()
    stats    = {"parsed": 0, "skipped": 0, "errors": 0}

    all_files = [
        Path(dirpath) / fname
        for dirpath, _, filenames in os.walk(root)
        for fname in filenames
        if Path(fname).suffix.lower() in PICKBASIC_EXTENSIONS
    ]

    logger.info("Found %d PickBasic files in %s", len(all_files), root)
    print(f"Found {len(all_files)} PickBasic files...")

    for abs_path in all_files:
        rel_path = str(abs_path.relative_to(root))   # e.g. "ORDERS/PROCESS.ORDER.bas"

        try:
            source    = abs_path.read_bytes()
            file_hash = hashlib.sha256(source).hexdigest()

            # ── Skip if unchanged ──────────────────────────────────────────────
            if store.file_unchanged(rel_path, file_hash):
                stats["skipped"] += 1
                continue

            # ── Delete stale data for this file (re-index) ────────────────────
            store.delete_file_data(rel_path)

            # ── Parse ─────────────────────────────────────────────────────────
            tree    = parser.parse(source)
            payload = extract_graph_payload(rel_path, tree)

            # ── Write to Neo4j ────────────────────────────────────────────────
            store.upsert_file(rel_path, file_hash)

            for decl in payload.declares:
                store.upsert_subroutine(
                    name=decl.name, kind=decl.kind,
                    file_path=rel_path, line=decl.line,
                    param_count=decl.param_count,
                )

            for call in payload.calls:
                store.upsert_call_edge(
                    caller=call.caller, callee=call.callee,
                    line=call.line, arg_count=call.arg_count,
                )

            for inc in payload.includes:
                store.upsert_include_edge(
                    from_file=inc.from_file,
                    target_path=inc.target_path,
                    line=inc.line,
                )

            stats["parsed"] += 1
            print(f"  ✓ {rel_path}  "
                  f"[{len(payload.declares)} decl, "
                  f"{len(payload.calls)} calls, "
                  f"{len(payload.includes)} includes]")

        except Exception as exc:
            stats["errors"] += 1
            logger.error("Error indexing %s: %s", rel_path, exc)
            print(f"  ✗ {rel_path}: {exc}")

    # ── Resolution pass ───────────────────────────────────────────────────────
    print("\nResolving cross-file references...")
    resolved = store.resolve_stubs()
    print(f"Resolved {resolved} cross-file dependencies.")

    print(f"\nDone. parsed={stats['parsed']}  "
          f"skipped={stats['skipped']}  errors={stats['errors']}")
    return stats


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) < 2:
        print("Usage: python -m universe_basic_lsp.workspace_indexer <directory>")
        sys.exit(1)

    directory = sys.argv[1]
    store     = GraphStore()

    try:
        index_workspace(directory, store)
    finally:
        store.close()