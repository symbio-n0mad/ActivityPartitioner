"""Einheiten, Konstanten und das Parsen/Formatieren physikalischer Größen.

Intern rechnet das gesamte Paket ausschließlich in SI-Basiseinheiten:

==================  =========
Größe               Einheit
==================  =========
Aktivität           Bq
Stoffmenge          mol
Volumen             L
Zeit                s
==================  =========

Dieses Modul übersetzt zwischen diesen internen Werten und den im Labor
gebräuchlichen Schreibweisen (``"100 kBq"``, ``"2,5 mCi/mL"``, ``"14 d"`` ...).

Wichtige Umrechnungen:

.. math::

    1\\,\\mathrm{Ci} = 3{,}7\\cdot10^{10}\\,\\mathrm{Bq}, \\qquad
    1\\,\\mathrm{dpm} = \\tfrac{1}{60}\\,\\mathrm{Bq}, \\qquad
    n = \\frac{N}{N_\\mathrm{A}}
"""

from __future__ import annotations

from .i18n import decimal_separator, thousands_separator, tr

import math
import re
from dataclasses import dataclass

from nucdb import physics as _nucdb_physics
from nucdb import units as _nucdb_units

#: Avogadro-Konstante in 1/mol (exakt seit SI-Neudefinition 2019), aus NucDB.
N_A = _nucdb_physics.AVOGADRO

#: 1 Curie in Becquerel (exakt per Definition).
CURIE = 3.7e10

#: Aktivitätseinheiten -> Faktor nach Bq.
ACTIVITY_UNITS: dict[str, float] = {
    "Bq": 1.0,
    "kBq": 1e3,
    "MBq": 1e6,
    "GBq": 1e9,
    "TBq": 1e12,
    "pCi": CURIE * 1e-12,
    "nCi": CURIE * 1e-9,
    "µCi": CURIE * 1e-6,
    "mCi": CURIE * 1e-3,
    "Ci": CURIE,
    "dpm": 1.0 / 60.0,
}

#: Stoffmengen-/Teilchenzahleinheiten -> Faktor nach mol.
AMOUNT_UNITS: dict[str, float] = {
    "mol": 1.0,
    "mmol": 1e-3,
    "µmol": 1e-6,
    "nmol": 1e-9,
    "pmol": 1e-12,
    "fmol": 1e-15,
    "Teilchen": 1.0 / N_A,
}

#: Masseneinheiten -> Faktor nach g (Faktoren aus NucDB, NUCDB-INTEGRATION 1.5).
MASS_UNITS: dict[str, float] = {
    unit: _nucdb_units.convert(1.0, unit, "g", "mass") for unit in ("g", "mg", "µg", "ng", "pg")
}
MASS_UNITS["kg"] = 1e3
MASS_UNITS["fg"] = 1e-15

#: Molmassen-Einheiten -> Faktor nach g/mol.
MOLAR_MASS_UNITS: dict[str, float] = {"g/mol": 1.0, "kg/mol": 1e3, "mg/mol": 1e-3}

#: Molare Konzentrationen -> Faktor nach mol/L.
MOLAR_UNITS: dict[str, float] = {
    "M": 1.0,
    "mM": 1e-3,
    "µM": 1e-6,
    "nM": 1e-9,
    "pM": 1e-12,
}

#: Volumeneinheiten -> Faktor nach L.
VOLUME_UNITS: dict[str, float] = {
    "L": 1.0,
    "mL": 1e-3,
    "µL": 1e-6,
    "nL": 1e-9,
}

#: Zeiteinheiten -> Faktor nach s.  Ein Jahr ist das julianische Jahr (365,25 d).
# Die Faktoren kommen aus NucDB, damit alle Tools gleich rechnen – insbesondere
# das Jahr (1 a = 365,2422 d, tropisches Jahr wie in NUBASE2020 und DDEP).
# Nur die Woche kennt NucDB nicht; sie ist als 7 Tage hier ergänzt.
TIME_UNITS: dict[str, float] = {
    **{unit: _nucdb_units.to_base(1.0, unit, "time") for unit in ("s", "min", "h", "d", "a")},
    "w": 7 * _nucdb_units.to_base(1.0, "d", "time"),
}

