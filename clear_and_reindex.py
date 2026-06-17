"""
Clear Neo4j and re-index from the common root directory.
Paths will be stored as e.g.:
  SCRART\PROGRAMS\DEVLIB\BFSS3712A.bas
  SCRART\PROGRAMS\CBP\BFSS3725.bas
  Insurance\PROGRAMS\DEVLIB\BFSS1826A.bas
This lets cross-directory queries use CONTAINS "DEVLIB" / CONTAINS "CBP" etc.
"""
from universe_basic_lsp.graph_store import GraphStore
from universe_basic_lsp.workspace_indexer import index_workspace

# ── Step 1: clear everything ──────────────────────────────────────────────────
print("Clearing Neo4j graph...")
store = GraphStore()
with store._driver.session() as s:
    s.run("MATCH (n) DETACH DELETE n")
print("Graph cleared.")
print()

# ── Step 2: re-index from the common root ─────────────────────────────────────
# Using the parent of SCRART and Insurance so relative paths include folder names.
common_root = r"C:\Users\lwickramaarachchi\Documents\govenence\code\code"
print(f"Indexing from common root: {common_root}")
print("(Covers: SCRART, Insurance, BEDS, Collection Invoicing, Standing Orders)")
print()

index_workspace(common_root, store)
store.close()
