"""
visualizer_app.py
Interactive Pick BASIC AST / ASG visualizer — stdlib HTTP server.

Endpoints
---------
GET  /              -> serves visualizer_frontend.html
POST /api/ast       -> {"code": "..."} -> {"tree": <nested dict>}
POST /api/asg       -> {"code": "..."} -> {"nodes": [...], "edges": [...], "errors": [...]}
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

# ── bootstrap path so imports work when run from anywhere ─────────────────────
REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

from universe_basic_lsp.parser import create_parser
from universe_basic_lsp.analyzer import analyze

# lsprotocol SymbolKind values used by analyzer
# Module=2, Function=6, Variable=13, Constant=14, Array=23, Key=24
try:
    from lsprotocol import types as lsp_types
    _SK = lsp_types.SymbolKind
    _KIND_MAP = {
        _SK.Module:    "program",
        _SK.Function:  "function",
        _SK.Variable:  "variable",
        _SK.Constant:  "constant",
        _SK.Array:     "array",
        _SK.Key:       "label",
    }
except Exception:
    _KIND_MAP = {}

# ── category map (mirrors frontend CAT dict) ──────────────────────────────────
CAT = {
    "source_file": "root", "comment": "comment", "star_comment": "comment",
    "rem_comment": "comment",
    "statement_line": "stmtline", "label_line": "label",
    "statement_label": "label", "numeric_label": "label",
    "statement": "stmt", "program_statement": "decl",
    "subroutine_statement": "decl", "function_statement": "decl",
    "parameter_list": "decl", "assignment_statement": "assign",
    "print_statement": "io", "crt_statement": "io",
    "open_statement": "io", "read_statement": "io",
    "write_statement": "io", "readu_statement": "io",
    "readv_statement": "io", "readnext_statement": "io",
    "if_statement": "ctrl", "if_block": "ctrl",
    "for_statement": "ctrl", "loop_statement": "ctrl",
    "while_statement": "ctrl", "until_statement": "ctrl",
    "begin_case_statement": "ctrl", "case_clause": "ctrl",
    "locate_statement": "ctrl", "goto_statement": "ctrl",
    "gosub_statement": "ctrl", "return_statement": "ctrl",
    "continue_statement": "ctrl", "exit_statement": "ctrl",
    "call_statement": "call", "function_call": "call",
    "argument_list": "call", "perform_statement": "call",
    "equate_statement": "const", "equ_statement": "const",
    "dimension_statement": "const", "common_statement": "const",
    "mat_statement": "const", "dim_specifier": "const",
    "stop_statement": "end", "end_statement": "end",
    "compiler_directive": "directive", "include_directive": "directive",
    "primary_expression": "expr", "concatenation_expression": "expr",
    "comparison_expression": "expr", "arithmetic_expression": "expr",
    "lhs_expression": "expr", "print_list": "expr",
    "array_access": "array", "dynamic_array_access": "array",
    "identifier": "ident", "string": "string", "number": "number",
    "ERROR": "error",
}

# ── parser (shared, created once) ─────────────────────────────────────────────
_parser = create_parser()

# ── AST builder ───────────────────────────────────────────────────────────────

def _node_to_dict(node, src_bytes: bytes) -> dict:
    """Recursively convert a tree-sitter Node to a serialisable dict.

    Keys:
      n     node type string
      c     category (from CAT map)
      l     1-based line number
      t     source text for leaf nodes (truncated to 60 chars)
      kids  list of child dicts
    """
    ntype = node.type
    row = node.start_point[0] + 1  # 1-based
    d = {
        "n": ntype,
        "c": CAT.get(ntype, "other"),
        "l": row,
    }
    if node.child_count == 0:
        raw = src_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
        short = raw.strip().replace("\n", " ")
        d["t"] = short[:60] + ("..." if len(short) > 60 else "")
        d["kids"] = []
    else:
        d["t"] = ""
        # Only walk named children — matches tree-sitter CLI output exactly.
        # Anonymous nodes are punctuation tokens (=, ", THEN, END …) that the
        # parser emits but that carry no semantic value in an AST view.
        d["kids"] = [_node_to_dict(ch, src_bytes) for ch in node.children if ch.is_named]
    return d


def build_ast(code: str) -> dict:
    # The grammar requires a trailing newline for end_statement (and several
    # other rules) to match correctly.  Without it, a bare "END" at EOF
    # produces an ERROR node instead of end_statement.
    if not code.endswith("\n"):
        code = code + "\n"
    src_bytes = code.encode("utf-8")
    tree = _parser.parse(src_bytes)
    return {"tree": _node_to_dict(tree.root_node, src_bytes)}


# ── ASG builder ───────────────────────────────────────────────────────────────

def _find_first_child(node, type_name: str):
    for ch in node.children:
        if ch.type == type_name:
            return ch
    return None


def _find_all_children(node, type_name: str):
    return [ch for ch in node.children if ch.type == type_name]


def _text(node, src_bytes: bytes) -> str:
    return src_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace").strip()


def _collect_identifiers(node, src_bytes: bytes, result: list[str]) -> None:
    """Recursively collect all identifier texts under node."""
    if node.type == "identifier":
        t = _text(node, src_bytes).upper()
        if t:
            result.append(t)
    for ch in node.children:
        _collect_identifiers(ch, src_bytes, result)


def _find_enclosing_scope(node) -> str | None:
    """Walk up the tree to find a subroutine/function/program name."""
    cur = node.parent
    while cur is not None:
        for ch in cur.children:
            if ch.type in ("subroutine_statement", "function_statement", "program_statement"):
                id_node = _find_first_child(ch, "identifier")
                if id_node:
                    return id_node.type  # we'll fix below
        cur = cur.parent
    return None


def _enclosing_scope_name(node, src_bytes: bytes) -> str:
    """Walk up the tree to find enclosing subroutine/function/program name."""
    cur = node.parent
    while cur is not None:
        for ch in cur.children:
            if ch.type in ("subroutine_statement", "function_statement", "program_statement"):
                id_node = _find_first_child(ch, "identifier")
                if id_node:
                    return _text(id_node, src_bytes).upper()
        cur = cur.parent
    return "__MAIN__"


def _walk_for_flow(node, src_bytes: bytes,
                   nodes_map: dict, edges_list: list,
                   edge_set: set) -> None:
    """Recursively walk tree collecting control-flow and data-flow edges."""
    ntype = node.type

    if ntype == "goto_statement":
        # target: first identifier child
        id_node = _find_first_child(node, "identifier") or _find_first_child(node, "numeric_label")
        if id_node:
            target = _text(id_node, src_bytes).upper()
            source = _enclosing_scope_name(node, src_bytes)
            line = node.start_point[0] + 1
            _ensure_node(nodes_map, target, "label", line)
            _ensure_node(nodes_map, source, "program", 0)
            key = (source, target, "goto")
            if key not in edge_set:
                edge_set.add(key)
                edges_list.append({"source": source, "target": target, "type": "goto", "line": line})

    elif ntype == "gosub_statement":
        id_node = _find_first_child(node, "identifier") or _find_first_child(node, "numeric_label")
        if id_node:
            target = _text(id_node, src_bytes).upper()
            source = _enclosing_scope_name(node, src_bytes)
            line = node.start_point[0] + 1
            _ensure_node(nodes_map, target, "label", line)
            _ensure_node(nodes_map, source, "program", 0)
            key = (source, target, "gosub")
            if key not in edge_set:
                edge_set.add(key)
                edges_list.append({"source": source, "target": target, "type": "gosub", "line": line})

    elif ntype == "call_statement":
        id_node = _find_first_child(node, "identifier")
        if id_node:
            target = _text(id_node, src_bytes).upper()
            source = _enclosing_scope_name(node, src_bytes)
            line = node.start_point[0] + 1
            _ensure_node(nodes_map, target, "function", line)
            _ensure_node(nodes_map, source, "program", 0)
            key = (source, target, "call")
            if key not in edge_set:
                edge_set.add(key)
                edges_list.append({"source": source, "target": target, "type": "call", "line": line})

    elif ntype == "assignment_statement":
        # LHS -> collect lhs identifiers
        lhs_node = _find_first_child(node, "lhs_expression")
        rhs_idents: list[str] = []
        lhs_idents: list[str] = []

        if lhs_node:
            _collect_identifiers(lhs_node, src_bytes, lhs_idents)

        # RHS: everything that is NOT lhs_expression
        for ch in node.children:
            if ch.type != "lhs_expression":
                _collect_identifiers(ch, src_bytes, rhs_idents)

        line = node.start_point[0] + 1
        for rhs_id in set(rhs_idents):
            for lhs_id in set(lhs_idents):
                if rhs_id != lhs_id:
                    _ensure_node(nodes_map, rhs_id, "variable", line)
                    _ensure_node(nodes_map, lhs_id, "variable", line)
                    key = (rhs_id, lhs_id, "dataflow")
                    if key not in edge_set:
                        edge_set.add(key)
                        edges_list.append({
                            "source": rhs_id,
                            "target": lhs_id,
                            "type": "dataflow",
                            "line": line,
                        })

    for ch in node.children:
        _walk_for_flow(ch, src_bytes, nodes_map, edges_list, edge_set)


def _ensure_node(nodes_map: dict, node_id: str, kind: str, line: int) -> None:
    """Add node to map only if it does not exist yet."""
    if node_id not in nodes_map:
        nodes_map[node_id] = {
            "id": node_id,
            "label": node_id,
            "kind": kind,
            "line": line,
            "defs": [],
            "uses": [],
        }


def build_asg(code: str) -> dict:
    if not code.endswith("\n"):
        code = code + "\n"
    src_bytes = code.encode("utf-8")
    tree = _parser.parse(src_bytes)
    result = analyze(tree)

    # ── seed nodes from analyzer symbols ──────────────────────────────────────
    nodes_map: dict[str, dict] = {}

    # Add __MAIN__ program node as default scope
    nodes_map["__MAIN__"] = {
        "id": "__MAIN__",
        "label": "MAIN",
        "kind": "program",
        "line": 0,
        "defs": [],
        "uses": [],
    }

    for sym in result.symbols:
        sym_id = sym.name.upper()
        kind = _KIND_MAP.get(sym.kind, "other")
        line = sym.range.start.line + 1
        if sym_id not in nodes_map:
            nodes_map[sym_id] = {
                "id": sym_id,
                "label": sym.name,
                "kind": kind,
                "line": line,
                "defs": [],
                "uses": [],
            }
        else:
            # upgrade kind if we now have better info
            existing = nodes_map[sym_id]
            if existing["kind"] in ("other", "variable"):
                existing["kind"] = kind

    # Populate defs from analyzer definitions
    for name_upper, def_list in result.definitions.items():
        if name_upper in nodes_map:
            for d in def_list:
                nodes_map[name_upper]["defs"].append(d.range.start.line + 1)

    # ── walk tree for control/data flow edges ─────────────────────────────────
    edges_list: list[dict] = []
    edge_set: set[tuple] = set()

    _walk_for_flow(tree.root_node, src_bytes, nodes_map, edges_list, edge_set)

    # ── collect diagnostics / errors ──────────────────────────────────────────
    errors = []
    for diag in result.diagnostics:
        errors.append({
            "message": diag.message,
            "line": diag.range.start.line + 1,
            "col": diag.range.start.character,
        })

    # Remove __MAIN__ if it has no edges (keep graph clean for simple programs)
    main_used = any(
        e["source"] == "__MAIN__" or e["target"] == "__MAIN__"
        for e in edges_list
    )
    if not main_used and "__MAIN__" in nodes_map:
        del nodes_map["__MAIN__"]

    return {
        "nodes": list(nodes_map.values()),
        "edges": edges_list,
        "errors": errors,
    }


# ── HTTP handler ──────────────────────────────────────────────────────────────

FRONTEND_PATH = os.path.join(REPO, "visualizer_frontend.html")

# Load frontend HTML once at startup
try:
    with open(FRONTEND_PATH, "r", encoding="utf-8") as _f:
        _FRONTEND_HTML = _f.read().encode("utf-8")
    print(f"[INFO] Frontend loaded: {FRONTEND_PATH}")
except FileNotFoundError:
    _FRONTEND_HTML = b"<h1>visualizer_frontend.html not found</h1>"
    print(f"[WARN] Frontend not found: {FRONTEND_PATH}")


class VisualizerHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet default logging
        pass

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length) if length > 0 else b""

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            # Re-read from disk each request so edits are picked up without restart
            try:
                with open(FRONTEND_PATH, "rb") as f:
                    html_bytes = f.read()
            except FileNotFoundError:
                html_bytes = _FRONTEND_HTML
            self._send_html(html_bytes)
        else:
            self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        if self.path in ("/api/ast", "/api/asg"):
            raw = self._read_body()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                self._send_json(400, {"error": f"Invalid JSON: {exc}"})
                return

            code = payload.get("code", "")
            if not isinstance(code, str):
                self._send_json(400, {"error": "'code' must be a string"})
                return

            try:
                if self.path == "/api/ast":
                    result = build_ast(code)
                else:
                    result = build_asg(code)
                self._send_json(200, result)
            except Exception as exc:
                import traceback
                tb = traceback.format_exc()
                print(f"[ERROR] {self.path}: {exc}\n{tb}")
                self._send_json(500, {"error": str(exc)})
        else:
            self._send_json(404, {"error": "Not found"})


# ── entry point ───────────────────────────────────────────────────────────────

def main(host: str = "127.0.0.1", port: int = 5007) -> None:
    server = HTTPServer((host, port), VisualizerHandler)
    print(f"[INFO] Pick BASIC Visualizer running at http://{host}:{port}/")
    print(f"[INFO] Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Pick BASIC AST/ASG Visualizer server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5007)
    args = ap.parse_args()
    main(args.host, args.port)
