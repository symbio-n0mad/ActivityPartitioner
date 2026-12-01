"""Zweisprachige Befehls- und Optionsnamen der Kommandozeile.

Der Parser wird immer in der aktuellen Sprache aufgebaut (die Hilfe zeigt
also nur deutsche *oder* englische Namen).  Damit trotzdem beide
Schreibweisen funktionieren, schreibt :func:`normalize_argv` Befehle und
Optionen der jeweils anderen Sprache vor dem Einlesen um.  Intern (``dest``)
heißen alle Optionen wie ihr deutscher Name.

Beispiel: ``actpart --lang en aufteilen --nuklid P-32 ...`` und
``actpart split --nuclide P-32 ...`` sind gleichwertig.
"""

from __future__ import annotations

import argparse

from .i18n import get_language

#: Unterbefehle: deutsch -> englisch.
COMMANDS = {
    "nuklide": "nuclides",
    "zerfall": "decay",
    "aufteilen": "split",
    "reichweite": "runs",
    "plan": "plan",
    "bedarf": "required",
    "kette": "chain",
    "toechter": "daughters",
    "rueckrechnung": "back-calc",
    "gui": "gui",
}

#: Lange Optionen: deutsch -> englisch (gleichlautende fehlen).
OPTIONS = {
    "--nuklid": "--nuclide",
    "--menge": "--amount",
    "--volumen": "--volume",
    "--spez-aktivitaet": "--specific-activity",
    "--referenz": "--reference",
    "--intervall": "--interval",
    "--anzahl": "--count",
    "--einheit": "--unit",
    "--zeigen": "--show",
    "--toechter": "--daughters",
    "--nach": "--at",
    "--bis": "--until",
    "--zeiten": "--times",
    "--je": "--each",
    "--entnahme": "--withdraw",
    "--anteil": "--share",
    "--anfang": "--initial",
    "--abgetrennt": "--separated",
    "--tochter": "--daughter",
    "--glieder": "--members",
    "--log-zeit": "--log-time",
    "--gemessen": "--measured",
    "--unsicherheit": "--uncertainty",
    "--gleichgewicht": "--equilibrium",
    "--mutter": "--parent",
    "--mutter-anfang": "--parent-initial",
    "--unsicherheit-mutter": "--parent-uncertainty",
    "--messzeit": "--measured-at",
    "--sprache": "--lang",
    "--suche": "--search",
    "--alle": "--all",
    "--molmasse": "--molar-mass",
    "--erzwingen": "--force",
}

_OPTIONS_EN_DE = {en: de for de, en in OPTIONS.items()}
_COMMANDS_EN_DE = {en: de for de, en in COMMANDS.items()}


def command(name: str) -> str:
    """Name eines Unterbefehls (deutscher Name) in der aktuellen Sprache."""
    return COMMANDS[name] if get_language() == "en" else name


def option(name: str) -> str:
    """Name einer Option (deutscher Name) in der aktuellen Sprache."""
    if name.startswith("--") and get_language() == "en":
        return OPTIONS.get(name, name)
    return name


def add(parser, *names: str, **kwargs):
    """``add_argument`` mit deutschen Namen; übersetzt sie und setzt ``dest`` deutsch.

    Beispiel: ``add(g, "-n", "--nuklid", required=True)`` legt im Englischen
    ``-n/--nuclide`` an, das Ergebnis steht aber immer in ``args.nuklid``.
    """
    long_names = [n for n in names if n.startswith("--")]
    if long_names and "dest" not in kwargs:
        kwargs["dest"] = long_names[0][2:].replace("-", "_")
    # Platzhalter in der Hilfe aus dem angezeigten Namen (nicht aus dem deutschen dest)
    takes_value = kwargs.get("action") not in ("store_true", "store_false", "version", "count")
    if long_names and takes_value and "metavar" not in kwargs:
        kwargs["metavar"] = option(long_names[0])[2:].upper().replace("-", "_")
    return parser.add_argument(*(option(n) for n in names), **kwargs)


