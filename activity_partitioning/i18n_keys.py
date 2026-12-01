"""Sammelt alle übersetzbaren Texte des Pakets (für Katalogpflege und Tests).

Gefunden werden die ersten Argumente aller Aufrufe ``tr("...")`` und
``N_("...")`` mit Stringliteral.  Aufruf zur Pflege::

    python -m activity_partitioning.i18n_keys en      # fehlende Einträge auflisten

Die Ausgabe ist JSON und kann (übersetzt) in ``locales/en.json`` übernommen
werden.
"""

from __future__ import annotations

import ast
import json
import string
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).parent


def collect_keys(package_dir: Path = PACKAGE_DIR) -> dict[str, list[str]]:
    """Alle Schlüssel mit Fundstellen (``datei:zeile``)."""
    keys: dict[str, list[str]] = {}
    for path in sorted(package_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and node.args):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name not in ("tr", "N_"):
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                keys.setdefault(arg.value, []).append(f"{path.name}:{node.lineno}")
    return keys


def placeholders(text: str) -> set[str]:
    """Namen der ``{platzhalter}`` in einem Text."""
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


def main(argv: list[str]) -> int:
    lang = argv[1] if len(argv) > 1 else "en"
    path = PACKAGE_DIR / "locales" / f"{lang}.json"
    catalog = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    missing = {k: "" for k in collect_keys() if k not in catalog}
    unused = [k for k in catalog if not k.startswith("_") and k not in collect_keys()]
    json.dump({"missing": missing, "unused": unused}, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
