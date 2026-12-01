"""Textausgabe für Zerfallsketten: Kettenübersicht, Töchter-Tabellen, Rückrechnung.

Wie :mod:`activity_partitioning.report` wird dieses Modul von Kommandozeile
und Oberfläche gemeinsam benutzt.
"""

from __future__ import annotations

from .i18n import tr

import csv
import math
from datetime import datetime, timedelta
from typing import Sequence

from .chains import ChainSolution, DecayChain, InverseResult
from .schedule import display_format, format_offset, format_timepoint
from .units import (
    ACTIVITY_UNITS, N_A, fmt_number, format_activity, format_amount, format_duration,
    format_mass, format_molar_mass,
)


def chain_lines(chain: DecayChain) -> list[str]:
    """Beschreibt eine Kette samt Gleichgewichtsverhältnissen in Textzeilen."""
    lines = [tr("Zerfallskette von {head}:", head=chain.head)]
    lines += ["  " + line for line in chain.describe()]
    ratios = chain.equilibrium_ratios()
    with_eq = {n: r for n, r in ratios.items() if n != chain.head and r}
    without = [n for n, r in ratios.items() if r is None]
    lines.append("")
    if with_eq:
        lines.append(tr("Gleichgewicht (Aktivität relativ zu {head}):", head=chain.head))
        lines += [f"  {n:8s} {fmt_number(r, 6)}" for n, r in with_eq.items()]
        t_eq = chain.equilibrium_time()
        if t_eq is not None:
            lines.append(tr("  aus reiner Mutter auf 1 % eingestellt nach {duration}", duration=format_duration(t_eq)))
    if without:
        lines.append(tr("Kein Gleichgewicht mit {head}: {v} (langlebiger als die Mutter – reichert "
                        "sich an).", head=chain.head, v=', '.join(without)))
    lines += [tr("Hinweis: {note}", note=note) for note in chain.notes]
    return lines


def forward_tables(solution: ChainSolution, times: Sequence[float],
                   reference: datetime | None = None,
                   unit: str | None = None) -> tuple[list[str], list[list[str]], list[list[str]]]:
    """Tabellen der Töchter zu den gewünschten Zeitpunkten.

    Returns:
        ``(Kopfzeile, Aktivitäts-Zeilen, Stoffmengen-Zeilen)`` – je Zeile ein
        Nuklid, je Spalte ein Zeitpunkt.  Stabile Endprodukte erscheinen nur
        in der Stoffmengen-Tabelle.
    """
    chain = solution.chain
    headers = [tr("Nuklid")] + [format_timepoint(t, reference) for t in times]
    activity_rows = [[n] + [format_activity(solution.activity(n, t), unit) for t in times]
                     for n in chain.radioactive]
    amount_rows = [[n] + [format_amount(solution.atoms(n, t) / N_A) for t in times]
                   for n in chain.members]
    return headers, activity_rows, amount_rows


def forward_mass_rows(solution: ChainSolution, times: Sequence[float]) -> list[list[str]]:
    """Massen aller Glieder zu den gewünschten Zeitpunkten (:math:`m = N M / N_A`).

    Die erste Spalte nennt das Nuklid und seine Molmasse.
    """
    chain = solution.chain
    rows = []
    for n in chain.members:
        molar_mass = chain.molar_mass(n)
        rows.append([f"{n} ({format_molar_mass(molar_mass, 6)})"]
                    + [format_mass(solution.atoms(n, t) / N_A * molar_mass) for t in times])
    return rows


def molar_mass_lines(chain: DecayChain) -> list[str]:
    """Hinweise zu Molmassen, die nicht aus der Atommasse in NucDB stammen."""
    lines = []
    for name in chain.members:
        value, origin = chain.molar_mass_info(name)
        if name in chain.molar_masses or chain.nuclides[name].molar_mass is None:
            lines.append(tr("Molmasse {name}: {value} ({origin})", name=name,
                            value=format_molar_mass(value), origin=origin))
    return lines


def write_forward_csv(solution: ChainSolution, times: Sequence[float], path: str,
                      reference: datetime | None = None, unit: str = "Bq") -> None:
    """Schreibt Aktivitäten und Stoffmengen aller Glieder als CSV (Semikolon-getrennt)."""
    if unit not in ACTIVITY_UNITS:
        unit = "Bq"
    f = ACTIVITY_UNITS[unit]
    chain = solution.chain

    from .report import csv_format
    delimiter, decimal = csv_format()

    def num(x: float) -> str:
        return f"{x:.6g}".replace(".", decimal)

    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerow([tr("Zeitpunkt"), "t / s"]
                        + [f"A({n}) / {unit}" for n in chain.radioactive]
                        + [tr("n({n}) / mol", n=n) for n in chain.members]
                        + [tr("m({n}) / g", n=n) for n in chain.members])
        masses = {n: chain.molar_mass(n) for n in chain.members}
        for t in times:
            writer.writerow(
                [format_timepoint(t, reference) if reference else "", num(t)]
                + [num(solution.activity(n, t) / f) for n in chain.radioactive]
                + [num(solution.atoms(n, t) / N_A) for n in chain.members]
                + [num(solution.atoms(n, t) / N_A * masses[n]) for n in chain.members])


def _span(low: float, high: float) -> str:
    """Formatiert einen Zeitbereich; nach oben offene Bereiche als "mindestens"."""
    if math.isinf(high):
        return tr("mindestens {duration}", duration=format_duration(low))
    return f"{format_duration(low)} … {format_duration(high)}"


