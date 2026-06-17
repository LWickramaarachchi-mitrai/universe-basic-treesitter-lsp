; =============================================================================
; repowise — PickBasic / UniVerse BASIC symbol and import queries
; tree-sitter-pickbasic >= 0.1
; =============================================================================

; ── Symbol definitions ──────────────────────────────────────────────────────

; SUBROUTINE FOO
(statement_line
  (statement
    (subroutine_statement
      (identifier) @symbol.name))) @symbol.def

; FUNCTION FOO
(statement_line
  (statement
    (function_statement
      (identifier) @symbol.name))) @symbol.def

; PROGRAM FOO
(statement_line
  (statement
    (program_statement
      (identifier) @symbol.name))) @symbol.def

; DEFFUN FOO
(statement_line
  (statement
    (deffun_statement
      (identifier) @symbol.name))) @symbol.def

; EQUATE FOO TO expr
(statement_line
  (statement
    (equate_statement
      (identifier) @symbol.name))) @symbol.def

; Labels (numeric and named)
(label_line
  (statement_label
    (identifier) @symbol.name)) @symbol.def

(label_line
  (statement_label
    (numeric_label) @symbol.name)) @symbol.def

; ── Imports / Includes ───────────────────────────────────────────────────────

; $INCLUDE BP COMMON.VARS
(include_directive
  (identifier) @import.module) @import.statement

; ── Call targets ─────────────────────────────────────────────────────────────

; CALL SUBROUTINE.NAME
(statement_line
  (statement
    (call_statement
      (identifier) @call.target)))

; GOSUB LABEL
(statement_line
  (statement
    (gosub_statement
      (identifier) @call.target)))

; PERFORM TARGET
(statement_line
  (statement
    (perform_statement
      (identifier) @call.target)))

; EXECUTE cmd (dynamic — flag but don't resolve)
(statement_line
  (statement
    (execute_statement) @call.target))

; ── File I/O Operations (Data Flow) ──────────────────────────────────────────

; READ rec FROM FILENAME, id
; Captures: FILENAME as accessed resource, rec as modified variable
(statement_line
  (statement
    (read_statement
      (expression (identifier) @var.written)
      "FROM"
      (expression (identifier) @resource.read)))) @data.flow

; WRITE rec ON FILENAME (id)
; Captures: FILENAME as accessed resource, rec as read variable
(statement_line
  (statement
    (write_statement
      (expression (identifier) @var.read)
      "ON"
      (expression (identifier) @resource.write)))) @data.flow

; DELETE rec FROM FILENAME
(statement_line
  (statement
    (delete_statement
      (expression (identifier) @resource.write)))) @data.flow

; ── Variable Declarations (Scope Analysis) ──────────────────────────────────

; DIM/DIMENSION array(size)
(statement_line
  (statement
    (dimension_statement
      (dim_specifier
        (identifier) @symbol.name)))) @symbol.def

; ── System Control Calls (Cross-File Execution) ──────────────────────────────

; CHAIN "OTHERFILE"
; Flags cross-file execution (similar to CALL but transfers control)
(statement_line
  (statement
    (chain_statement
      (expression (string_literal) @call.target)))) @call.site

; CHAIN without quotes (variable)
(statement_line
  (statement
    (chain_statement
      (expression (identifier) @call.target)))) @call.site

; ── Variable Access Tracking (For Hotspot Detection) ──────────────────────────

; Simple assignment: VAR = expr
(statement_line
  (statement
    (assignment_statement
      (identifier) @var.written))) @data.flow

; Compound assignment: VAR += expr
(statement_line
  (statement
    (assignment_statement
      (identifier) @var.written))) @data.flow

; ── Return Statements (Control Flow) ─────────────────────────────────────────

; RETURN, RETURN value
(statement_line
  (statement
    (return_statement))) @control.flow