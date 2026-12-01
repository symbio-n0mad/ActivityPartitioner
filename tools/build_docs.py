"""Baut die HTML-Dokumentation (Sphinx, TOOL-SPEC 11) und legt sie ins Paket.

Aufruf im Projektordner::

    .venv/bin/pip install -e ".[docs]"
    .venv/bin/python tools/build_docs.py

Schritte:

1. MathJax 3 einmalig aus dem npm-Archiv laden (Prüfsumme wird geprüft) und
   nach ``docs/_static/mathjax`` legen – nur die Dateien, die die Formeln
   brauchen.  Damit funktionieren die Formeln offline.
2. ``sphinx-build -W`` nach ``docs/_build/html`` (Warnungen = Fehler).
3. Ergebnis nach ``activity_partitioning/_docs`` kopieren (Wheel,
   Programmpaket, *Hilfe → Dokumentation*).

Alle drei Ordner sind in ``.gitignore``: ins Git kommt nur die Quelle.
"""

from __future__ import annotations

import base64
import hashlib
import io
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MATHJAX_DIR = DOCS / "_static" / "mathjax"
HTML = DOCS / "_build" / "html"
TARGET = ROOT / "activity_partitioning" / "_docs"

MATHJAX_URL = "https://registry.npmjs.org/mathjax/-/mathjax-3.2.2.tgz"
MATHJAX_SHA512 = ("Bt+SSVU8eBG27zChVewOicYs7Xsdt40qm4+UpHyX7k0/O9NliPc+x77k1/FEsPsjKPZGJvtRZM1vO+"
                  "geW0OhGw==")
#: Benötigte Teile aus dem Archiv (Pfad unter package/es5/).
MATHJAX_PARTS = ("tex-mml-chtml.js", "output/chtml/fonts/woff-v2/")


def fetch_mathjax() -> None:
    """Lädt MathJax, falls es noch nicht in docs/_static/mathjax liegt."""
    if (MATHJAX_DIR / "tex-mml-chtml.js").is_file():
        return
    print(f"Lade MathJax: {MATHJAX_URL}")
    with urllib.request.urlopen(MATHJAX_URL, timeout=60) as response:
        data = response.read()
    digest = base64.b64encode(hashlib.sha512(data).digest()).decode()
    if digest != MATHJAX_SHA512:
        sys.exit("MathJax-Archiv: Prüfsumme stimmt nicht – abgebrochen.")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile() or not member.name.startswith("package/es5/"):
                continue
            rel = member.name[len("package/es5/"):]
            if not any(rel == p or (p.endswith("/") and rel.startswith(p))
                       for p in MATHJAX_PARTS):
                continue
            target = MATHJAX_DIR / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    (MATHJAX_DIR / "LICENSE.txt").write_text(
        "MathJax 3.2.2 – Apache License 2.0, https://www.mathjax.org/\n", encoding="utf-8")


def build() -> None:
    """sphinx-build -W und Kopie ins Paket."""
    if HTML.exists():
        shutil.rmtree(HTML)
    subprocess.run([sys.executable, "-m", "sphinx", "-W", "--keep-going", "-q", "-b", "html",
                    str(DOCS), str(HTML)], check=True)
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(HTML, TARGET, ignore=shutil.ignore_patterns(".buildinfo", ".doctrees"))
    print(f"Dokumentation: {TARGET / 'index.html'}")


def main() -> int:
    fetch_mathjax()
    try:
        build()
    except subprocess.CalledProcessError as exc:
        return exc.returncode or 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