# Alternative Schreibweisen, die beim Parsen akzeptiert werden.
_ALIASES: dict[str, str] = {
    "l": "L", "ml": "mL", "µl": "µL", "nl": "nL", "ug": "µg", "mcg": "µg",
    "gramm": "g", "gram": "g", "grams": "g",
    "atome": "Teilchen", "atoms": "Teilchen", "N": "Teilchen",
    "particles": "Teilchen", "particle": "Teilchen",
    "sec": "s", "sek": "s", "m": "min", "std": "h", "hr": "h",
    "t": "d", "tag": "d", "tage": "d", "day": "d", "days": "d",
    "wo": "w", "woche": "w", "wochen": "w", "week": "w", "weeks": "w",
    "y": "a", "yr": "a", "j": "a", "jahr": "a", "jahre": "a",
}

_NUMBER_RE = re.compile(r"^\s*([+-]?[0-9.,]+(?:[eE][+-]?[0-9]+)?)\s*(.*?)\s*$")


class UnitError(ValueError):
    """Eine Eingabe konnte nicht als Zahl mit Einheit interpretiert werden."""


def _normalize(unit: str) -> str:
    """Vereinheitlicht die Schreibweise des Mikro-Präfixes (``u``, ``μ`` -> ``µ``)."""
    unit = unit.strip().replace("μ", "µ")  # griechisches My -> Mikro-Zeichen
    if len(unit) > 1 and unit[0] == "u":
        unit = "µ" + unit[1:]
    return unit


def _lookup(unit: str, table: dict[str, float]) -> float | None:
    """Sucht ``unit`` in ``table``; tolerant gegenüber Aliasen und Groß-/Kleinschreibung.

    Die Groß-/Kleinschreibung wird nur ignoriert, wenn das Ergebnis eindeutig
    ist (``mbq`` -> ``MBq``).  ``mM``/``MM`` oder ``mCi``/``MCi`` bleiben so
    unterscheidbar.
    """
    unit = _normalize(unit)
    if unit in table:
        return table[unit]
    alias = _ALIASES.get(unit) or _ALIASES.get(unit.lower())
    if alias in table:
        return table[alias]
    matches = [k for k in table if k.lower() == unit.lower()]
    if len(matches) == 1:
        return table[matches[0]]
    return None


#: Zahl mit genau einem Trennzeichen pro Dreiergruppe, z. B. ``1.500`` oder ``12,500,000``.
_GROUPED_RE = re.compile(r"[+-]?[1-9]\d{0,2}(?:([.,])\d{3})+")


def parse_number(text: str) -> float:
    """Wandelt Text in eine Zahl um.

    Komma und Punkt gelten beide als Dezimalzeichen (``2,5`` = ``2.5``),
    ``1e6`` ist erlaubt.  Eine Ausnahme schützt vor folgenschweren
    Verwechslungen: Sieht die Zahl wie eine Tausendergruppierung im
    Tausender-Trennzeichen der aktuellen Sprache aus (deutsch ``1.500``,
    englisch ``1,500``), ist unklar, ob 1,5 oder 1500 gemeint ist – dann gibt
    es eine Fehlermeldung statt eines um den Faktor 1000 falschen Werts.

    Raises:
        UnitError: bei ungültigen oder mehrdeutigen Zahlen.
    """
    raw = str(text).strip()
    grouped = _GROUPED_RE.fullmatch(raw)
    if grouped and grouped.group(1) == thousands_separator():
        sep = grouped.group(1)
        if raw.count(sep) == 1:
            raise UnitError(tr(
                "'{text}' ist mehrdeutig (Tausendertrennzeichen oder Dezimalzeichen?). Bitte "
                "{plain} oder {decimal} schreiben.", text=raw, plain=raw.replace(sep, ""),
                decimal=raw.replace(sep, decimal_separator())))
        raise UnitError(tr("'{text}': Bitte ohne Tausendertrennzeichen schreiben, z. B. {plain}.",
                           text=raw, plain=raw.replace(sep, "")))
    try:
        return float(raw.replace(",", "."))
    except ValueError:
        raise UnitError(tr("'{text}' ist keine gültige Zahl.", text=text)) from None


def split_value_unit(text: str) -> tuple[float, str]:
    """Trennt ``"2,5 mCi/mL"`` in ``(2.5, "mCi/mL")``."""
    m = _NUMBER_RE.match(str(text))
    if not m:
        raise UnitError(tr("'{text}' konnte nicht als 'Zahl Einheit' gelesen werden.", text=text))
    return parse_number(m.group(1)), m.group(2)


