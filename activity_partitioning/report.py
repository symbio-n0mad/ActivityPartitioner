"""Aufbereitung von Ergebnissen als Tabelle, Zusammenfassung und CSV.

Wird gemeinsam von der Kommandozeile und der grafischen Oberfläche benutzt,
damit beide exakt dieselben Zahlen zeigen.
"""

from __future__ import annotations

from .i18n import N_, tr

import csv
from typing import Sequence

from .core import PlanResult, Stock
from .schedule import format_offset, format_timepoint
from .units import (
    ACTIVITY_UNITS, fmt_number, format_activity, format_amount, format_duration, format_mass,
    format_molar_mass, format_volume,
)

#: Spaltenüberschriften der Ergebnistabelle (deutsch; Anzeige über :func:`table_headers`).
HEADERS = (N_("Nr."), N_("Zeitpunkt"), "Δt", N_("Entnahme"), N_("Vorrat vorher"),
           N_("Vorrat nachher"), N_("Vorratsanteil"), N_("Volumen"), N_("Stoffmenge"), N_("Masse"),
           N_("Status"), N_("Bezeichnung"))


def table_headers() -> tuple[str, ...]:
    """Spaltenüberschriften der Ergebnistabelle in der aktuellen Sprache."""
    return tuple(tr(h) for h in HEADERS)


def csv_format() -> tuple[str, str]:
    """(Spaltentrennzeichen, Dezimalzeichen) für CSV-Dateien.

    In allen Sprachen ``,`` und ``.`` – Zahlen in Ausgabedateien sind
    sprachunabhängig, damit Skripte sie lesen können (TOOL-SPEC 8.5).  Nur die
    Spaltenüberschriften folgen der eingestellten Sprache.
    """
    return (",", ".")


def table_rows(result: PlanResult, unit: str | None = None) -> list[tuple[str, ...]]:
    """Erzeugt die Ergebnistabelle als Liste von Textzeilen (Spalten wie :data:`HEADERS`).

    Args:
        result: Das Planungsergebnis.
        unit: Aktivitätseinheit (``"kBq"``, ``"µCi"`` ...) oder ``"Bq*"`` /
            ``"Ci*"`` für automatische Präfixwahl.
    """
    ref = result.stock.reference
    rows = []
    for i, w in enumerate(result.withdrawals, start=1):
        rows.append((
            str(i),
            format_timepoint(w.time, ref),
            format_offset(w.time) if ref else "",   # ohne Datum wäre die Spalte doppelt
            format_activity(w.activity, unit),
            format_activity(w.before, unit),
            format_activity(w.after, unit),
            f"{fmt_number(w.fraction * 100, 4)} %",
            "–" if w.volume is None else format_volume(w.volume),
            format_amount(w.amount),
            "–" if w.mass is None else format_mass(w.mass),
            "ok" if w.ok else tr("NICHT GEDECKT"),
            w.label,
        ))
    return rows


def stock_lines(stock: Stock, unit: str | None = None, molar_mass_note: str = "") -> list[str]:
    """Beschreibt die Stammlösung in Textzeilen.

    Args:
        molar_mass_note: Herkunft der Molmasse (z. B. „Atommasse P-32 (NucDB,
            AME2020)“), wird hinter der Molmasse angezeigt.
    """
    n = stock.nuclide
    lines = [
        tr("Nuklid:            {name}  (T½ = {duration}, λ = {decay_constant:.4e} 1/s)", name=n.name, duration=format_duration(n.half_life_s, n.unit, 6), decay_constant=n.decay_constant),
        tr("Aktivität A₀:      {activity}  (= {activity2})", activity=format_activity(stock.activity, unit), activity2=format_activity(stock.activity, 'Ci*' if unit not in ('Ci*',) and not str(unit).endswith('Ci') else 'Bq*')),
    ]
    if stock.reference is not None:
        lines.append(tr("Referenzzeitpunkt: {timepoint}", timepoint=format_timepoint(0, stock.reference)))
    if stock.volume is not None:
        lines.append(
            tr("Volumen V₀:        {volume}  (c = {activity}/mL)", volume=format_volume(stock.volume), activity=format_activity(stock.activity / (stock.volume * 1e3), unit))
        )
    if stock.carrier_free:
        lines.append(tr("Träger:            trägerfrei, n = {amount} Radionuklid", amount=format_amount(stock.amount_at(0))))
    else:
        lines.append(
            tr("Träger:            geträgert, spez. Aktivität {activity}/mmol, n(gesamt) = "
               "{amount}", activity=format_activity(stock.specific_activity / 1e3, unit), amount=format_amount(stock.amount_at(0)))
        )
    if stock.molar_mass is not None:
        note = f"  ({molar_mass_note})" if molar_mass_note else ""
        lines.append(tr("Masse:             m = {mass}, Molmasse M = {molar_mass}{note}",
                        mass=format_mass(stock.mass_at(0)),
                        molar_mass=format_molar_mass(stock.molar_mass), note=note))
    return lines


