"""
Generate interactive HTML parse tree visualization for all .bas example files.
"""

import os
import sys
import html as html_lib

# ── bootstrap tree-sitter ────────────────────────────────────────────────────
REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)

from universe_basic_lsp.parser import create_parser   # uses build/universe_basic.dll

parser = create_parser()

# ── files to visualize ───────────────────────────────────────────────────────
EXAMPLES_DIR = os.path.join(REPO, "examples")
FILES = ["hello.bas", "subroutine.bas", "test1.bas"]

# ── node-type → CSS class ────────────────────────────────────────────────────
TYPE_CLASS = {
    "source_file":              "node-root",
    "comment":                  "node-comment",
    "star_comment":             "node-comment",
    "rem_comment":              "node-comment",
    "statement_line":           "node-stmt-line",
    "label_line":               "node-label",
    "statement_label":          "node-label",
    "numeric_label":            "node-label",
    "statement":                "node-stmt",
    "program_statement":        "node-decl",
    "subroutine_statement":     "node-decl",
    "function_statement":       "node-decl",
    "parameter_list":           "node-decl",
    "assignment_statement":     "node-assign",
    "print_statement":          "node-io",
    "crt_statement":            "node-io",
    "open_statement":           "node-io",
    "read_statement":           "node-io",
    "write_statement":          "node-io",
    "readu_statement":          "node-io",
    "readv_statement":          "node-io",
    "if_statement":             "node-control",
    "if_block":                 "node-control",
    "for_statement":            "node-control",
    "loop_statement":           "node-control",
    "while_statement":          "node-control",
    "until_statement":          "node-control",
    "begin_case_statement":     "node-control",
    "case_clause":              "node-control",
    "locate_statement":         "node-control",
    "goto_statement":           "node-control",
    "gosub_statement":          "node-control",
    "return_statement":         "node-control",
    "call_statement":           "node-call",
    "function_call":            "node-call",
    "argument_list":            "node-call",
    "equate_statement":         "node-const",
    "dimension_statement":      "node-const",
    "common_statement":         "node-const",
    "mat_statement":            "node-const",
    "dim_specifier":            "node-const",
    "stop_statement":           "node-end",
    "end_statement":            "node-end",
    "compiler_directive":       "node-directive",
    "include_directive":        "node-directive",
    "primary_expression":       "node-expr",
    "concatenation_expression": "node-expr",
    "comparison_expression":    "node-expr",
    "arithmetic_expression":    "node-expr",
    "lhs_expression":           "node-expr",
    "print_list":               "node-expr",
    "array_access":             "node-array",
    "dynamic_array_access":     "node-array",
    "identifier":               "node-ident",
    "string":                   "node-string",
    "number":                   "node-number",
    "ERROR":                    "node-error",
}

def node_class(node_type):
    return TYPE_CLASS.get(node_type, "node-other")

