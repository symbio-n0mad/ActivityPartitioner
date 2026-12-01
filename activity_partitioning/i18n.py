"""Mehrsprachigkeit: Deutsch (Quelle) und Englisch.

Alle Texte der Oberflächen stehen im Quelltext auf Deutsch und laufen durch
:func:`tr`.  Für jede weitere Sprache gibt es einen Katalog
``locales/<sprache>.json``, der den deutschen Text auf die Übersetzung
abbildet::

    {"Gedeckte Entnahmen: {n} von {total}": "Covered withdrawals: {n} of {total}"}

Platzhalter in geschweiften Klammern werden nach dem Übersetzen mit
:meth:`str.format` gefüllt; die Übersetzung muss dieselben Platzhalter
enthalten (geprüft in ``tests/test_i18n.py``).  Fehlt ein Eintrag, erscheint
der deutsche Text – das Programm bleibt also immer bedienbar.

Neben den Texten hängen von der Sprache ab: das Dezimalzeichen, das Format
für Datum/Uhrzeit und das Tausender-Trennzeichen, das beim Einlesen von
Zahlen als mehrdeutig gilt (siehe :func:`activity_partitioning.units.parse_number`).

Die Sprache wird in dieser Reihenfolge bestimmt:

1. ausdrücklich gesetzt (:func:`set_language`, CLI ``--lang``),
2. Umgebungsvariable ``ACTPART_LANG``,
3. gespeicherte Einstellung der Oberfläche (:func:`save_language`),
4. sonst Englisch (Vorgabe der Tool-Familie, TOOL-SPEC 9.1) – unabhängig von
   der Sprache des Betriebssystems.
"""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path

#: Unterstützte Sprachen: Kürzel -> Name in der jeweiligen Sprache.
LANGUAGES = {"de": "Deutsch", "en": "English"}

#: Sprache, in der der Quelltext geschrieben ist (braucht keinen Katalog).
SOURCE_LANGUAGE = "de"

_LOCALE_DIR = Path(__file__).with_name("locales")
_current: str | None = None


def settings_path() -> Path:
    """Datei mit den gespeicherten Einstellungen der Oberfläche."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "activity-partitioning" / "settings.json"


def _saved_language() -> str | None:
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            return json.load(fh).get("language")
    except (OSError, ValueError, AttributeError):
        return None


def save_language(lang: str) -> None:
    """Speichert die Sprache als Voreinstellung für spätere Programmstarts."""
    lang = normalize(lang)
    path = settings_path()
    data = {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        pass
    data["language"] = lang
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def normalize(lang: str | None) -> str:
    """Bringt ``"de_DE.UTF-8"``, ``"EN"``, ``"english"`` usw. auf ein unterstütztes Kürzel.

    Raises:
        ValueError: bei einer nicht unterstützten Sprache.
    """
    text = (lang or "").strip().lower()
    for code, name in LANGUAGES.items():
        if text == code or text.startswith(code + "_") or text.startswith(code + "-") \
                or text == name.lower():
            return code
    raise ValueError(f"Unsupported language / nicht unterstützte Sprache: {lang!r} "
                     f"({', '.join(LANGUAGES)})")


#: Sprache, wenn weder Umgebungsvariable noch Einstellung etwas festlegen.
DEFAULT_LANGUAGE = "en"


def detect_language() -> str:
    """Sprache ohne ausdrückliche Wahl (Umgebung, Einstellung, sonst Englisch)."""
    for candidate in (os.environ.get("ACTPART_LANG"), _saved_language()):
        if candidate:
            try:
                return normalize(candidate)
            except ValueError:
                pass
    return DEFAULT_LANGUAGE


def set_language(lang: str | None) -> str:
    """Setzt die Sprache (``None`` = automatisch) und gibt das Kürzel zurück."""
    global _current
    _current = detect_language() if lang is None else normalize(lang)
    return _current


def get_language() -> str:
    """Aktuelle Sprache; wird beim ersten Aufruf automatisch bestimmt."""
    if _current is None:
        set_language(None)
    return _current


@lru_cache(maxsize=None)
def catalog(lang: str) -> dict[str, str]:
    """Übersetzungskatalog einer Sprache (leer für Deutsch)."""
    if lang == SOURCE_LANGUAGE:
        return {}
    path = _LOCALE_DIR / f"{lang}.json"
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return {key: value for key, value in data.items() if not key.startswith("_")}


def tr(msg: str, /, **values) -> str:
    """Übersetzt ``msg`` in die aktuelle Sprache und füllt die Platzhalter.

    Args:
        msg: Deutscher Text, ggf. mit Platzhaltern wie ``{n}`` oder ``{a:.3g}``.
        values: Werte für die Platzhalter.  Ohne Werte wird der Text nicht
            formatiert (geschweifte Klammern bleiben dann unverändert).

    Returns:
        Den übersetzten Text (oder den deutschen, wenn keine Übersetzung
        vorliegt).
    """
    text = catalog(get_language()).get(msg, msg)
    return text.format(**values) if values else text


def decimal_separator() -> str:
    """Dezimalzeichen der aktuellen Sprache (Komma bzw. Punkt)."""
    return "," if get_language() == "de" else "."


def thousands_separator() -> str:
    """Tausender-Trennzeichen der aktuellen Sprache (Punkt bzw. Komma)."""
    return "." if get_language() == "de" else ","


def date_format(seconds: bool = False) -> str:
    """Format für Datum und Uhrzeit (deutsch ``24.11.2026 09:30``, sonst ISO)."""
    if get_language() == "de":
        return "%d.%m.%Y %H:%M:%S" if seconds else "%d.%m.%Y %H:%M"
    return "%Y-%m-%d %H:%M:%S" if seconds else "%Y-%m-%d %H:%M"


def axis_date_formats() -> tuple[str, str]:
    """Kurze Datumsformate für Diagrammachsen: (lange Zeiträume, kurze Zeiträume)."""
    if get_language() == "de":
        return "%d.%m.%y", "%d.%m. %H:%M"
    return "%Y-%m-%d", "%m-%d %H:%M"


def N_(msg: str, /) -> str:
    """Markiert einen Text zur Übersetzung, ohne ihn schon zu übersetzen.

    Für Texte auf Modulebene (Konstanten), die beim Import noch nicht wissen
    können, welche Sprache später gilt.  Angezeigt werden sie mit
    ``tr(KONSTANTE)``.  Der Katalog-Test findet so auch diese Texte.
    """
    return msg
