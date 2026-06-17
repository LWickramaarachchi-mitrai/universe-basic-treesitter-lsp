from universe_basic_lsp.graph_store import GraphStore
store = GraphStore()   # connects to Docker Neo4j

store.upsert_file("test.bas", "abc123")
store.upsert_subroutine("PROCESS.ORDER", "SUBROUTINE", "test.bas", 1)
store.upsert_call_edge("PROCESS.ORDER", "VALIDATE.CUSTOMER", 4)

result = store.find_definition("VALIDATE.CUSTOMER")
print(result)   # None — stub not resolved yet, no fileneo4j