@dataclass(frozen=True)
class Quantity:
    """Eine geparste Mengenangabe in SI-Einheiten.

    Attributes:
        kind: ``"activity"`` (Wert in Bq), ``"amount"`` (Wert in mol) oder
            ``"mass"`` (Wert in g).
        value: Zahlenwert in Bq, mol bzw. g – ggf. bezogen auf ``per``.
        per: ``None`` (absolute Menge), ``"volume"`` (Wert pro Liter, also eine
            Konzentration), ``"amount"`` (Wert pro mol, also eine molare
            Aktivität) oder ``"mass"`` (Wert pro g, spezifische Aktivität
            je Masse).
    """

    kind: str
    value: float
    per: str | None = None


def parse_quantity(text: str) -> Quantity:
    """Liest eine Mengenangabe mit beliebiger unterstützter Einheit.

    Unterstützt werden

    * Aktivitäten: ``"100 kBq"``, ``"2 mCi"``, ``"5000 dpm"``
    * Aktivitätskonzentrationen: ``"37 MBq/mL"``, ``"1 mCi/mL"``
    * Stoffmengen und Teilchenzahlen: ``"3 pmol"``, ``"1e12 Teilchen"``
    * Massen: ``"1 g"``, ``"250 µg"`` (umrechnen braucht die Molmasse)
    * (Teilchen-, Massen-)Konzentrationen: ``"2 nM"``, ``"5 pmol/µL"``,
      ``"1e9 Teilchen/mL"``, ``"1 mg/mL"``
    * spezifische Aktivitäten: ``"1,85 TBq/mmol"``, ``"50 Ci/mmol"``, ``"10 GBq/mg"``

    Returns:
        Die Angabe als :class:`Quantity` in SI-Einheiten.

    Raises:
        UnitError: wenn Zahl oder Einheit nicht erkannt werden.
    """
    value, unit = split_value_unit(text)
    if not unit:
        raise UnitError(tr("Bei '{text}' fehlt die Einheit (z. B. kBq, mCi, pmol, nM).", text=text))

    numerator, _, denominator = unit.partition("/")
    numerator, denominator = numerator.strip(), denominator.strip()

    # Molare Konzentration (M, mM, ...) ist bereits "pro Liter".
    if not denominator and (f := _lookup(numerator, MOLAR_UNITS)) is not None \
            and _lookup(numerator, ACTIVITY_UNITS) is None \
            and _lookup(numerator, AMOUNT_UNITS) is None:
        return Quantity("amount", value * f, "volume")

    if (f := _lookup(numerator, ACTIVITY_UNITS)) is not None:
        kind = "activity"
    elif (f := _lookup(numerator, AMOUNT_UNITS)) is not None:
        kind = "amount"
    elif (f := _lookup(numerator, MASS_UNITS)) is not None:
        kind = "mass"
    else:
        raise UnitError(tr("Unbekannte Einheit '{numerator}' in '{text}'.", numerator=numerator, text=text))
    value *= f

    if not denominator:
        return Quantity(kind, value, None)
    if (f := _lookup(denominator, VOLUME_UNITS)) is not None:
        return Quantity(kind, value / f, "volume")
    if kind == "activity" and (f := _lookup(denominator, AMOUNT_UNITS)) is not None:
        return Quantity(kind, value / f, "amount")
    if kind == "activity" and (f := _lookup(denominator, MASS_UNITS)) is not None:
        return Quantity(kind, value / f, "mass")
    raise UnitError(tr("Unbekannte Bezugseinheit '{denominator}' in '{text}'.", denominator=denominator, text=text))


def parse_activity(text: str) -> float:
    """Liest eine absolute Aktivität (z. B. ``"100 kBq"``) und gibt Bq zurück."""
    q = parse_quantity(text)
    if q.kind != "activity" or q.per is not None:
        raise UnitError(tr("'{text}' ist keine Aktivität (erwartet z. B. '100 kBq' oder '2 µCi').", text=text))
    return q.value


