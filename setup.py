"""Setup script for tree_sitter_pickbasic."""

from setuptools import setup, Extension
import sys
from pathlib import Path

# Get the project root
project_root = Path(__file__).parent

# Define the C extension
extension = Extension(
    "tree_sitter_pickbasic._binding",
    sources=[str(project_root / "src" / "parser.c")],
    include_dirs=[str(project_root / "src")],
    extra_compile_args=["-std=c99"] if sys.platform != "win32" else [],
    language="c",
)

setup(
    name="tree_sitter_pickbasic",
    version="1.0.0",
    description="Tree-sitter grammar and Python binding for Rocket UniVerse BASIC (PickBasic)",
    author="novolingo.ai",
    license="MIT",
    packages=["tree_sitter_pickbasic"],
    package_data={
        "tree_sitter_pickbasic": ["*.scm"],
    },
    ext_modules=[extension],
    python_requires=">=3.8",
    install_requires=[
        "tree-sitter>=0.23.0",
    ],
    keywords=["tree-sitter", "pickbasic", "universe-basic", "rocket"],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Environment :: Console",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Natural Language :: English",
        "Programming Language :: C",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
)
