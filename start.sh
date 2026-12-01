#!/usr/bin/env bash
# =============================================================================
# Aktivitäts-Planer (activity-partitioning) starten
# =============================================================================
#
# Aufruf:
#   ./start.sh                         -> grafische Oberfläche (tkinter)
#   ./start.sh aufteilen -n P-32 -m "37 MBq" --intervall "7 d" --anzahl 5
#                                      -> Kommandozeile (jeder Befehl dahinter)
#   ./start.sh --help                  -> alle CLI-Befehle
#   ./start.sh --sprache en            -> Oberfläche auf Englisch
#
# WIE es gestartet wird:
#   pyproject.toml definiert zwei Einstiegspunkte ([project.scripts] und
#   [project.gui-scripts]):  actpart  und  actpart-gui.  "pip install -e ."
#   hat daraus kleine Startprogramme in .venv/bin gemacht.
#   Besonderheit dieses Projekts: "actpart" OHNE Argumente öffnet selbst die GUI
#   (siehe cli.py: kein Befehl -> cmd_gui). Darum reicht hier EIN Aufruf für
#   beides – die Argumente werden einfach durchgereicht.
#
# WANN WAS:
#   - Alltag / Ausprobieren:   ./start.sh            (dieses Skript)
#   - Skripte, Protokolle, Wiederholbares:  ./start.sh <befehl> ...  (CLI)
#   - actpart-gui:  dasselbe Fenster, aber als "GUI-Programm" registriert; der
#     Unterschied zählt nur unter Windows (kein schwarzes Konsolenfenster).
#   - dist/ActivityPlanner-*.AppImage:  gebautes Programmpaket OHNE Python/venv.
#     Neu bauen: .venv/bin/python build.py  (baut vorher auch die HTML-Doku)
#
# WARUM die venv:  Das Programm braucht numpy, matplotlib und die Nuklid-
#   datenbank "nucdb" (pyproject: von GitHub, Tag v1.4.0). In dieser venv ist
#   nucdb "editable" aus ../nc-database-editor installiert – Änderungen dort
#   wirken hier sofort. Ohne diese venv startet das Programm nicht.
set -euo pipefail
# Ordner dieses Skripts – auch wenn es über einen Symlink (z. B. ~/bin/...)
# aufgerufen wird. Bewusst KEIN "cd": relative Dateipfade, die du als Argument
# übergibst, gelten weiterhin relativ zu dem Ordner, in dem du gerade stehst.
HIER="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# Die Projekt-venv (.venv) enthält Python 3.13 und alle Abhängigkeiten.
# Wir rufen die Programme direkt aus .venv/bin auf – "source .venv/bin/activate"
# ist dafür nicht nötig (activate setzt nur PATH, mehr nicht).
if [[ ! -x "$HIER/.venv/bin/actpart" ]]; then
    echo "Fehlt: $HIER/.venv/bin/actpart" >&2
    echo "Umgebung einrichten:" >&2
    echo "  python3 -m venv .venv" >&2
    echo "  .venv/bin/pip install -e \".[test]\"" >&2
    exit 1
fi

exec "$HIER/.venv/bin/actpart" "$@"
