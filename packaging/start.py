"""Startpunkt der gebauten Fassung (AppImage bzw. ActivityPlanner.exe / actpart-cli.exe).

Ohne Argumente startet die grafische Oberfläche, mit Argumenten die
Kommandozeile (``ActivityPlanner split -n P-32 ...``).  ``--selftest``
(auch ``--selbsttest``) prüft die gebaute Fassung ohne Fenster.
"""

import sys

if __name__ == "__main__":
    if sys.argv[1:] in (["--selftest"], ["--selbsttest"]):
        from activity_partitioning.selftest import main
    else:
        from activity_partitioning.cli import main
    sys.exit(main())