def inverse_lines(result: InverseResult, unit: str | None = None,
                  measured_at: datetime | None = None) -> list[str]:
    """Stellt das Ergebnis einer Rückrechnung in Textzeilen dar.

    Args:
        result: Ergebnis von ``age_from_ratio``, ``age_from_initial`` oder
            ``members_in_equilibrium``.
        unit: Aktivitätseinheit der Ausgabe.
        measured_at: Zeitpunkt der Messung; damit wird zusätzlich das Datum
            der Abtrennung angegeben.
    """
    chain = result.chain
    unc = result.relative_uncertainty
    pm = f" ± {fmt_number(unc * 100, 3)} %" if unc else ""
    lines = [tr("ANNAHMEN (das Ergebnis gilt nur, wenn sie zutreffen):")]
    lines += [f"  • {text}" for text in result.assumptions]
    lines.append("")

    def activity_block(activities: dict[str, float], indent: str = "  ", pm: str = "") -> list[str]:
        return [f"{indent}{n:8s} {format_activity(a, unit)}{pm}   "
                f"({format_amount(a / chain.lam(n) / N_A)}, "
                f"{format_mass(a / chain.lam(n) / N_A * chain.molar_mass(n))})"
                for n, a in activities.items()]

    if result.activities:                                   # Gleichgewichts-Rückrechnung
        lines.append(tr("Aktivitäten aller Glieder im Gleichgewicht (zum Messzeitpunkt):"))
        lines += activity_block(result.activities, pm=pm)
        if result.min_age is not None:
            lines.append("")
            lines.append(tr("Mindestalter (Gleichgewicht auf 1 % eingestellt): {duration} seit Abtrennung "
                            "der Mutter", duration=format_duration(result.min_age)))
    elif result.solutions:
        for index, e in enumerate(result.solutions, start=1):
            title = tr("Lösung") if len(result.solutions) == 1 else tr("Lösung {index}", index=index)
            lines.append(tr("{title}: vergangene Zeit seit Zeitpunkt 0 = {duration}  ({value} "
                            "Halbwertszeiten der Mutter)", title=title, duration=format_duration(e.time), value=fmt_number(e.time / chain.nuclides[chain.head].half_life_s)))
            if unc:
                lines.append(tr("  Bereich aus der Messunsicherheit: {span}", span=_span(e.low, e.high)))
            if measured_at is not None:
                lines.append(tr("  Zeitpunkt 0 (Abtrennung): ")
                             + (measured_at - timedelta(seconds=e.time)).strftime(display_format()))
            lines.append(tr("  Mutter {head} zum Zeitpunkt 0: {activity}", head=chain.head, activity=format_activity(e.head_initial, unit)))
            lines.append(tr("  Aktivitäten zum Messzeitpunkt:"))
            lines += activity_block(e.activities, "    ")
            lines.append("")
    elif result.min_age is not None:
        lines.append(tr("Mindestalter: {duration} seit Zeitpunkt 0 (nach oben offen)", duration=format_duration(result.min_age)))
    else:
        lines.append(tr("KEINE LÖSUNG gefunden."))
    if result.warnings:
        if lines[-1]:
            lines.append("")
        lines += [tr("ACHTUNG: {w}", w=w) for w in result.warnings]
    return lines


def assumption_lines(texts: Sequence[str]) -> list[str]:
    """Formatiert Annahmen als Block für die Vorwärtsrechnung."""
    return [tr("ANNAHMEN (das Ergebnis gilt nur, wenn sie zutreffen):")] + [f"  • {t}" for t in texts]


__all__ = ["chain_lines", "forward_tables", "forward_mass_rows", "molar_mass_lines",
           "write_forward_csv", "inverse_lines", "assumption_lines", "format_offset"]


def portion_daughter_table(data, reference: datetime | None = None,
                           unit: str | None = None) -> tuple[list[str], list[list[str]]]:
    """Tabelle der Töchter je Portion (:class:`~activity_partitioning.chains.PortionDaughters`).

    Eine Zeile je gedeckter Entnahme plus „Rest“ (Vorrat nach der letzten
    Entnahme); Spalten: Nr., Zeitpunkt, je Glied die Aktivität, Summe.
    """
    headers = [tr("Nr."), tr("Zeitpunkt")] + list(data.members) + [tr("Summe")]
    rows = []
    for number, t, portion in zip(data.numbers, data.times, data.portions):
        rows.append([str(number), format_timepoint(t, reference)]
                    + [format_activity(portion[n], unit) for n in data.members]
                    + [format_activity(sum(portion.values()), unit)])
    rows.append([tr("Rest"), format_timepoint(data.rest_time, reference)]
                + [format_activity(data.rest[n], unit) for n in data.members]
                + [format_activity(sum(data.rest.values()), unit)])
    return headers, rows


def portion_daughter_lines(data, reference: datetime | None = None,
                           unit: str | None = None) -> list[str]:
    """Annahmen, Tabelle und Hinweise der Töchter je Portion als Textzeilen."""
    from .report import format_table
    headers, rows = portion_daughter_table(data, reference, unit)
    lines = [tr("TÖCHTER JE PORTION (Kette {head}, jeweils zum Entnahmezeitpunkt)", head=data.chain.head)]
    lines += assumption_lines(data.assumptions)
    lines.append("")
    lines += format_table(headers, rows).split("\n")
    if data.hidden:
        lines.append(tr("Nicht gezeigt (Aktivität < 10⁻⁶ der Mutter): {v}", v=', '.join(data.hidden)))
    lines += [tr("Hinweis: {note}", note=note) for note in data.chain.notes]
    return lines
