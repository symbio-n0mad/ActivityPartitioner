"""Kommandozeilen-Befehle für Zerfallsketten und radioaktive Gleichgewichte.

==================  ======================================================
``kette``           Kette eines Mutternuklids und ihr Gleichgewicht anzeigen
``toechter``        Mengen aller Töchter zu beliebigen Zeitpunkten
``rueckrechnung``   Aus Messwerten auf andere Glieder und die Zeit schließen
==================  ======================================================

Die Befehle werden von :func:`activity_partitioning.cli.build_parser` über
:func:`register` eingehängt.
"""

from __future__ import annotations

from .i18n import tr
from .cli_names import HelpFormatter, add, check_target, command

import argparse

from .chain_report import (
    assumption_lines, chain_lines, forward_mass_rows, forward_tables, inverse_lines,
    molar_mass_lines, write_forward_csv,
)
from .chains import (
    ChainError, closed_system_text, initial_state_text, state_key, DecayChain, age_from_initial, age_from_ratio,
    build_initial, members_in_equilibrium, parse_separated, separated_assumption,
)
from .nuclides import canonical_name, shared_database
from .report import format_table
from .schedule import format_timepoint, parse_datetime, parse_timepoint
from .units import UnitError, parse_molar_mass, parse_number


def parse_molar_masses(items) -> dict[str, float]:
    """Liest eigene Molmassen ``NUKLID=MOLMASSE`` (auch mehrere mit ``;`` getrennt)."""
    result: dict[str, float] = {}
    for item in items or []:
        for part in str(item).split(";"):
            if not part.strip():
                continue
            name, sep, value = part.partition("=")
            if not sep or not value.strip():
                raise UnitError(tr("'{text}': erwartet wird NUKLID=MOLMASSE, z. B. "
                                   "'U-238=238,05 g/mol'.", text=part.strip()))
            result[canonical_name(name)] = parse_molar_mass(value)
    return result


def _chain(args) -> DecayChain:
    return DecayChain(shared_database(), args.nuklid,
                      parse_molar_masses(getattr(args, "molmasse", None)))


def _molar_mass_options() -> argparse.ArgumentParser:
    """Option für eigene Molmassen der Kettenglieder (Massenangaben)."""
    p = argparse.ArgumentParser(add_help=False)
    add(p, "--molmasse", nargs="+", metavar=tr("NUKLID=MOLMASSE"),
        help=tr("eigene Molmasse einzelner Glieder für Massenangaben, z. B. "
                "'U-238=238,05 g/mol' (Standard: Atommasse aus NucDB)"))
    return p


def _pair(text: str, option: str) -> tuple[str, str]:
    """Trennt ``"NUKLID=MENGE"``."""
    name, sep, value = text.partition("=")
    if not sep or not value.strip():
        raise UnitError(tr("{option} '{text}': erwartet wird NUKLID=MENGE, z. B. 'Tc-99m=500 MBq'.", option=option, text=text))
    return canonical_name(name), value.strip()


def _members(chain: DecayChain, args) -> list[str] | None:
    """Glieder für das Diagramm aus ``--glieder`` (``alle`` = sämtliche Glieder)."""
    if not args.glieder:
        return None
    if [g.lower() for g in args.glieder] in (["alle"], ["all"]):
        return list(chain.radioactive)
    names = [canonical_name(g) for g in args.glieder]
    unknown = [n for n in names if n not in chain.radioactive]
    if unknown:
        raise ChainError(tr("Nicht in der Zerfallskette von {head} (oder stabil): {v}", head=chain.head, v=', '.join(unknown)))
    return names


def _plot_options() -> argparse.ArgumentParser:
    """Zusätzliche Diagramm-Optionen für Zerfallsketten."""
    p = argparse.ArgumentParser(add_help=False)
    g = p.add_argument_group(tr("Diagramm der Kette"))
    add(g, "--glieder", nargs="+", metavar=tr("NUKLID"),
                   help=tr("zu zeichnende Glieder oder 'alle' (Standard: Mutter und die langlebigsten "
                           "Töchter, höchstens 8)"))
    add(g, "--log-zeit", action="store_true",
                   help=tr("logarithmische Zeitachse (für die großen Zerfallsreihen)"))
    return p


