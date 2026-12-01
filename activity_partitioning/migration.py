"""Einmalige Übernahme der früheren eigenen Nukliddatenbank nach NucDB.

Bis Version 1.4 hatte der Aktivitäts-Planer eine eigene JSON-Datenbank.
Die gebaute Fassung speicherte Änderungen in einer Kopie im Benutzerordner
(``~/.config/activity-partitioning/nuclides.json`` bzw.
``%APPDATA%\\activity-partitioning\\nuclides.json``); außerdem konnte man mit
der Umgebungsvariablen ``ACTPART_DB`` eine eigene Datei wählen.

Beim ersten Start mit NucDB werden aus diesen Dateien alle Nuklide, die
**nicht** in NucDB stehen, in die gemeinsame Ergänzungsdatenbank übernommen
(NUCDB-INTEGRATION 3.2, Punkt 4).  Die alte Datei wird danach in
``nuclides.json.migriert`` umbenannt und bleibt als Sicherung liegen.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .i18n import settings_path, tr
from .nuclides import NuclideDB, NuclideDBError, canonical_name

#: Einheiten des alten Formats in Sekunden.  Das alte Format rechnete mit dem
#: julianischen Jahr (365,25 d) – nur für das Lesen alter Dateien.
_LEGACY_SECONDS = {"s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0,
                   "a": 365.25 * 86400.0}


def legacy_files() -> list[Path]:
    """Alte Nutzerdateien, die (noch) zu übernehmen sind."""
    candidates = [settings_path().with_name("nuclides.json")]
    if os.environ.get("ACTPART_DB"):
        candidates.append(Path(os.environ["ACTPART_DB"]))
    return [p for p in candidates if p.is_file()]


def _read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return [e for e in data.get("nuklide", []) if isinstance(e, dict) and e.get("name")]


def migrate(db: NuclideDB, files: list[Path] | None = None) -> tuple[list[str], list[str]]:
    """Übernimmt Nuklide aus alten Dateien, die NucDB nicht kennt.

    Töchter werden vor ihren Müttern angelegt (stabile zuerst); ein Eintrag,
    dessen Töchter fehlen, wird übersprungen und gemeldet.

    Returns:
        ``(übernommene Namen, Probleme als Text)``.
    """
    files = legacy_files() if files is None else files
    if not files or not db.can_write:
        return [], []
    pending: dict[str, dict] = {}
    for path in files:
        try:
            for entry in _read(path):
                name = canonical_name(entry["name"])
                if name not in db and name not in pending:
                    pending[name] = entry
        except (OSError, ValueError, KeyError) as exc:
            return [], [tr("{path} ist nicht lesbar: {error}", path=path, error=exc)]
    done: list[str] = []
    problems: list[str] = []
    progress = True
    while pending and progress:
        progress = False
        for name, entry in list(pending.items()):
            decays = [(canonical_name(z["tochter"]), float(z.get("anteil", 1.0)))
                      for z in entry.get("zerfaelle", []) if z.get("tochter")]
            if any(d not in db for d, _ in decays):
                continue                                  # erst die Töchter
            try:
                if entry.get("stabil"):
                    db.save_user_nuclide(name, half_life=None, stable=True,
                                         note=entry.get("notiz") or None)
                else:
                    unit = entry.get("einheit", "d")
                    seconds = float(entry["halbwertszeit"]) * _LEGACY_SECONDS[unit]
                    db.save_user_nuclide(name, half_life=seconds, decays=decays,
                                         note=entry.get("notiz") or None)
            except (NuclideDBError, KeyError, ValueError) as exc:
                problems.append(f"{name}: {exc}")
            else:
                done.append(name)
            del pending[name]
            progress = True
    for name in pending:
        problems.append(tr("{name}: Töchter fehlen in der Nukliddatenbank", name=name))
    if not problems:
        for path in files:
            try:
                path.rename(path.with_name(path.name + ".migriert"))
            except OSError:
                pass
    return done, problems


def migration_message(db: NuclideDB) -> str | None:
    """Führt die Übernahme aus, falls nötig, und liefert eine Meldung für den Nutzer."""
    files = legacy_files()
    if not files:
        return None
    done, problems = migrate(db, files)
    lines = []
    if done:
        lines.append(tr("Aus der früheren eigenen Nukliddatenbank wurden in die gemeinsame "
                        "Ergänzungsdatenbank übernommen: {names}", names=", ".join(done)))
    elif not problems:
        lines.append(tr("Die frühere eigene Nukliddatenbank enthielt nur Nuklide, die NucDB "
                        "bereits kennt; sie wird nicht mehr benötigt."))
    if problems:
        lines.append(tr("Nicht übernommen:") + "\n  " + "\n  ".join(problems))
    return "\n".join(lines)
