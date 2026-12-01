"""Fundort der ausführlichen HTML-Dokumentation.

Die Dokumentation wird mit Sphinx aus ``docs/`` gebaut (``python tools/build_docs.py``)
und liegt dann im Paket unter ``activity_partitioning/_docs/`` – so kommt sie ins
Wheel und ins Programmpaket.  Fehlt sie (z. B. bei einer Installation direkt aus
dem Quellcode ohne Doku-Bau), öffnet die Oberfläche die Online-Fassung.
"""

from __future__ import annotations

from pathlib import Path

#: Ordner der gebauten HTML-Dokumentation im Paket.
DOCS_DIR = Path(__file__).with_name("_docs")


def local_documentation() -> Path | None:
    """Startseite der mitinstallierten HTML-Dokumentation oder ``None``."""
    index = DOCS_DIR / "index.html"
    return index if index.is_file() else None