# ── read source lines ────────────────────────────────────────────────────────
def read_source(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()

# ── build HTML tree recursively ──────────────────────────────────────────────
def build_tree_html(node, source_bytes, depth=0):
    parts = []
    ntype = node.type
    css   = node_class(ntype)
    start = node.start_point  # (row, col) 0-based
    end   = node.end_point

    is_leaf  = node.child_count == 0
    has_err  = ntype == "ERROR"

    # leaf: show actual source text
    if is_leaf:
        raw_text = source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
        text_snippet = html_lib.escape(raw_text[:60])
        if len(raw_text) > 60:
            text_snippet += "…"
        parts.append(
            f'<li class="leaf {css}">'
            f'<span class="node-type">{html_lib.escape(ntype)}</span>'
            f'<span class="node-pos">[{start[0]+1}:{start[1]}]</span>'
            f'<span class="node-text">{text_snippet}</span>'
            f'</li>'
        )
    else:
        children_html = "\n".join(
            build_tree_html(child, source_bytes, depth + 1)
            for child in node.children
        )
        field_labels = {child.id: fname
                        for fname, child in zip(
                            [node.field_name_for_child(i) for i in range(node.child_count)],
                            node.children)
                        if node.field_name_for_child(
                            [c.id for c in node.children].index(child.id)
                        )}

        err_badge = '<span class="err-badge">ERROR</span>' if has_err else ""
        parts.append(
            f'<li class="branch {css}">'
            f'<details{"" if depth < 3 else ""}>'
            f'<summary>'
            f'<span class="node-type">{html_lib.escape(ntype)}</span>{err_badge}'
            f'<span class="node-pos">[{start[0]+1}:{start[1]} → {end[0]+1}:{end[1]}]</span>'
            f'<span class="child-count">({node.child_count} children)</span>'
            f'</summary>'
            f'<ul>{children_html}</ul>'
            f'</details>'
            f'</li>'
        )

    return "\n".join(parts)


def build_tree_html_v2(node, source_bytes, depth=0):
    """Cleaner recursive builder with field names."""
    ntype = node.type
    css   = node_class(ntype)
    start = node.start_point
    end   = node.end_point

    if node.child_count == 0:
        raw_text = source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
        snippet  = html_lib.escape(raw_text.strip()[:80])
        if len(raw_text.strip()) > 80:
            snippet += "…"
        return (
            f'<li class="leaf {css}">'
            f'  <span class="node-tag">{html_lib.escape(ntype)}</span>'
            f'  <span class="pos">{start[0]+1}:{start[1]}</span>'
            f'  <code class="src-text">{snippet}</code>'
            f'</li>'
        )

    kids = []
    for i, child in enumerate(node.children):
        fname = node.field_name_for_child(i)
        child_html = build_tree_html_v2(child, source_bytes, depth + 1)
        if fname:
            child_html = child_html.replace(
                'class="leaf', f'data-field="{fname}" class="leaf', 1
            ).replace(
                'class="branch', f'data-field="{fname}" class="branch', 1
            )
        kids.append(child_html)

    children_html = "\n".join(kids)
    open_attr = " open" if depth < 2 else ""
    err_badge = '<span class="err-badge">⚠ ERROR</span>' if ntype == "ERROR" else ""

    return (
        f'<li class="branch {css}">'
        f'  <details{open_attr}>'
        f'    <summary>'
        f'      <span class="node-tag">{html_lib.escape(ntype)}</span>{err_badge}'
        f'      <span class="pos">{start[0]+1}:{start[1]}–{end[0]+1}:{end[1]}</span>'
        f'      <span class="kids">▸ {node.child_count}</span>'
        f'    </summary>'
        f'    <ul>{children_html}</ul>'
        f'  </details>'
        f'</li>'
    )


# ── generate source HTML with line numbers ───────────────────────────────────
def source_html(source_text):
    lines = source_text.splitlines()
    rows  = []
    for i, line in enumerate(lines, 1):
        escaped = html_lib.escape(line) if line.strip() else "&nbsp;"
        rows.append(
            f'<tr id="L{i}">'
            f'  <td class="ln">{i}</td>'
            f'  <td class="lc"><code>{escaped}</code></td>'
            f'</tr>'
        )
    return "<table class='src-table'>" + "\n".join(rows) + "</table>"


# ── count errors in tree ─────────────────────────────────────────────────────
def count_errors(node):
    count = 0
    if node.type == "ERROR":
        count += 1
    for child in node.children:
        count += count_errors(child)
    return count


# ── main ─────────────────────────────────────────────────────────────────────
tabs_nav   = []
tabs_panes = []

for idx, fname in enumerate(FILES):
    fpath  = os.path.join(EXAMPLES_DIR, fname)
    source = read_source(fpath)
    src_b  = source.encode("utf-8")
    tree   = parser.parse(src_b)
    root   = tree.root_node

    errs   = count_errors(root)
    badge  = f'<span class="tab-err">{errs} ERR</span>' if errs else '<span class="tab-ok">✓</span>'

    active = "active" if idx == 0 else ""
    tabs_nav.append(
        f'<button class="tab-btn {active}" onclick="showTab({idx})">'
        f'  {html_lib.escape(fname)} {badge}'
        f'</button>'
    )

    tree_html = build_tree_html_v2(root, src_b, depth=0)
    src_panel = source_html(source)

    tabs_panes.append(f"""
    <div id="tab-{idx}" class="tab-pane {'active' if active else ''}">
      <div class="split-view">
        <div class="pane pane-source">
          <div class="pane-header">📄 {html_lib.escape(fname)} — Source</div>
          <div class="pane-body scroll">
            {src_panel}
          </div>
        </div>
        <div class="pane pane-tree">
          <div class="pane-header">🌲 Parse Tree
            <span class="stats">
              {root.child_count} top-level nodes
              {'· <span class="err-count">⚠ ' + str(errs) + ' parse errors</span>' if errs else '· <span class="ok-count">✓ no errors</span>'}
            </span>
            <div class="toolbar">
              <button onclick="expandAll({idx})">Expand All</button>
              <button onclick="collapseAll({idx})">Collapse All</button>
            </div>
          </div>
          <div class="pane-body scroll" id="tree-{idx}">
            <ul class="tree-root">
              {tree_html}
            </ul>
          </div>
        </div>
      </div>
    </div>
    """)

HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>UniVerse BASIC — Parse Tree Visualizer</title>
<style>
  :root {{
    --bg:        #0f1117;
    --bg2:       #161b22;
    --bg3:       #21262d;
    --border:    #30363d;
    --text:      #c9d1d9;
    --muted:     #8b949e;
    --accent:    #58a6ff;

    /* node colours */
    --c-root:      #ffffff;
    --c-comment:   #6e7681;
    --c-stmt-line: #58a6ff;
    --c-label:     #f0883e;
    --c-stmt:      #79c0ff;
    --c-decl:      #d2a8ff;
    --c-assign:    #56d364;
    --c-io:        #3fb950;
    --c-control:   #e3b341;
    --c-call:      #ff7b72;
    --c-const:     #ffa657;
    --c-end:       #f85149;
    --c-directive: #bc8cff;
    --c-expr:      #a5d6ff;
    --c-array:     #7ee787;
    --c-ident:     #e6edf3;
    --c-string:    #a5c261;
    --c-number:    #79c0ff;
    --c-error:     #f85149;
    --c-other:     #8b949e;
  }}

  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

  body {{
    background: var(--bg);
    color: var(--text);
    font-family: 'Segoe UI', system-ui, sans-serif;
    font-size: 13px;
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}

  header {{
    background: var(--bg2);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    align-items: center;
    gap: 16px;
    flex-shrink: 0;
  }}

  header h1 {{ font-size: 16px; color: var(--accent); font-weight: 600; }}
  header p  {{ color: var(--muted); font-size: 12px; }}

  /* ── Legend ── */
  .legend {{
    display: flex; flex-wrap: wrap; gap: 6px;
    padding: 8px 20px;
    background: var(--bg2);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }}
  .legend-item {{
    display: flex; align-items: center; gap: 4px;
    font-size: 11px; color: var(--muted);
  }}
  .legend-dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}

  /* ── Tabs ── */
  .tabs {{
    display: flex; gap: 4px;
    padding: 8px 20px 0;
    background: var(--bg2);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }}
  .tab-btn {{
    background: var(--bg3);
    border: 1px solid var(--border);
    border-bottom: none;
    color: var(--muted);
    padding: 6px 14px;
    cursor: pointer;
    border-radius: 6px 6px 0 0;
    font-size: 12px;
    transition: all .15s;
  }}
  .tab-btn.active {{ background: var(--bg); color: var(--text); border-color: var(--accent); }}
  .tab-btn:hover:not(.active) {{ background: var(--bg); color: var(--text); }}
  .tab-ok  {{ color: #56d364; margin-left: 4px; }}
  .tab-err {{ color: #f85149; margin-left: 4px; font-size: 10px; }}

  /* ── Panes ── */
  .tab-pane {{ display: none; flex: 1; overflow: hidden; }}
  .tab-pane.active {{ display: flex; flex-direction: column; flex: 1; overflow: hidden; }}

  .split-view {{
    display: flex; flex: 1; overflow: hidden;
    gap: 1px; background: var(--border);
  }}
  .pane {{
    display: flex; flex-direction: column;
    background: var(--bg);
    overflow: hidden;
  }}
  .pane-source {{ flex: 0 0 38%; }}
  .pane-tree   {{ flex: 1; }}

  .pane-header {{
    background: var(--bg2);
    border-bottom: 1px solid var(--border);
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
    color: var(--accent);
    display: flex; align-items: center; gap: 8px;
    flex-shrink: 0;
  }}
  .pane-header .stats {{ color: var(--muted); font-weight: normal; font-size: 11px; margin-left: auto; }}
  .err-count {{ color: #f85149; }}
  .ok-count  {{ color: #56d364; }}

  .toolbar {{ margin-left: 12px; display: flex; gap: 6px; }}
  .toolbar button {{
    background: var(--bg3);
    border: 1px solid var(--border);
    color: var(--muted);
    padding: 2px 8px;
    border-radius: 4px;
    cursor: pointer;
    font-size: 11px;
  }}
  .toolbar button:hover {{ background: var(--bg); color: var(--text); }}

  .pane-body {{ flex: 1; overflow: auto; padding: 10px; }}
  .pane-body.scroll {{ overflow-y: auto; overflow-x: auto; }}

  /* ── Source table ── */
  .src-table {{ border-collapse: collapse; width: 100%; }}
  .src-table tr:hover {{ background: rgba(88,166,255,.06); }}
  .src-table td {{ padding: 1px 6px; vertical-align: top; white-space: pre; }}
  .src-table .ln {{
    color: var(--muted); text-align: right; user-select: none;
    border-right: 1px solid var(--border); padding-right: 10px;
    font-variant-numeric: tabular-nums; font-size: 11px; min-width: 32px;
  }}
  .src-table .lc code {{ font-family: 'Cascadia Code','Fira Code',monospace; font-size: 12px; }}

  /* ── Tree ── */
  .tree-root, .tree-root ul {{ list-style: none; padding-left: 0; }}
  .tree-root li {{ padding-left: 18px; position: relative; }}
  .tree-root li::before {{
    content: "";
    position: absolute; left: 6px; top: 0; bottom: 0;
    border-left: 1px dashed var(--border);
  }}
  .tree-root li:last-child::before {{ bottom: 50%; }}

  details > summary {{
    cursor: pointer;
    list-style: none;
    padding: 2px 4px;
    border-radius: 3px;
    display: flex; align-items: baseline; gap: 6px;
    user-select: none;
  }}
  details > summary:hover {{ background: rgba(255,255,255,.04); }}
  details > summary::marker,
  details > summary::-webkit-details-marker {{ display: none; }}

  li.leaf {{
    padding: 2px 4px 2px 22px;
    display: flex; align-items: baseline; gap: 6px;
  }}

  .node-tag {{
    font-family: 'Cascadia Code','Fira Code',monospace;
    font-size: 11px;
    font-weight: 600;
    flex-shrink: 0;
  }}
  .pos  {{ color: var(--muted); font-size: 10px; flex-shrink: 0; }}
  .kids {{ color: var(--muted); font-size: 10px; }}
  .src-text {{
    font-family: 'Cascadia Code','Fira Code',monospace;
    font-size: 11px;
    color: var(--muted);
    background: rgba(255,255,255,.04);
    padding: 0 4px;
    border-radius: 3px;
    max-width: 300px;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }}
  .err-badge {{
    background: #f85149; color: white;
    font-size: 9px; padding: 1px 5px;
    border-radius: 3px; font-weight: 700;
  }}

  [data-field]::before {{
    content: attr(data-field) ":";
    color: var(--muted); font-size: 10px; margin-right: 2px;
  }}

  /* ── Per-type colours ── */
  .node-root      .node-tag {{ color: var(--c-root); }}
  .node-comment   .node-tag {{ color: var(--c-comment); }}
  .node-stmt-line .node-tag {{ color: var(--c-stmt-line); }}
  .node-label     .node-tag {{ color: var(--c-label); }}
  .node-stmt      .node-tag {{ color: var(--c-stmt); }}
  .node-decl      .node-tag {{ color: var(--c-decl); }}
  .node-assign    .node-tag {{ color: var(--c-assign); }}
  .node-io        .node-tag {{ color: var(--c-io); }}
  .node-control   .node-tag {{ color: var(--c-control); }}
  .node-call      .node-tag {{ color: var(--c-call); }}
  .node-const     .node-tag {{ color: var(--c-const); }}
  .node-end       .node-tag {{ color: var(--c-end); }}
  .node-directive .node-tag {{ color: var(--c-directive); }}
  .node-expr      .node-tag {{ color: var(--c-expr); }}
  .node-array     .node-tag {{ color: var(--c-array); }}
  .node-ident     .node-tag {{ color: var(--c-ident); }}
  .node-string    .node-tag {{ color: var(--c-string); }}
  .node-number    .node-tag {{ color: var(--c-number); }}
  .node-error     .node-tag {{ color: var(--c-error); }}
  .node-other     .node-tag {{ color: var(--c-other); }}

  /* scrollbar */
  ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
  ::-webkit-scrollbar-track {{ background: var(--bg2); }}
  ::-webkit-scrollbar-thumb {{ background: var(--border); border-radius: 3px; }}
  ::-webkit-scrollbar-thumb:hover {{ background: var(--muted); }}

  #main {{ display: flex; flex-direction: column; flex: 1; overflow: hidden; }}
</style>
</head>
<body>

<header>
  <div>
    <h1>🌲 UniVerse BASIC — Parse Tree Visualizer</h1>
    <p>Tree-sitter concrete syntax trees for all example .bas files</p>
  </div>
</header>

<div class="legend">
  <span style="color:var(--muted);font-size:11px;margin-right:4px;">Node types:</span>
  {"".join(f'<span class="legend-item"><span class="legend-dot" style="background:var(--c-{k})"></span>{v}</span>'
    for k, v in [
      ("root","source_file"),("comment","comment"),("stmt-line","statement_line"),
      ("label","label"),("stmt","statement"),("decl","program/subroutine"),
      ("assign","assignment"),("io","I/O (read/write/open)"),("control","control flow"),
      ("call","call/function"),("const","equate/dim/common"),("end","stop/end"),
      ("directive","compiler directive"),("expr","expression"),("array","array access"),
      ("ident","identifier"),("string","string literal"),("number","number literal"),
      ("error","ERROR node"),
    ])}
</div>

<div class="tabs">
  {"".join(tabs_nav)}
</div>

<div id="main">
  {"".join(tabs_panes)}
</div>

<script>
function showTab(idx) {{
  document.querySelectorAll('.tab-pane').forEach((p, i) => {{
    p.classList.toggle('active', i === idx);
  }});
  document.querySelectorAll('.tab-btn').forEach((b, i) => {{
    b.classList.toggle('active', i === idx);
  }});
}}

function expandAll(idx) {{
  document.querySelectorAll(`#tree-${{idx}} details`).forEach(d => d.open = true);
}}

function collapseAll(idx) {{
  document.querySelectorAll(`#tree-${{idx}} details`).forEach(d => d.open = false);
}}
</script>
</body>
</html>
"""

# ── write output ─────────────────────────────────────────────────────────────
OUT = os.path.join(REPO, "parse_tree_visualization.html")
with open(OUT, "w", encoding="utf-8") as f:
    f.write(HTML)

print(f"[OK] Visualization written to: {OUT}")
print(f"     Open in browser: file:///{OUT.replace(os.sep, '/')}")