def normalize_argv(argv: list[str]) -> list[str]:
    """Schreibt Befehle und Optionen der anderen Sprache in die aktuelle um.

    Nur Wörter an Befehls- bzw. Optionsposition werden ersetzt, Werte (z. B.
    ein Nuklid) bleiben unangetastet.
    """
    english = get_language() == "en"
    to_current = {**_OPTIONS_EN_DE} if not english else {**OPTIONS}
    commands = _COMMANDS_EN_DE if not english else COMMANDS
    result, seen_command = [], False
    skip_value = False
    for token in argv:
        if skip_value:                       # Wert von --lang
            result.append(token)
            skip_value = False
            continue
        if token.startswith("--"):
            name, eq, value = token.partition("=")
            name = to_current.get(name, name)
            result.append(name + eq + value)
            if not seen_command and name in ("--lang", "--sprache") and not eq:
                skip_value = True
            continue
        if not seen_command and not token.startswith("-"):
            seen_command = True
            result.append(commands.get(token, token))
            continue
        result.append(token)
    return result


def language_from_argv(argv: list[str]) -> str | None:
    """Liest ``--lang X`` / ``--sprache X`` (auch ``--lang=X``) vor dem eigentlichen Parsen."""
    for i, token in enumerate(argv):
        for flag in ("--lang", "--sprache"):
            if token == flag and i + 1 < len(argv):
                return argv[i + 1]
            if token.startswith(flag + "="):
                return token.split("=", 1)[1]
    return None


HelpFormatter = argparse.RawDescriptionHelpFormatter


def check_target(path: str | None, force: bool) -> None:
    """Verhindert, dass eine vorhandene Datei stillschweigend überschrieben wird.

    Raises:
        FileExistsError: wenn ``path`` existiert und ``force`` nicht gesetzt ist.
    """
    import os
    from .i18n import tr
    if path and not force and os.path.exists(path):
        raise FileExistsError(tr("Die Datei {path} gibt es schon – zum Überschreiben "
                                 "--erzwingen angeben.", path=path))


#: argparse-eigene Texte (englisch) -> deutsch.
_ARGPARSE_DE = {
    "usage: ": "Aufruf: ",
    "options": "Optionen",
    "positional arguments": "Argumente",
    "show this help message and exit": "diese Hilfe anzeigen und beenden",
    "show program's version number and exit": "Programmversion anzeigen und beenden",
    "the following arguments are required: %s": "folgende Angaben fehlen: %s",
    "unrecognized arguments: %s": "unbekannte Angaben: %s",
    "invalid choice: %(value)r (choose from %(choices)s)":
        "ungültige Auswahl: %(value)r (möglich: %(choices)s)",
    "%(prog)s: error: %(message)s\n": "%(prog)s: Fehler: %(message)s\n",
    "expected one argument": "erwartet einen Wert",
    "expected at least one argument": "erwartet mindestens einen Wert",
    "argument %(argument_name)s: %(message)s": "Angabe %(argument_name)s: %(message)s",
    "invalid %(type)s value: %(value)r": "ungültiger Wert: %(value)r",
    "not allowed with argument %s": "nicht zusammen mit %s erlaubt",
    "one of the arguments %s is required": "eine der Angaben %s ist nötig",
}


def install_argparse_translations() -> None:
    """Übersetzt die eingebauten argparse-Texte, solange Deutsch eingestellt ist.

    argparse holt seine Texte zur Laufzeit über die Modulfunktion ``_``; sie
    wird hier durch eine sprachabhängige Variante ersetzt.
    """
    original = getattr(argparse, "_actpart_original_gettext", None) or argparse._
    argparse._actpart_original_gettext = original

    def gettext(text: str) -> str:
        if get_language() == "de":
            return _ARGPARSE_DE.get(text, original(text))
        return original(text)

    argparse._ = gettext