def _save_or_show(fig_factory, args) -> None:
    """Erzeugt das Diagramm und speichert und/oder zeigt es."""
    if not (args.plot or args.zeigen):
        return
    if args.zeigen:
        import matplotlib.pyplot as plt
        fig = fig_factory(plt.figure(figsize=(9.5, 5.6)))
    else:
        fig = fig_factory(None)
    if args.plot:
        fig.savefig(args.plot, dpi=150)
        print(tr("\nDiagramm gespeichert: {plot}", plot=args.plot))
    if args.zeigen:
        import matplotlib.pyplot as plt
        plt.show()


def cmd_kette(args) -> int:
    """Zeigt Glieder, Verzweigungen und Gleichgewichtsverhältnisse einer Kette."""
    if not args.nuklid:
        db = shared_database()
        print(tr("Jedes radioaktive Nuklid der Nukliddatenbank kann Mutter einer Kette sein "
                 "({count} mit T½ ≥ 1 s). Beispiele:", count=len(db.names())))
        print("  " + ", ".join(db.favorites()))
        print(tr("Zerfallsreihen: Th-232, U-238, U-235, Np-237"))
        return 0
    print("\n".join(chain_lines(_chain(args))))
    return 0


def cmd_toechter(args) -> int:
    """Vorwärtsrechnung: alle Glieder zu den gewünschten Zeitpunkten."""
    chain = _chain(args)
    _members(chain, args)                       # --glieder früh prüfen, nicht erst beim Zeichnen
    check_target(args.csv, args.erzwingen)
    check_target(args.plot, args.erzwingen)
    reference = parse_datetime(args.referenz) if args.referenz else None
    extra = dict(_pair(item, "--tochter") for item in args.tochter or [])
    separated: tuple[str, ...] = ()
    if args.abgetrennt:
        if args.anfang != "gleichgewicht":
            raise ChainError(tr("--abgetrennt gibt es nur mit --anfang gleichgewicht."))
        separated = parse_separated(chain, args.abgetrennt)
    solution = chain.solve(build_initial(chain, args.menge, args.anfang, extra, separated))
    times = [parse_timepoint(t, reference) for t in args.nach or []]
    if any(t < 0 for t in times):
        raise ChainError(tr("Zeitpunkte müssen nach dem Zeitpunkt 0 liegen."))
    if not times:
        times = [0.0, chain.default_horizon() / 1.5]
    unit = args.einheit

    print("\n".join(chain_lines(chain)))
    print()
    assumptions = [closed_system_text(), separated_assumption(separated) if separated
                   else initial_state_text(args.anfang)]
    if extra:
        assumptions.append(tr("Zusätzlich vorgegeben zum Zeitpunkt 0: ")
                           + ", ".join(f"{n} = {v}" for n, v in extra.items()) + ".")
    print("\n".join(assumption_lines(assumptions)))
    if reference:
        print(tr("\nZeitpunkt 0: {timepoint}", timepoint=format_timepoint(0, reference)))
    headers, activity_rows, amount_rows = forward_tables(solution, times, reference, unit)
    print(tr("\nAktivitäten:"))
    print(format_table(headers, activity_rows))
    print(tr("\nStoffmengen:"))
    print(format_table(headers, amount_rows))
    print(tr("\nMassen:"))
    print(format_table(headers, forward_mass_rows(solution, times)))
    notes = molar_mass_lines(chain)
    if notes:
        print("\n" + "\n".join(notes))
    if args.csv:
        write_forward_csv(solution, times, args.csv, reference,
                          unit if not unit.endswith("*") else "Bq")
        print(tr("\nCSV gespeichert: {csv}", csv=args.csv))

    def figure(fig):
        from .plotting import auto_time_end, plot_chain
        if args.bis:
            t_end = parse_timepoint(args.bis, reference)
        elif args.nach and max(times) > 0:
            t_end = auto_time_end(times, args.log_zeit)
        else:
            t_end = chain.default_horizon()
        return plot_chain(solution, t_end, marks=times if args.nach else [],
                          reference=reference, fig=fig, unit=unit, log=args.log,
                          members=_members(chain, args), log_time=args.log_zeit)
    _save_or_show(figure, args)
    return 0


