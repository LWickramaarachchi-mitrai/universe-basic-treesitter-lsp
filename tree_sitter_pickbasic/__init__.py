"""Tree-sitter binding for Rocket UniVerse BASIC (PickBasic).

This module provides a tree-sitter Language object for parsing PickBasic source code.

Usage:
    from tree_sitter import Parser
    from tree_sitter_pickbasic import language

    parser = Parser()
    parser.set_language(language())

    with open('program.bas', 'rb') as f:
        code = f.read()

    tree = parser.parse(code)
    print(tree.root_node)
"""

__version__ = "1.0.0"

from tree_sitter import Language

try:
    from ._binding import language as _get_language

    def language() -> Language:
        """Get the tree-sitter Language object for PickBasic."""
        return Language(_get_language())

except ImportError:
    # Fallback for development/testing without compiled extension
    import warnings
    warnings.warn(
        "tree_sitter_pickbasic._binding not found. "
        "Please run: python setup.py build_ext --inplace",
        ImportWarning
    )

    def language() -> Language:
        """Get the tree-sitter Language object for PickBasic (fallback)."""
        raise RuntimeError(
            "tree_sitter_pickbasic extension not built. "
            "Run 'pip install -e .' or 'python setup.py build_ext --inplace'"
        )

__all__ = ["language"]