def parse_specific_activity(text: str, molar_mass: float | None = None) -> float:
    """Liest eine spezifische Aktivität und gibt Bq/mol zurück.

    Erlaubt sind Angaben je Stoffmenge (``"50 Ci/mmol"``) und je Masse
    (``"10 GBq/mg"``); diese werden mit der Molmasse :math:`M` (g/mol) des
    Materials umgerechnet: :math:`a_n = a_m \\cdot M`.

    Raises:
        UnitError: bei anderen Angaben oder wenn für eine Angabe je Masse die
            Molmasse fehlt.
    """
    q = parse_quantity(text)
    if q.kind == "activity" and q.per == "amount":
        return q.value
    if q.kind == "activity" and q.per == "mass":
        if not molar_mass:
            raise UnitError(tr("Für eine spezifische Aktivität je Masse ('{text}') wird die "
                               "Molmasse benötigt.", text=text))
        return q.value * molar_mass
    raise UnitError(
        tr("'{text}' ist keine spezifische Aktivität (erwartet z. B. '1,85 TBq/mmol' oder "
           "'10 GBq/mg').", text=text)
    )


def parse_mass(text: str) -> float:
    """Liest eine Masse (z. B. ``"250 µg"``) und gibt Gramm zurück."""
    q = parse_quantity(text)
    if q.kind != "mass" or q.per is not None:
        raise UnitError(tr("'{text}' ist keine Masse (erwartet z. B. '1 g' oder '250 µg').",
                           text=text))
    return q.value


def parse_molar_mass(text: str) -> float:
    """Liest eine Molmasse und gibt g/mol zurück.

    Eine Zahl ohne Einheit gilt als g/mol (``"238,05"`` = ``"238,05 g/mol"``).

    Raises:
        UnitError: bei unlesbarer Angabe oder einem Wert ≤ 0.
    """
    raw = str(text).strip()
    m = _NUMBER_RE.match(raw)
    if not m:
        raise UnitError(tr("'{text}' ist keine Molmasse (erwartet z. B. '238,05 g/mol').",
                           text=text))
    value = parse_number(m.group(1))
    unit = m.group(2).replace(" ", "") or "g/mol"
    factor = MOLAR_MASS_UNITS.get(unit) or MOLAR_MASS_UNITS.get(unit.replace("u", "µ"))
    if factor is None and unit.lower() in ("u", "da"):
        factor = 1.0              # relative Atommasse: Zahlenwert = Molmasse in g/mol
    if factor is None:
        raise UnitError(tr("'{text}' ist keine Molmasse (erwartet z. B. '238,05 g/mol').",
                           text=text))
    if not value > 0:
        raise UnitError(tr("Die Molmasse muss größer als null sein."))
    return value * factor


def parse_volume(text: str) -> float:
    """Liest ein Volumen (z. B. ``"250 µL"``) und gibt Liter zurück."""
    value, unit = split_value_unit(text)
    f = _lookup(unit, VOLUME_UNITS)
    if f is None:
        raise UnitError(tr("'{text}' ist kein Volumen (erwartet z. B. '250 µL' oder '1 mL').", text=text))
    return value * f


def parse_duration(text: str) -> float:
    """Liest eine Zeitspanne (z. B. ``"14 d"``, ``"6 h"``, ``"2 w"``) und gibt Sekunden zurück.

    Mehrteilige Angaben wie ``"1 d 12 h"`` werden aufsummiert.
    """
    parts = re.findall(r"([+-]?[0-9.,]+(?:[eE][+-]?[0-9]+)?)\s*([A-Za-zµμ]+)", str(text))
    rest = re.sub(r"([+-]?[0-9.,]+(?:[eE][+-]?[0-9]+)?)\s*([A-Za-zµμ]+)", "", str(text))
    if not parts or rest.strip():
        raise UnitError(tr("'{text}' ist keine Zeitspanne (erwartet z. B. '14 d', '6 h', '1 d 12 h').", text=text))
    total = 0.0
    for number, unit in parts:
        f = _lookup(unit, TIME_UNITS)
        if f is None:
            raise UnitError(tr("Unbekannte Zeiteinheit '{unit}' in '{text}'.", unit=unit, text=text))
        total += parse_number(number) * f
    return total


# --------------------------------------------------------------------------
# Formatierung
# --------------------------------------------------------------------------

