# universe_basic_lsp/graph_extractor.py
"""
Extract cross-file dependency edges from a parsed Tree.
Produces a GraphPayload — the input to GraphStore.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from tree_sitter import Node, Tree


# ─── Data classes that describe what we found ────────────────────────────────

@dataclass
class Declares:
    """A subroutine or function defined in this file."""
    name: str
    kind: str        # "SUBROUTINE" or "FUNCTION" or "PROGRAM"
    line: int
    param_count: int = 0

@dataclass
class CallEdge:
    """CALL X found inside a subroutine."""
    caller: str      # name of the subroutine that contains the CALL
    callee: str      # name being called  (may not exist yet — a stub)
    line: int
    arg_count: int = 0

@dataclass
class IncludeEdge:
    """$INCLUDE Y found in this file."""
    from_file: str   # relative path of the file that contains $INCLUDE
    target_path: str # the path/name after $INCLUDE
    line: int

@dataclass
class GraphPayload:
    file_path: str
    declares: list[Declares]     = field(default_factory=list)
    calls:    list[CallEdge]     = field(default_factory=list)
    includes: list[IncludeEdge]  = field(default_factory=list)


# ─── Helpers (same pattern as analyzer.py) ────────────────────────────────────

def _find_child(node: Node, type_name: str) -> Node | None:
    for child in node.children:
        if child.type == type_name:
            return child
    return None

def _find_children(node: Node, type_name: str) -> list[Node]:
    return [c for c in node.children if c.type == type_name]


# ─── Pre-scan helper ──────────────────────────────────────────────────────────

def _find_primary_scope(root_node: Node) -> str:
    """
    Pre-scan the tree to find the first subroutine/function/program declaration.

    WHY THIS EXISTS:
    In PickBasic, `subroutine_statement` is only the declaration LINE
    (e.g. "SUBROUTINE BFSS3712A"), NOT a block node that wraps the body.
    The body is made of sibling nodes AFTER the declaration, not children of it.
    So push/pop scope tracking on the declaration node doesn't work —
    the scope gets pushed then immediately popped before any CALL nodes are visited.

    Fix: pre-scan once to find the declared name, then use it as scope
    for the entire file. PickBasic convention is one subroutine per file.
    """
    def search(node: Node) -> str | None:
        if node.type in ("subroutine_statement", "function_statement", "program_statement"):
            name_node = _find_child(node, "identifier")
            if name_node:
                return name_node.text.decode().upper()
        for child in node.children:
            result = search(child)
            if result:
                return result
        return None

    return search(root_node) or "__MAIN__"


# ─── Main walker ──────────────────────────────────────────────────────────────

def extract_graph_payload(file_path: str, tree: Tree) -> GraphPayload:
    payload = GraphPayload(file_path=file_path)

    # Pre-scan: find the declared subroutine/function name for this file.
    # This is used as the caller name for all CALL statements in the file.
    primary_scope = _find_primary_scope(tree.root_node)

    def walk(node: Node) -> None:
        # ── Declarations ──────────────────────────────────────────────────────
        if node.type in ("subroutine_statement", "function_statement", "program_statement"):
            name_node = _find_child(node, "identifier")
            if name_node:
                name = name_node.text.decode().upper()
                kind = {
                    "subroutine_statement": "SUBROUTINE",
                    "function_statement":   "FUNCTION",
                    "program_statement":    "PROGRAM",
                }[node.type]

                param_count = 0
                param_list = _find_child(node, "parameter_list")
                if param_list:
                    param_count = len(_find_children(param_list, "identifier"))

                payload.declares.append(Declares(
                    name=name,
                    kind=kind,
                    line=node.start_point.row,
                    param_count=param_count,
                ))

        # ── CALL statements ───────────────────────────────────────────────────
        elif node.type == "call_statement":
            name_node = _find_child(node, "identifier")
            if name_node:
                callee    = name_node.text.decode().upper()
                arg_list  = _find_child(node, "argument_list")
                arg_count = len(arg_list.children) if arg_list else 0

                payload.calls.append(CallEdge(
                    caller=primary_scope,   # always the file's declared subroutine name
                    callee=callee,
                    line=node.start_point.row,
                    arg_count=arg_count,
                ))

        # ── $INCLUDE directives ───────────────────────────────────────────────
        elif node.type == "compiler_directive":
            raw   = node.text.decode().strip()
            upper = raw.upper()
            if upper.startswith("$INCLUDE"):
                parts = raw.split()
                if len(parts) >= 2:
                    target = " ".join(parts[1:])
                    payload.includes.append(IncludeEdge(
                        from_file=file_path,
                        target_path=target,
                        line=node.start_point.row,
                    ))

        # ── Recurse into children ─────────────────────────────────────────────
        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return payload