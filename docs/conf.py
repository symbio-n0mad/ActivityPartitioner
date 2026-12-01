"""Sphinx-Konfiguration der HTML-Dokumentation (TOOL-SPEC 11).

Bauen (lädt beim ersten Mal MathJax für die Offline-Formeln)::

    python tools/build_docs.py

Das baut mit ``sphinx-build -W`` nach ``docs/_build/html`` und kopiert das
Ergebnis nach ``activity_partitioning/_docs`` – von dort kommt es ins Wheel,
ins Programmpaket und in *Hilfe → Dokumentation*.
"""

from __future__ import annotations

import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent))          # Paket ohne Installation für autodoc

import activity_partitioning  # noqa: E402

# -- Projekt -----------------------------------------------------------------

project = "Aktivitäts-Planer"
author = "symbio-n0mad"
copyright = "2026, symbio-n0mad – GPL-3.0-or-later"
version = release = activity_partitioning.__version__
language = "de"

# -- Erweiterungen -----------------------------------------------------------

extensions = [
    "myst_parser",               # Markdown-Quellen (Dokumentation.md)
    "sphinx.ext.autodoc",        # API-Referenz aus den Docstrings
    "sphinx.ext.napoleon",       # Docstrings im Google-Stil
    "sphinx.ext.viewcode",       # Quelltext neben jeder Funktion
    "sphinx.ext.mathjax",        # Formeln
]

myst_enable_extensions = ["dollarmath", "amsmath"]
myst_heading_anchors = 3         # Links wie (#1-grundidee-und-formeln) wie auf GitHub

autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_preserve_defaults = True
napoleon_google_docstring = True
napoleon_numpy_docstring = False
napoleon_use_rtype = False
napoleon_use_ivar = True

# -- Formeln: MathJax lokal (die Doku muss offline funktionieren) -------------

_MATHJAX = DOCS / "_static" / "mathjax" / "tex-mml-chtml.js"
if _MATHJAX.is_file():
    mathjax_path = "mathjax/tex-mml-chtml.js"
# sonst: Standard-CDN von Sphinx (nur beim schnellen Bauen ohne tools/build_docs.py)

# -- HTML --------------------------------------------------------------------

html_theme = "furo"
html_title = f"Aktivitäts-Planer {version}"
html_static_path = ["_static"]
html_show_sourcelink = False
html_last_updated_fmt = "%d.%m.%Y"

exclude_patterns = ["_build", "ROADMAP.md", "_static/mathjax"]
