# universe_basic_lsp/graph_store.py
"""
Read/write the Neo4j graph database.
All Cypher queries live here — nothing else touches the DB.
"""

from __future__ import annotations
import logging
from neo4j import GraphDatabase

logger = logging.getLogger(__name__)


class GraphStore:

    def __init__(
        self,
        uri:  str = "bolt://localhost:7687",
        auth: tuple = ("neo4j", "pickbasic123"),
    ):
        self._driver = GraphDatabase.driver(uri, auth=auth)
        self._ensure_indexes()

    # ── Setup ─────────────────────────────────────────────────────────────────

    def _ensure_indexes(self) -> None:
        """Create uniqueness constraints once on first run."""
        with self._driver.session() as s:
            s.run("CREATE CONSTRAINT file_path IF NOT EXISTS "
                  "FOR (f:File) REQUIRE f.path IS UNIQUE")
            s.run("CREATE CONSTRAINT sub_name IF NOT EXISTS "
                  "FOR (s:Subroutine) REQUIRE s.name IS UNIQUE")

    def close(self) -> None:
        self._driver.close()

    # ── File ──────────────────────────────────────────────────────────────────

    def file_unchanged(self, path: str, file_hash: str) -> bool:
        """Return True if the file is already indexed with this exact hash."""
        with self._driver.session() as s:
            r = s.run(
                "MATCH (f:File {path:$p, hash:$h}) RETURN count(f) AS n",
                p=path, h=file_hash,
            )
            return r.single()["n"] > 0

    def upsert_file(self, path: str, file_hash: str) -> None:
        with self._driver.session() as s:
            s.run("""
                MERGE (f:File {path: $p})
                SET f.hash = $h, f.last_parsed = timestamp()
            """, p=path, h=file_hash)

    def delete_file_data(self, path: str) -> None:
        """Remove all nodes and edges that came from this file (for re-index)."""
        with self._driver.session() as s:
            # Delete subroutines defined in this file and their outgoing edges
            s.run("""
                MATCH (sub:Subroutine {file_path: $p})
                DETACH DELETE sub
            """, p=path)
            # Reset the file node hash so it gets re-parsed
            s.run("""
                MATCH (f:File {path: $p})
                REMOVE f.hash
            """, p=path)

    # ── Subroutines ───────────────────────────────────────────────────────────

    def upsert_subroutine(
        self, name: str, kind: str,
        file_path: str, line: int, param_count: int = 0,
    ) -> None:
        with self._driver.session() as s:
            s.run("""
                MERGE (sub:Subroutine {name: $name})
                SET sub.kind        = $kind,
                    sub.file_path   = $fp,
                    sub.start_line  = $line,
                    sub.param_count = $pc
                WITH sub
                MATCH (f:File {path: $fp})
                MERGE (f)-[:CONTAINS]->(sub)
            """, name=name.upper(), kind=kind, fp=file_path,
                 line=line, pc=param_count)

    # ── CALL edges ────────────────────────────────────────────────────────────

    def upsert_call_edge(
        self, caller: str, callee: str, line: int, arg_count: int = 0,
    ) -> None:
        """
        Create a CALLS relationship.
        If the callee doesn't exist yet we create a 'stub' node
        (no file_path). The resolution pass fills it in later.
        """
        with self._driver.session() as s:
            s.run("""
                MERGE (callee:Subroutine {name: $callee})
                WITH callee
                MERGE (caller:Subroutine {name: $caller})
                MERGE (caller)-[r:CALLS]->(callee)
                SET r.line      = $line,
                    r.arg_count = $argc
            """, callee=callee.upper(), caller=caller.upper(),
                 line=line, argc=arg_count)

    # ── $INCLUDE edges ────────────────────────────────────────────────────────

    def upsert_include_edge(
        self, from_file: str, target_path: str, line: int,
    ) -> None:
        with self._driver.session() as s:
            s.run("""
                MERGE (inc:Include {path: $tp})
                WITH inc
                MATCH (f:File {path: $ff})
                MERGE (f)-[r:INCLUDES]->(inc)
                SET r.line = $line
            """, tp=target_path, ff=from_file, line=line)

    # ── Resolution pass ───────────────────────────────────────────────────────

    def resolve_stubs(self) -> int:
        """
        Link stub Subroutine nodes (no file_path) to real File nodes.
        In PickBasic the file name almost always matches the subroutine name.
        Returns count of stubs resolved.
        """
        resolved = 0
        with self._driver.session() as s:
            # Find all stubs
            stubs = [
                r["name"] for r in s.run("""
                    MATCH (sub:Subroutine)
                    WHERE sub.file_path IS NULL
                    RETURN sub.name AS name
                """)
            ]
            for name in stubs:
                # Look for a File whose path contains the subroutine name
                # e.g. VALIDATE.CUSTOMER matches ORDERS/VALIDATE.CUSTOMER.bas
                r = s.run("""
                    MATCH (f:File)
                    WHERE f.path CONTAINS $name
                    RETURN f.path AS path
                    LIMIT 1
                """, name=name)
                row = r.single()
                if row:
                    s.run("""
                        MATCH (sub:Subroutine {name: $name})
                        SET sub.file_path = $path
                    """, name=name, path=row["path"])
                    resolved += 1

        logger.info("Resolved %d stubs", resolved)
        return resolved

    # ── LSP Query API ─────────────────────────────────────────────────────────

    def find_definition(self, name: str) -> dict | None:
        """
        Given a subroutine/function name, return its file and line.
        Called by the LSP 'Go to Definition' handler.
        """
        with self._driver.session() as s:
            r = s.run("""
                MATCH (sub:Subroutine {name: $name})
                WHERE sub.file_path IS NOT NULL
                RETURN sub.file_path AS file_path,
                       sub.start_line AS start_line
                LIMIT 1
            """, name=name.upper())
            row = r.single()
            return dict(row) if row else None

    def find_all_callers(self, name: str) -> list[dict]:
        """
        Find everything that calls this subroutine.
        Called by the LSP 'Find References' handler.
        """
        with self._driver.session() as s:
            results = s.run("""
                MATCH (caller:Subroutine)-[r:CALLS]->(callee:Subroutine {name: $name})
                RETURN caller.name      AS caller_name,
                       caller.file_path AS file_path,
                       r.line           AS line
            """, name=name.upper())
            return [dict(r) for r in results]

    def find_call_chain(self, name: str, max_hops: int = 5) -> list[dict]:
        """
        Multi-hop impact analysis: who calls X, who calls that, etc.
        """
        with self._driver.session() as s:
            results = s.run("""
                MATCH path = (root:Subroutine {name: $name})
                             <-[:CALLS*1..$hops]-(dependent)
                RETURN dependent.name      AS name,
                       dependent.file_path AS file_path,
                       length(path)        AS hops
                ORDER BY hops
            """, name=name.upper(), hops=max_hops)
            return [dict(r) for r in results]

    def find_dead_code(self) -> list[dict]:
        """Subroutines that nobody calls."""
        with self._driver.session() as s:
            results = s.run("""
                MATCH (sub:Subroutine)
                WHERE NOT ()-[:CALLS]->(sub)
                  AND sub.file_path IS NOT NULL
                  AND NOT sub.name ENDS WITH '__MAIN__'
                RETURN sub.name      AS name,
                       sub.file_path AS file_path,
                       sub.start_line AS line
            """)
            return [dict(r) for r in results]