_BQ_LADDER = ["Bq", "kBq", "MBq", "GBq", "TBq"]
_CI_LADDER = ["pCi", "nCi", "µCi", "mCi", "Ci"]
_MOL_LADDER = ["fmol", "pmol", "nmol", "µmol", "mmol", "mol"]
_MASS_LADDER = ["fg", "pg", "ng", "µg", "mg", "g", "kg"]
_VOL_LADDER = ["nL", "µL", "mL", "L"]


def fmt_number(value: float, digits: int = 4) -> str:
    """Formatiert eine Zahl mit ``digits`` signifikanten Stellen.

    Das Dezimalzeichen folgt der Sprache (deutsch Komma, englisch Punkt).
    """
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    sep = decimal_separator()
    text = f"{value:.{digits}g}"
    if "e" in text:
        mantissa, exponent = text.split("e")
        return f"{mantissa.replace('.', sep)}e{int(exponent)}"
    return text.replace(".", sep)


def unit_label(unit: str) -> str:
    """Anzeigename einer Einheit (``Teilchen`` heißt im Englischen ``particles``)."""
    return tr("Teilchen") if unit == "Teilchen" else unit


def best_unit(value: float, ladder: list[str], table: dict[str, float]) -> str:
    """Wählt aus ``ladder`` die Einheit, in der ``value`` zwischen 1 und 1000 liegt."""
    value = abs(value)
    chosen = ladder[0]
    for unit in ladder:
        if value >= table[unit] * 0.9995:
            chosen = unit
    return chosen


def activity_family(unit: str | None) -> list[str]:
    """Gibt die Einheitenleiter (Bq- oder Ci-Familie) zu einer Einheit zurück."""
    return _CI_LADDER if unit and unit.endswith("Ci") else _BQ_LADDER


def format_activity(bq: float, unit: str | None = None, digits: int = 4) -> str:
    """Formatiert eine Aktivität.

    Args:
        bq: Aktivität in Bq.
        unit: Feste Einheit (``"kBq"``, ``"µCi"`` ...), ``"Bq*"`` bzw. ``"Ci*"``
            für automatische Präfixwahl innerhalb der Familie oder ``None``
            (= ``"Bq*"``).
        digits: Anzahl signifikanter Stellen.
    """
    if unit in (None, "", "Bq*"):
        unit = best_unit(bq, _BQ_LADDER, ACTIVITY_UNITS)
    elif unit == "Ci*":
        unit = best_unit(bq, _CI_LADDER, ACTIVITY_UNITS)
    return f"{fmt_number(bq / ACTIVITY_UNITS[unit], digits)} {unit}"


def format_amount(mol: float, digits: int = 4) -> str:
    """Formatiert eine Stoffmenge mit passendem Präfix (fmol ... mol)."""
    unit = best_unit(mol, _MOL_LADDER, AMOUNT_UNITS)
    return f"{fmt_number(mol / AMOUNT_UNITS[unit], digits)} {unit}"


def format_mass(gram: float, digits: int = 4) -> str:
    """Formatiert eine Masse mit passendem Präfix (fg ... kg)."""
    unit = best_unit(gram, _MASS_LADDER, MASS_UNITS)
    return f"{fmt_number(gram / MASS_UNITS[unit], digits)} {unit}"


def format_molar_mass(g_per_mol: float, digits: int = 7) -> str:
    """Formatiert eine Molmasse, z. B. ``"238,0508 g/mol"``."""
    return f"{fmt_number(g_per_mol, digits)} g/mol"


def format_volume(litre: float, digits: int = 4) -> str:
    """Formatiert ein Volumen mit passendem Präfix (nL ... L)."""
    unit = best_unit(litre, _VOL_LADDER, VOLUME_UNITS)
    return f"{fmt_number(litre / VOLUME_UNITS[unit], digits)} {unit}"


def best_time_unit(seconds: float) -> str:
    """Wählt eine gut lesbare Zeiteinheit für eine Zeitspanne."""
    s = abs(seconds)
    if s < 120:
        return "s"
    if s < 2 * 3600:
        return "min"
    if s < 2 * 86400:
        return "h"
    if s < 3 * TIME_UNITS["a"]:
        return "d"
    return "a"


def format_duration(seconds: float, unit: str | None = None, digits: int = 4) -> str:
    """Formatiert eine Zeitspanne, z. B. ``"14,27 d"``."""
    unit = unit or best_time_unit(seconds)
    return f"{fmt_number(seconds / TIME_UNITS[unit], digits)} {unit}"
