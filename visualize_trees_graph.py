"""
Generate a D3.js interactive parse tree visualization with real nodes and edges.
"""
import os, sys, json

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
from universe_basic_lsp.parser import create_parser

parser      = create_parser()
EXAMPLES_DIR = os.path.join(REPO, "examples")
FILES        = ["hello.bas", "subroutine.bas", "test1.bas"]

# ── category map ─────────────────────────────────────────────────────────────
CAT = {
    "source_file":              "root",
    "comment":                  "comment",  "star_comment": "comment",
    "rem_comment":              "comment",  "bang_comment": "comment",
    "statement_line":           "stmtline",
    "label_line":               "label",    "statement_label": "label",
    "numeric_label":            "label",
    "statement":                "stmt",
    "program_statement":        "decl",     "subroutine_statement": "decl",
    "function_statement":       "decl",     "parameter_list": "decl",
    "assignment_statement":     "assign",
    "print_statement":          "io",       "crt_statement": "io",
    "open_statement":           "io",       "read_statement": "io",
    "write_statement":          "io",       "readu_statement": "io",
    "readv_statement":          "io",       "readnext_statement": "io",
    "if_statement":             "ctrl",     "if_block": "ctrl",
    "for_statement":            "ctrl",     "loop_statement": "ctrl",
    "while_statement":          "ctrl",     "until_statement": "ctrl",
    "begin_case_statement":     "ctrl",     "case_clause": "ctrl",
    "locate_statement":         "ctrl",     "locate_block": "ctrl",
    "goto_statement":           "ctrl",     "gosub_statement": "ctrl",
    "return_statement":         "ctrl",     "continue_statement": "ctrl",
    "exit_statement":           "ctrl",
    "call_statement":           "call",     "function_call": "call",
    "argument_list":            "call",     "perform_statement": "call",
    "equate_statement":         "const",    "dimension_statement": "const",
    "common_statement":         "const",    "mat_statement": "const",
    "dim_specifier":            "const",    "equ_statement": "const",
    "stop_statement":           "end",      "end_statement": "end",
    "compiler_directive":       "directive","include_directive": "directive",
    "primary_expression":       "expr",     "concatenation_expression": "expr",
    "comparison_expression":    "expr",     "arithmetic_expression": "expr",
    "lhs_expression":           "expr",     "print_list": "expr",
    "boolean_expression":       "expr",     "unary_expression": "expr",
    "array_access":             "array",    "dynamic_array_access": "array",
    "identifier":               "ident",
    "string":                   "string",
    "number":                   "number",
    "ERROR":                    "error",
}
def cat(ntype): return CAT.get(ntype, "other")

# ── build JSON tree ───────────────────────────────────────────────────────────
def to_dict(node, src, depth=0):
    ntype = node.type
    row   = node.start_point[0] + 1
    d     = {"n": ntype, "c": cat(ntype), "l": row}
    if node.child_count == 0:
        raw   = src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
        short = raw.strip().replace("\n", " ")
        d["t"] = short[:50] + ("…" if len(short) > 50 else "")
        d["kids"] = []
    else:
        d["t"]    = ""
        d["kids"] = [to_dict(ch, src, depth+1) for ch in node.children]
    return d

# ── parse all files ───────────────────────────────────────────────────────────
trees_data = {}
for fname in FILES:
    src_text = open(os.path.join(EXAMPLES_DIR, fname), encoding="utf-8", errors="replace").read()
    src_b    = src_text.encode("utf-8")
    tree     = parser.parse(src_b)
    trees_data[fname] = {
        "tree":   to_dict(tree.root_node, src_b),
        "lines":  len(src_text.splitlines()),
        "errors": sum(1 for n in tree.root_node.children if n.type == "ERROR"),
    }

trees_json = json.dumps(trees_data, ensure_ascii=False, separators=(",",":"))