def cmd_rueckrechnung(args) -> int:
    """Rückrechnung aus Messwerten (Gleichgewicht oder Altersbestimmung)."""
    chain = _chain(args)
    _members(chain, args)
    check_target(args.plot, args.erzwingen)
    member, value = _pair(args.gemessen, "--gemessen")
    if member not in chain.nuclides:
        raise ChainError(tr("{member} gehört nicht zur Zerfallskette von {head}.", member=member, head=chain.head))
    activity = chain.activity_from(member, value)
    unc = parse_number(args.unsicherheit) / 100.0
    separated = None
    if args.abgetrennt:
        if args.gleichgewicht:
            raise ChainError(tr("--abgetrennt beschreibt den Zustand zum Zeitpunkt 0 und gilt nur für die "
                                "Zeitbestimmung (--mutter oder --mutter-anfang)."))
        separated = parse_separated(chain, args.abgetrennt)
    if args.gleichgewicht:
        result = members_in_equilibrium(chain, member, activity, unc)
    elif args.mutter:
        unc_head = parse_number(args.unsicherheit_mutter) / 100.0
        # Unsicherheit des Verhältnisses: beide Messungen quadratisch addiert.
        result = age_from_ratio(chain, member, activity, chain.activity_from(chain.head, args.mutter),
                                (unc ** 2 + unc_head ** 2) ** 0.5, separated)
    else:
        result = age_from_initial(chain, member, activity,
                                  chain.activity_from(chain.head, args.mutter_anfang), unc,
                                  separated)
    measured_at = parse_datetime(args.messzeit) if args.messzeit else None

    print("\n".join(chain_lines(chain)))
    print()
    print("\n".join(inverse_lines(result, args.einheit, measured_at)))

    def figure(fig):
        from .plotting import plot_inverse
        return plot_inverse(result, member, activity, fig=fig, unit=args.einheit, log=args.log,
                            measured_at=measured_at, members=_members(chain, args),
                            log_time=args.log_zeit)
    _save_or_show(figure, args)
    return 0 if (result.solutions or result.activities or result.min_age is not None) else 1


