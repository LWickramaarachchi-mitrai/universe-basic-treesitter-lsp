from universe_basic_lsp.graph_store import GraphStore

store = GraphStore()

with store._driver.session() as s:

    print("=== CALL edges sample ===")
    rows = s.run("MATCH (a:Subroutine)-[r:CALLS]->(b:Subroutine) RETURN a.name AS caller, a.file_path AS cfp, b.name AS callee, b.file_path AS bfp LIMIT 15")
    for row in rows:
        print("  ", row["caller"], "(", row["cfp"], ")  ->  ", row["callee"], "(", row["bfp"], ")")

    print()
    print("=== Stubs - subroutines with no file_path ===")
    rows = s.run("MATCH (s:Subroutine) WHERE s.file_path IS NULL RETURN s.name AS name LIMIT 30")
    for row in rows:
        print(" ", row["name"])

    print()
    print("=== BFSS3725 node ===")
    row = s.run("MATCH (s:Subroutine) WHERE s.name = 'BFSS3725' RETURN s.name AS name, s.file_path AS fp").single()
    print("  ", dict(row) if row else "NOT FOUND")

    print()
    print("=== Sample file paths in graph ===")
    rows = s.run("MATCH (f:File) RETURN f.path AS p ORDER BY f.path LIMIT 15")
    for row in rows:
        print("  ", row["p"])

store.close()
