"""Zeitpunkte: Eingabe als Datum/Uhrzeit oder Zeitspanne, regelmäßige Serien.

Der Rechenkern kennt nur Sekunden relativ zum Referenzzeitpunkt.  Dieses
Modul übersetzt Benutzereingaben dorthin und wieder zurück:

* **relative Angaben** – ``"0"``, ``"14 d"``, ``"1 d 12 h"``, ``"-3 d"``
* **absolute Angaben** – ``"2026-11-24"``, ``"2026-11-24 09:30"``,
  ``"24.11.2026"``, ``"24.11.2026 09:30"`` (benötigen ein Referenzdatum)
"""

from __future__ import annotations

from .i18n import date_format, tr

from datetime import datetime

from .units import UnitError, format_duration, parse_duration, parse_number

#: Akzeptierte Datumsformate (ISO und deutsch, jeweils mit optionaler Uhrzeit).
DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d",
    "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y",
    "%d.%m.%y %H:%M", "%d.%m.%y",
)

#: Ausgabeformat für Kalenderzeitpunkte.
def display_format() -> str:
    """Ausgabeformat für Kalenderzeitpunkte in der aktuellen Sprache (siehe :func:`~activity_partitioning.i18n.date_format`)."""
    return date_format()


def parse_datetime(text: str) -> datetime:
    """Liest ein Datum mit optionaler Uhrzeit (ISO- oder deutsche Schreibweise).

    ``"jetzt"``/``"now"`` liefert die aktuelle Zeit (auf Minuten gerundet),
    ``"heute"``/``"today"`` den heutigen Tag um 00:00 Uhr.
    """
    text = " ".join(str(text).split())
    if text.lower() in ("jetzt", "now"):
        return datetime.now().replace(second=0, microsecond=0)
    if text.lower() in ("heute", "today"):
        return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise UnitError(
        tr("'{text}' ist kein gültiges Datum (erwartet z. B. '2026-11-24 09:30' oder "
           "'24.11.2026').", text=text)
    )


def parse_timepoint(text: str, reference: datetime | None = None) -> float:
    """Wandelt eine Zeitangabe in Sekunden relativ zum Referenzzeitpunkt um.

    Args:
        text: Zeitspanne (``"14 d"``), ``"0"`` oder Datum (``"24.11.2026 09:30"``).
        reference: Referenzdatum; Pflicht für absolute Datumsangaben.

    Raises:
        UnitError: wenn die Angabe nicht lesbar ist oder ein Datum ohne
            Referenzdatum angegeben wurde.
    """
    text = str(text).strip()
    if not text:
        raise UnitError(tr("Es fehlt eine Zeitangabe."))
    try:
        if parse_number(text) == 0:
            return 0.0
    except UnitError:
        pass
    try:
        return parse_duration(text)
    except UnitError:
        pass
    try:
        moment = parse_datetime(text)
    except UnitError:
        raise UnitError(
            tr("'{text}' ist weder eine Zeitspanne (z. B. '14 d') noch ein Datum (z. B. "
               "'24.11.2026 09:30').", text=text)
        ) from None
    if reference is None:
        raise UnitError(
            tr("Für die Datumsangabe '{text}' wird ein Referenzdatum der Stammlösung benötigt.", text=text)
        )
    return (moment - reference).total_seconds()


def regular_times(start: float, interval: float, count: int) -> list[float]:
    """Regelmäßige Zeitpunkte :math:`t_k = t_\\mathrm{Start} + k\\,\\Delta t`, ``k = 0 ... count-1``."""
    if count < 1:
        raise UnitError(tr("Die Anzahl der Zeitpunkte muss mindestens 1 sein."))
    if count > 1 and not interval > 0:
        raise UnitError(tr("Das Intervall muss größer als null sein."))
    return [start + k * interval for k in range(count)]


def format_timepoint(t: float, reference: datetime | None = None) -> str:
    """Stellt einen Zeitpunkt dar: als Datum (mit Referenz) oder als ``"+14 d"``."""
    if reference is not None:
        from datetime import timedelta
        return (reference + timedelta(seconds=t)).strftime(display_format())
    return format_offset(t)


def format_offset(t: float) -> str:
    """Stellt eine relative Zeit mit Vorzeichen dar, z. B. ``"+14 d"``."""
    if t == 0:
        return "0"
    return ("+" if t > 0 else "−") + format_duration(abs(t))