# ── colours (JS object literal string) ───────────────────────────────────────
COLORS = """{
  root:      "#ffffff",
  comment:   "#4d5566",
  stmtline:  "#388bfd",
  label:     "#f0883e",
  stmt:      "#79c0ff",
  decl:      "#d2a8ff",
  assign:    "#56d364",
  io:        "#3fb950",
  ctrl:      "#e3b341",
  call:      "#ff7b72",
  const:     "#ffa657",
  end:       "#f85149",
  directive: "#bc8cff",
  expr:      "#a5d6ff",
  array:     "#7ee787",
  ident:     "#c9d1d9",
  string:    "#a5c261",
  number:    "#79c0ff",
  error:     "#ff0000",
  other:     "#6e7681"
}"""

LABELS = """{
  root:"source_file", comment:"comment", stmtline:"statement_line",
  label:"label", stmt:"statement", decl:"declaration",
  assign:"assignment", io:"file I/O", ctrl:"control flow",
  call:"call/function", const:"equate/dim", end:"stop/end",
  directive:"compiler dir.", expr:"expression", array:"array access",
  ident:"identifier", string:"string", number:"number",
  error:"ERROR", other:"other"
}"""

# ── HTML ──────────────────────────────────────────────────────────────────────
HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>UniVerse BASIC — Parse Tree (Nodes & Edges)</title>
<style>
  :root{{
    --bg:#0d1117; --bg2:#161b22; --bg3:#21262d;
    --border:#30363d; --text:#c9d1d9; --muted:#8b949e; --accent:#388bfd;
  }}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:var(--bg);color:var(--text);font-family:'Segoe UI',system-ui,sans-serif;
       height:100vh;display:flex;flex-direction:column;overflow:hidden}}

  /* ── header ── */
  header{{background:var(--bg2);border-bottom:1px solid var(--border);
          padding:10px 20px;display:flex;align-items:center;gap:12px;flex-shrink:0}}
  header h1{{font-size:15px;color:var(--accent);font-weight:600}}
  header p{{color:var(--muted);font-size:11px}}

  /* ── legend ── */
  .legend{{display:flex;flex-wrap:wrap;gap:8px;padding:7px 20px;
           background:var(--bg2);border-bottom:1px solid var(--border);flex-shrink:0}}
  .legend-item{{display:flex;align-items:center;gap:4px;font-size:10px;color:var(--muted)}}
  .ldot{{width:10px;height:10px;border-radius:3px;flex-shrink:0}}

  /* ── tabs ── */
  .tabs{{display:flex;gap:4px;padding:8px 20px 0;background:var(--bg2);
         border-bottom:1px solid var(--border);flex-shrink:0}}
  .tab-btn{{background:var(--bg3);border:1px solid var(--border);border-bottom:none;
            color:var(--muted);padding:6px 14px;cursor:pointer;
            border-radius:6px 6px 0 0;font-size:12px;transition:all .15s}}
  .tab-btn.active{{background:var(--bg);color:var(--text);border-color:var(--accent)}}
  .tab-btn:hover:not(.active){{background:var(--bg);color:var(--text)}}
  .tok{{color:#56d364;margin-left:4px}}
  .terr{{color:#f85149;margin-left:4px;font-size:10px}}

  /* ── toolbar ── */
  .toolbar{{display:flex;align-items:center;gap:8px;padding:7px 16px;
            background:var(--bg2);border-bottom:1px solid var(--border);flex-shrink:0}}
  .toolbar button{{background:var(--bg3);border:1px solid var(--border);color:var(--muted);
                   padding:3px 10px;border-radius:4px;cursor:pointer;font-size:11px}}
  .toolbar button:hover{{background:var(--bg);color:var(--text)}}
  .toolbar span{{color:var(--muted);font-size:11px}}
  #node-info{{margin-left:auto;font-size:11px;color:var(--muted);font-family:monospace;
              background:var(--bg3);padding:3px 10px;border-radius:4px;
              border:1px solid var(--border);min-width:200px}}

  /* ── canvas ── */
  #main{{flex:1;overflow:hidden;position:relative}}
  .tab-pane{{display:none;width:100%;height:100%}}
  .tab-pane.active{{display:block}}
  svg.tree-svg{{width:100%;height:100%;cursor:grab}}
  svg.tree-svg:active{{cursor:grabbing}}

  /* ── D3 node/link styles ── */
  .link{{fill:none;stroke:#30363d;stroke-width:1.5px;stroke-opacity:.7}}
  .node circle{{stroke-width:1.5px}}
  .node rect{{stroke-width:1.5px;rx:4;ry:4}}
  .node text{{font-family:'Cascadia Code','Fira Code',monospace;
              font-size:10px;fill:#c9d1d9;pointer-events:none}}
  .node .leaf-text{{fill:#6e7681;font-size:9px}}
  .node.highlighted circle, .node.highlighted rect{{stroke:#fff!important;stroke-width:2.5px}}

  /* tooltip */
  #tooltip{{position:fixed;background:#161b22;border:1px solid #388bfd;
            border-radius:6px;padding:8px 12px;font-size:11px;
            pointer-events:none;opacity:0;transition:opacity .15s;
            max-width:320px;z-index:9999;line-height:1.6}}
  #tooltip .tt-type{{color:#388bfd;font-weight:600;font-family:monospace}}
  #tooltip .tt-cat{{color:#e3b341;font-size:10px}}
  #tooltip .tt-pos{{color:#8b949e;font-size:10px}}
  #tooltip .tt-src{{color:#a5c261;font-family:monospace;font-size:10px;
                    margin-top:4px;word-break:break-all}}
</style>
</head>
<body>

<header>
  <div>
    <h1>&#127794; UniVerse BASIC &mdash; Parse Tree Visualizer</h1>
    <p>Interactive node &amp; edge tree &nbsp;&#8226;&nbsp; Click node to expand/collapse &nbsp;&#8226;&nbsp; Scroll to zoom &nbsp;&#8226;&nbsp; Drag to pan</p>
  </div>
</header>

<div class="legend" id="legend"></div>

<div class="tabs" id="tabs"></div>

<div class="toolbar">
  <button onclick="expandDepth(1)">Expand&#160;+1</button>
  <button onclick="collapseAll()">Collapse All</button>
  <button onclick="expandAll()">Expand All</button>
  <button onclick="resetZoom()">Reset View</button>
  <span id="node-count"></span>
  <span id="node-info">hover a node to inspect</span>
</div>

<div id="main">
  <div id="tabs-content"></div>
</div>

<div id="tooltip"></div>

<!-- D3 v7 -->
<script src="https://d3js.org/d3.v7.min.js"></script>

<script>
// ── Data ─────────────────────────────────────────────────────────────────────
const TREES  = {trees_json};
const FILES  = {json.dumps(FILES)};

const COLORS = {COLORS};
const LABELS = {LABELS};

// ── Build legend ──────────────────────────────────────────────────────────────
const legendEl = document.getElementById("legend");
Object.entries(LABELS).forEach(([k, v]) => {{
  const item = document.createElement("span");
  item.className = "legend-item";
  item.innerHTML = `<span class="ldot" style="background:${{COLORS[k]||'#666'}}"></span>${{v}}`;
  legendEl.appendChild(item);
}});

// ── Build tabs ────────────────────────────────────────────────────────────────
const tabsEl    = document.getElementById("tabs");
const contentEl = document.getElementById("tabs-content");
contentEl.style.cssText = "width:100%;height:100%;";

const instances = {{}};  // fname -> d3 instance

FILES.forEach((fname, idx) => {{
  const data = TREES[fname];

  // tab button
  const btn = document.createElement("button");
  btn.className = "tab-btn" + (idx === 0 ? " active" : "");
  const badge = data.errors
    ? `<span class="terr">&#9888; ${{data.errors}}</span>`
    : `<span class="tok">&#10003;</span>`;
  btn.innerHTML = `${{fname}} ${{badge}}`;
  btn.onclick = () => showTab(fname);
  tabsEl.appendChild(btn);

  // pane
  const pane = document.createElement("div");
  pane.id        = `pane-${{fname.replace(".","_")}}`;
  pane.className = "tab-pane" + (idx === 0 ? " active" : "");
  pane.style.cssText = "width:100%;height:100%";
  contentEl.appendChild(pane);
}});

// ── State ─────────────────────────────────────────────────────────────────────
let currentFile = FILES[0];

function showTab(fname) {{
  currentFile = fname;
  document.querySelectorAll(".tab-btn").forEach((b, i) => {{
    b.classList.toggle("active", FILES[i] === fname);
  }});
  document.querySelectorAll(".tab-pane").forEach(p => {{
    p.classList.toggle("active", p.id === `pane-${{fname.replace(".","_")}}`);
  }});
  if (!instances[fname]) initTree(fname);
  else updateInfo(fname);
}}

// ── D3 Tree initializer ───────────────────────────────────────────────────────
function initTree(fname) {{
  const pane    = document.getElementById(`pane-${{fname.replace(".","_")}}`);
  const W       = pane.clientWidth  || window.innerWidth;
  const H       = pane.clientHeight || window.innerHeight - 160;

  const svg = d3.select(pane)
    .append("svg")
    .attr("class", "tree-svg")
    .attr("width", W).attr("height", H);

  const zoomG = svg.append("g");

  const zoom = d3.zoom()
    .scaleExtent([0.05, 4])
    .on("zoom", ev => zoomG.attr("transform", ev.transform));
  svg.call(zoom);

  // ── convert to d3 hierarchy ────────────────────────────────────────────────
  function toH(d) {{
    const h = {{ ...d }};
    if (h.kids && h.kids.length) h.children = h.kids.map(toH);
    delete h.kids;
    return h;
  }}
  const raw  = toH(TREES[fname].tree);
  const root = d3.hierarchy(raw, d => d.children);

  // ── collapse nodes deeper than initial depth ───────────────────────────────
  const INIT_DEPTH = 2;
  root.each(d => {{
    if (d.depth >= INIT_DEPTH && d.children) {{
      d._children = d.children;
      d.children  = null;
    }}
  }});

  // ── layout params ─────────────────────────────────────────────────────────
  const NODE_W = 160;   // horizontal gap between depth levels
  const NODE_H = 32;    // vertical gap between siblings

  const treeLayout = d3.tree().nodeSize([NODE_H, NODE_W]);

  // ── link generator ─────────────────────────────────────────────────────────
  const linkGen = d3.linkHorizontal().x(d => d.y).y(d => d.x);

  // ── tooltip ────────────────────────────────────────────────────────────────
  const tt = document.getElementById("tooltip");
  function showTip(ev, d) {{
    const col = COLORS[d.data.c] || "#888";
    const cat = LABELS[d.data.c] || d.data.c;
    tt.innerHTML =
      `<div class="tt-type" style="color:${{col}}">${{d.data.n}}</div>` +
      `<div class="tt-cat">${{cat}}</div>` +
      `<div class="tt-pos">Line ${{d.data.l}}</div>` +
      (d.data.t ? `<div class="tt-src">"${{d.data.t}}"</div>` : "") +
      (d._children ? `<div style="color:#8b949e;font-size:10px;margin-top:4px">`+
        `&#9654; ${{countCollapsed(d)}} nodes hidden &mdash; click to expand</div>` : "");
    tt.style.opacity = "1";
    tt.style.left    = (ev.clientX + 14) + "px";
    tt.style.top     = (ev.clientY - 10) + "px";
    document.getElementById("node-info").textContent =
      `${{d.data.n}}  |  L${{d.data.l}}` + (d.data.t ? `  |  "${{d.data.t.slice(0,30)}}"` : "");
  }}
  function hideTip() {{
    tt.style.opacity = "0";
  }}

  function countCollapsed(d) {{
    let n = 0;
    function walk(x) {{ n++; (x._children||[]).forEach(walk); }}
    (d._children||[]).forEach(walk);
    return n;
  }}

  // ── click handler ─────────────────────────────────────────────────────────
  function toggle(d) {{
    if (d.children) {{
      d._children = d.children;
      d.children  = null;
    }} else if (d._children) {{
      d.children  = d._children;
      d._children = null;
    }}
    update(d);
  }}

  // ── update (draw) ─────────────────────────────────────────────────────────
  let uid = 0;
  function update(source) {{
    treeLayout(root);

    // nodes & links
    const nodes = root.descendants();
    const links = root.links();

    // ── links ───────────────────────────────────────────────────────────────
    const link = zoomG.selectAll(".link")
      .data(links, d => d.target.data._id || (d.target.data._id = ++uid));

    link.enter()
      .insert("path", ".node")
      .attr("class", "link")
      .attr("d", () => {{
        const o = {{ x: source.x0 ?? 0, y: source.y0 ?? 0 }};
        return linkGen({{ source: o, target: o }});
      }})
      .merge(link)
      .transition().duration(250)
      .attr("d", linkGen);

    link.exit()
      .transition().duration(200)
      .attr("d", () => {{
        const o = {{ x: source.x, y: source.y }};
        return linkGen({{ source: o, target: o }});
      }})
      .remove();

    // ── nodes ────────────────────────────────────────────────────────────────
    const node = zoomG.selectAll(".node")
      .data(nodes, d => d.data._id || (d.data._id = ++uid));

    const nodeEnter = node.enter()
      .append("g")
      .attr("class", d => "node" + (d._children ? " has-children" : ""))
      .attr("transform", () => `translate(${{source.y0??0}},${{source.x0??0}})`)
      .style("cursor", d => (d.children || d._children) ? "pointer" : "default")
      .on("click", (ev, d) => {{ ev.stopPropagation(); toggle(d); }})
      .on("mouseover", showTip)
      .on("mousemove", (ev, d) => {{
        tt.style.left = (ev.clientX + 14) + "px";
        tt.style.top  = (ev.clientY - 10) + "px";
      }})
      .on("mouseout", hideTip);

    // ── node shape ──────────────────────────────────────────────────────────
    nodeEnter.each(function(d) {{
      const g   = d3.select(this);
      const col = COLORS[d.data.c] || "#888";
      const isLeaf = !d.children && !d._children;

      if (isLeaf) {{
        // small circle for leaf
        g.append("circle")
          .attr("r", 5)
          .attr("fill", col)
          .attr("stroke", d3.color(col).darker(1));
      }} else {{
        // rounded rect for branch
        const w = 140, h = 22;
        g.append("rect")
          .attr("x", -w/2).attr("y", -h/2)
          .attr("width", w).attr("height", h)
          .attr("rx", 5).attr("ry", 5)
          .attr("fill", d3.color(col).darker(2.5))
          .attr("stroke", col)
          .attr("stroke-opacity", 0.8);

        // collapse indicator
        g.append("text")
          .attr("class", "collapse-dot")
          .attr("x", 62).attr("y", 4)
          .attr("text-anchor", "middle")
          .attr("fill", col)
          .attr("font-size", "12px")
          .text(d._children ? "+" : "");
      }}

      // label
      const label = d.data.n.length > 20
        ? d.data.n.slice(0, 18) + "…"
        : d.data.n;
      g.append("text")
        .attr("dy", isLeaf ? -8 : "0.32em")
        .attr("x", 0)
        .attr("text-anchor", "middle")
        .attr("fill", col)
        .attr("font-size", isLeaf ? "9px" : "10px")
        .text(label);

      // leaf source text beneath
      if (isLeaf && d.data.t) {{
        const short = d.data.t.length > 22 ? d.data.t.slice(0,20)+"…" : d.data.t;
        g.append("text")
          .attr("class", "leaf-text")
          .attr("dy", 14)
          .attr("x", 0)
          .attr("text-anchor", "middle")
          .text(`"${{short}}"`);
      }}
    }});

    // transition existing to new position
    const nodeUpdate = nodeEnter.merge(node);
    nodeUpdate.transition().duration(250)
      .attr("transform", d => `translate(${{d.y}},${{d.x}})`);

    // update collapse indicator
    nodeUpdate.select(".collapse-dot")
      .text(d => d._children ? "+" : d.children ? "" : "");

    // exit
    node.exit()
      .transition().duration(200)
      .attr("transform", () => `translate(${{source.y}},${{source.x}})`)
      .style("opacity", 0)
      .remove();

    // save positions for transitions
    nodes.forEach(d => {{ d.x0 = d.x; d.y0 = d.y; }});

    updateInfo(fname);
  }}

  // initial draw + center view
  update(root);

  // auto-fit after first draw
  setTimeout(() => {{
    const bounds   = zoomG.node().getBBox();
    if (!bounds.width) return;
    const svgW = parseInt(svg.attr("width"))  || W;
    const svgH = parseInt(svg.attr("height")) || H;
    const pad  = 40;
    const scaleX = (svgW - pad*2) / bounds.width;
    const scaleY = (svgH - pad*2) / bounds.height;
    const scale  = Math.min(scaleX, scaleY, 1.2);
    const tx = -bounds.x * scale + pad;
    const ty = -bounds.y * scale + (svgH - bounds.height * scale) / 2;
    svg.call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(scale));
  }}, 300);

  instances[fname] = {{ root, update, svg, zoom, zoomG }};
  updateInfo(fname);
}}

// ── Info bar ──────────────────────────────────────────────────────────────────
function updateInfo(fname) {{
  const inst = instances[fname];
  if (!inst) return;
  const visible  = inst.root.descendants().length;
  const data     = TREES[fname];
  document.getElementById("node-count").textContent =
    `${{fname}}  ·  ${{data.lines}} lines  ·  ${{visible}} nodes visible  ·  ${{data.errors ? "⚠ " + data.errors + " errors" : "no errors"}}`;
}}

// ── Toolbar actions ───────────────────────────────────────────────────────────
function expandDepth(by) {{
  const inst = instances[currentFile];
  if (!inst) return;
  const {{root, update}} = inst;
  // find max currently visible depth
  const maxVis = d3.max(root.descendants(), d => d.depth);
  root.each(d => {{
    if (d._children && d.depth <= maxVis + by - 1) {{
      d.children  = d._children;
      d._children = null;
    }}
  }});
  update(root);
}}

function collapseAll() {{
  const inst = instances[currentFile];
  if (!inst) return;
  const {{root, update}} = inst;
  root.each(d => {{
    if (d.depth > 0 && d.children) {{
      d._children = d.children;
      d.children  = null;
    }}
  }});
  update(root);
}}

function expandAll() {{
  const inst = instances[currentFile];
  if (!inst) return;
  const {{root, update}} = inst;
  root.each(d => {{
    if (d._children) {{
      d.children  = d._children;
      d._children = null;
    }}
  }});
  update(root);
}}

function resetZoom() {{
  const inst = instances[currentFile];
  if (!inst) return;
  const {{svg, zoom, zoomG}} = inst;
  const bounds = zoomG.node().getBBox();
  if (!bounds.width) return;
  const svgW = svg.node().clientWidth;
  const svgH = svg.node().clientHeight;
  const pad  = 40;
  const scale = Math.min((svgW-pad*2)/bounds.width, (svgH-pad*2)/bounds.height, 1.2);
  const tx = -bounds.x*scale + pad;
  const ty = -bounds.y*scale + (svgH - bounds.height*scale)/2;
  svg.transition().duration(400)
    .call(zoom.transform, d3.zoomIdentity.translate(tx,ty).scale(scale));
}}

// ── Init first tab ────────────────────────────────────────────────────────────
initTree(FILES[0]);
</script>
</body>
</html>"""

OUT = os.path.join(REPO, "parse_tree_graph.html")
with open(OUT, "w", encoding="utf-8") as f:
    f.write(HTML)

print(f"[OK] Written: {OUT}")
print(f"     Open:    file:///{OUT.replace(os.sep, '/')}")