def summary_lines(result: PlanResult, unit: str | None = None) -> list[str]:
    """Fasst ein Planungsergebnis in wenigen Textzeilen zusammen."""
    stock = result.stock
    lines = []
    n_all, n_ok = len(result.withdrawals), result.n_served
    if result.share_unit:
        lines.append(tr("Aktivität je Anteil (Gewicht 1): {activity}", activity=format_activity(result.share_unit, unit)))
    lines.append(tr("Gedeckte Entnahmen: {n_ok} von {n_all}", n_ok=n_ok, n_all=n_all))
    if result.capped:
        lines.append(tr("Hinweis: Berechnung bei {n_ok} Durchläufen abgebrochen (Obergrenze) – der "
                        "Vorrat reicht noch weiter.", n_ok=n_ok))
    lines.append(tr("Entnommen insgesamt: {activity} ({value} % des Vorrats)", activity=format_activity(result.total_withdrawn, unit), value=fmt_number(result.used_fraction * 100, 4)))
    t_end = result.end_time
    rest_end = result.remaining_ref * 2.0 ** (-t_end / stock.nuclide.half_life_s)
    lines.append(
        tr("Rest nach letzter Entnahme ({timepoint}): {activity}", timepoint=format_timepoint(t_end, stock.reference), activity=format_activity(rest_end, unit))
    )
    if result.reserve:
        lines.append(tr("  davon geforderte Reserve: {activity}", activity=format_activity(result.reserve, unit)))
    if result.remaining_volume is not None:
        lines.append(tr("Restvolumen: {volume}", volume=format_volume(result.remaining_volume)))
    if result.shortfall_ref > 0:
        lines.append(
            tr("ACHTUNG: Der Vorrat reicht nicht. Es fehlen {activity} (bezogen auf den "
               "Referenzzeitpunkt).", activity=format_activity(result.shortfall_ref, unit))
        )
    elif not result.feasible:
        lines.append(tr("ACHTUNG: Der Vorrat reicht nicht für alle Entnahmen."))
    lines.extend(result.notes)
    return lines


def format_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Setzt eine Tabelle als ausgerichteten Text (für die Kommandozeile)."""
    # Leere Spalten (z. B. Bezeichnung) werden weggelassen.
    keep = [i for i in range(len(headers)) if any(row[i].strip() for row in rows)] or [0]
    headers = [headers[i] for i in keep]
    rows = [[row[i] for i in keep] for row in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]
    def line(cells):
        return "  ".join(c.rjust(w) for c, w in zip(cells, widths)).rstrip()
    out = [line(headers), "  ".join("-" * w for w in widths)]
    out.extend(line(r) for r in rows)
    return "\n".join(out)


def write_csv(result: PlanResult, path: str, unit: str = "Bq") -> None:
    """Schreibt das Ergebnis als CSV-Datei (Semikolon-getrennt, Excel-freundlich).

    Anders als in der Bildschirmtabelle stehen hier reine Zahlen in einer
    festen Einheit, damit sich die Datei direkt weiterverarbeiten lässt.

    Args:
        result: Das Planungsergebnis.
        path: Zieldatei.
        unit: Feste Aktivitätseinheit der Zahlenspalten (Standard Bq).
    """
    if unit not in ACTIVITY_UNITS:
        unit = "Bq"
    f = ACTIVITY_UNITS[unit]
    ref = result.stock.reference

    delimiter, decimal = csv_format()

    def num(x: float | None) -> str:
        return "" if x is None else f"{x:.6g}".replace(".", decimal)

    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerow([
            tr("Nr."), tr("Zeitpunkt"), "t / d", tr("Entnahme / {unit}", unit=unit), tr("Vorrat vorher / {unit}", unit=unit),
            tr("Vorrat nachher / {unit}", unit=unit), tr("Vorratsanteil / %"), tr("Volumen / µL"), tr("Stoffmenge / mol"),
            tr("Masse / g"), tr("Status"), tr("Bezeichnung"),
        ])
        for i, w in enumerate(result.withdrawals, start=1):
            writer.writerow([
                i,
                format_timepoint(w.time, ref) if ref else "",
                num(w.time / 86400.0),
                num(w.activity / f), num(w.before / f), num(w.after / f),
                num(w.fraction * 100),
                num(None if w.volume is None else w.volume * 1e6),
                num(w.amount),
                num(w.mass),
                "ok" if w.ok else tr("nicht gedeckt"),
                w.label,
            ])