def register(sub, output: argparse.ArgumentParser) -> None:
    """Hängt die Ketten-Befehle in den Hauptparser ein.

    Args:
        sub: Das ``add_subparsers``-Objekt des Hauptparsers.
        output: Eltern-Parser mit den gemeinsamen Ausgabeoptionen.
    """
    fmt = HelpFormatter
    plot_options = _plot_options()
    molar = _molar_mass_options()

    p = sub.add_parser(command("kette"), formatter_class=fmt,
        help=tr("Zerfallskette eines Mutternuklids und ihr Gleichgewicht anzeigen"),
        epilog=tr("Beispiele:\n  actpart kette            (alle hinterlegten Ketten)\n  actpart "
                  "kette -n Mo-99"))
    add(p, "-n", "--nuklid", help=tr("Mutternuklid; ohne Angabe: Liste aller Ketten"))
    p.set_defaults(func=cmd_kette)

    p = sub.add_parser(command("toechter"), parents=[output, plot_options, molar], formatter_class=fmt,
        help=tr("Mengen aller Töchter einer Zerfallskette zu beliebigen Zeitpunkten"),
        description=tr("Vorwärtsrechnung in einem geschlossenen System: Aus der Menge der Mutter zum "
                       "Zeitpunkt 0 folgen alle Töchter zu jedem späteren Zeitpunkt."),
        epilog=tr("Beispiele:\n  actpart toechter -n Mo-99 -m '1 GBq' --nach '6 h' '24 h' '3 d'\n  "
                  "actpart toechter -n Sr-90 -m '37 kBq' --anfang gleichgewicht --nach '10 a'\n  "
                  "actpart toechter -n Mo-99 -m '1 GBq' --tochter 'Tc-99m=200 MBq' --nach '6 h' "
                  "--plot kette.png\n  actpart toechter -n U-238 -m '1 g' --nach '1000 a' "
                  "--log --log-zeit --plot u238.png"))
    add(p, "-n", "--nuklid", required=True, help=tr("Mutternuklid, z. B. Mo-99"))
    add(p, "-m", "--menge", required=True,
                   help=tr("Menge der Mutter zum Zeitpunkt 0: Aktivität ('1 GBq'), Stoffmenge ('3 pmol'), "
                           "Teilchenzahl ('1e12 Teilchen') oder Masse ('1 g')"))
    add(p, "--anfang", type=state_key, default="nur-mutter", metavar=tr("ZUSTAND"),
                   help=tr("Anfangszustand der Töchter (Standard: nur-mutter)"))
    add(p, "--abgetrennt", metavar=tr("LISTE"),
                   help=tr("nur mit --anfang gleichgewicht: Glieder, die zum Zeitpunkt 0 null sind, z. B. "
                           "'Th', 'Th-230; Ra' oder 'ab Th-230'"))
    add(p, "--tochter", nargs="+", metavar=tr("NUKLID=MENGE"),
                   help=tr("einzelne Töchter zum Zeitpunkt 0 ausdrücklich vorgeben"))
    add(p, "--nach", nargs="+", metavar=tr("ZEIT"),
                   help=tr("Zeitpunkt(e): Zeitspanne ('6 h') oder Datum (braucht --referenz)"))
    add(p, "-r", "--referenz", metavar=tr("DATUM"), help=tr("Kalenderzeitpunkt des Zeitpunkts 0"))
    add(p, "--bis", metavar=tr("ZEIT"), help=tr("Ende der Zeitachse im Diagramm"))
    p.set_defaults(func=cmd_toechter)

    p = sub.add_parser(command("rueckrechnung"), parents=[output, plot_options, molar],
                       formatter_class=fmt,
        help=tr("Aus Messwerten auf andere Glieder und die vergangene Zeit schließen"),
        description=tr("Drei Aufgaben (genau eine wählen):\n  --gleichgewicht      Gleichgewicht liegt "
                       "vor: alle Glieder aus einer Messung\n  --mutter A           Mutter ebenfalls "
                       "gemessen: Zeit aus dem Verhältnis\n  --mutter-anfang A    Anfangsmenge der "
                       "Mutter bekannt: Zeit aus der Tochter\n\nDie Zeitbestimmung setzt voraus: "
                       "geschlossenes System und einen bekannten Zustand zum Zeitpunkt 0 – nur Mutter "
                       "(Standard) oder Gleichgewicht außer abgetrennten Gliedern (--abgetrennt)."),
        epilog=tr("Beispiele:\n  actpart rueckrechnung -n Sr-90 --gemessen 'Y-90=12 kBq' "
                  "--gleichgewicht\n  actpart rueckrechnung -n Mo-99 --gemessen 'Tc-99m=550 MBq' "
                  "--mutter '900 MBq' --unsicherheit 5 --unsicherheit-mutter 5\n  actpart "
                  "rueckrechnung -n Mo-99 --gemessen 'Tc-99m=550 MBq' --mutter-anfang '1 GBq' "
                  "--unsicherheit 5\n  actpart rueckrechnung -n U-238 --gemessen 'Th-230=0,5 Bq' "
                  "--mutter '1 Bq' --abgetrennt Th --unsicherheit 2   (Th-230/U-Datierung)"))
    add(p, "-n", "--nuklid", required=True, help=tr("Mutternuklid der Kette"))
    add(p, "--gemessen", required=True, metavar=tr("NUKLID=MENGE"),
                   help=tr("gemessenes Glied und sein Messwert, z. B. 'Tc-99m=550 MBq'"))
    add(p, "--unsicherheit", default="0", metavar=tr("PROZENT"),
                   help=tr("relative Unsicherheit des Messwerts in %% (Standard 0)"))
    task = p.add_mutually_exclusive_group(required=True)
    add(task, "--gleichgewicht", action="store_true",
                      help=tr("Annahme: Gleichgewicht ist eingestellt"))
    add(task, "--mutter", metavar=tr("MENGE"),
                      help=tr("zur selben Zeit gemessene Menge der Mutter"))
    add(task, "--mutter-anfang", metavar=tr("MENGE"),
                      help=tr("bekannte Menge der Mutter zum Zeitpunkt 0"))
    add(p, "--abgetrennt", metavar=tr("LISTE"),
                   help=tr("Zustand zum Zeitpunkt 0 für die Zeitbestimmung: alle Glieder im Gleichgewicht "
                           "außer diesen (null), z. B. 'Th' für die Th-230/U-Datierung. Ohne Angabe: nur "
                           "Mutter"))
    add(p, "--unsicherheit-mutter", default="0", metavar=tr("PROZENT"),
                   help=tr("relative Unsicherheit der Mutter-Messung in %% (nur mit --mutter)"))
    add(p, "--messzeit", metavar=tr("DATUM"),
                   help=tr("Zeitpunkt der Messung; dann wird das Datum des Zeitpunkts 0 ausgegeben"))
    p.set_defaults(func=cmd_rueckrechnung)
