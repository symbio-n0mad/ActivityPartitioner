"""Diagramm eines Entnahmeplans: Zerfallskurve, Entnahmen und Restaktivität.

Dargestellt werden

* die Zerfallskurve des unangetasteten Vorrats (gestrichelt),
* der tatsächliche Vorrat mit den Entnahmen als "Sägezahn",
* die Entnahmen selbst: senkrechter Sprung am Vorrat plus Marker in Höhe der
  entnommenen Aktivität, optional beschriftet.

Die zweiten Achsen zeigen **dieselben** Größen in anderen Einheiten (oben
Halbwertszeiten bzw. Zeit seit Referenz, rechts Ci statt Bq oder umgekehrt) –
es gibt also nur einen Maßstab je Richtung, nichts kann falsch abgelesen werden.

Das Modul benutzt bewusst :class:`matplotlib.figure.Figure` direkt (ohne
``pyplot``), damit dieselbe Funktion in der GUI eingebettet und auf der
Kommandozeile zum Speichern verwendet werden kann.
"""

from __future__ import annotations

from .i18n import axis_date_formats, tr

import math
from contextlib import contextmanager

import numpy as np
from matplotlib import dates as mdates
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from .core import MAX_EXPONENT, PlanResult
from .units import (
    ACTIVITY_UNITS, TIME_UNITS, activity_family, best_time_unit, best_unit, format_activity,
)

# Farben: Vorrat blau, Entnahmen orange, Hilfslinien in zurückhaltendem Grau.
COLOR_STOCK = "#2a78d6"
COLOR_WITHDRAWAL = "#eb6834"
COLOR_FAILED = "#d03b3b"
COLOR_MUTED = "#8a8985"
COLOR_TEXT = "#0b0b0b"
COLOR_TEXT_2 = "#52514e"
COLOR_GRID = "#e4e3df"
SURFACE = "#fcfcfb"

#: Farben, die vom Schema abhängen (hell = Standard, auch für gespeicherte Diagramme).
_LIGHT = {"COLOR_MUTED": "#8a8985", "COLOR_TEXT": "#0b0b0b", "COLOR_TEXT_2": "#52514e",
          "COLOR_GRID": "#e4e3df", "SURFACE": "#fcfcfb"}
_DARK = {"COLOR_MUTED": "#8f8d87", "COLOR_TEXT": "#e6e5e1", "COLOR_TEXT_2": "#b5b3ad",
         "COLOR_GRID": "#3d3c38", "SURFACE": "#262625"}


def use_dark(dark: bool) -> None:
    """Schaltet die Diagrammfarben auf das dunkle bzw. helle Schema um (GUI)."""
    globals().update(_DARK if dark else _LIGHT)


def is_dark() -> bool:
    """``True``, wenn gerade die dunklen Diagrammfarben aktiv sind."""
    return SURFACE == _DARK["SURFACE"]


@contextmanager
def light_colors():
    """Zeichnet vorübergehend hell – für gespeicherte Diagramme (druckfreundlich)."""
    dark = is_dark()
    use_dark(False)
    try:
        yield
    finally:
        use_dark(dark)

#: Bis zu so vielen Entnahmen wird jede einzelne beschriftet.
MAX_LABELS = 14


def _resolve_units(unit: str | None, top_value: float) -> tuple[str, str]:
    """Bestimmt Haupt- und Zweiteinheit der Aktivitätsachse.

    Die Zweiteinheit stammt immer aus der jeweils anderen Familie (Bq <-> Ci).
    """
    if unit in (None, "", "Bq*", "Ci*"):
        primary = best_unit(top_value, activity_family("Ci" if unit == "Ci*" else "Bq"),
                            ACTIVITY_UNITS)
    else:
        primary = unit
    other = activity_family("Bq" if primary.endswith("Ci") else "Ci")
    return primary, best_unit(top_value, other, ACTIVITY_UNITS)


def plot_plan(
    result: PlanResult,
    fig: Figure | None = None,
    unit: str | None = None,
    log: bool = False,
    annotate: bool = True,
    title: str | None = None,
) -> Figure:
    """Zeichnet einen Entnahmeplan.

    Args:
        result: Ergebnis einer Planungsrechnung (auch ohne Entnahmen – dann
            wird die reine Zerfallskurve über fünf Halbwertszeiten gezeigt).
        fig: Vorhandene Figure, die geleert und neu bezeichnet wird; ohne
            Angabe wird eine neue erzeugt.
        unit: Einheit der linken Achse (``"kBq"``, ``"µCi"`` ...) oder
            ``"Bq*"`` / ``"Ci*"`` für automatische Präfixwahl.
        log: Logarithmische Aktivitätsachse (Zerfall wird zur Geraden).
        annotate: Entnommene Aktivitäten an die Marker schreiben.
        title: Eigener Titel; Standard nennt Nuklid und Ausgangsaktivität.

    Returns:
        Die Figure (z. B. für ``fig.savefig("plan.png", dpi=150)``).
    """
    stock = result.stock
    lam = stock.lam
    half = stock.nuclide.half_life_s
    served = [w for w in result.withdrawals if w.ok]
    failed = [w for w in result.withdrawals if not w.ok]
    times = [w.time for w in result.withdrawals]

    # ---- Zeitbereich -------------------------------------------------------
    t0 = min([0.0] + times)
    t_last = max([0.0] + times)
    span = t_last - t0
    t1 = t_last + (0.15 * span if span > 0 else 5 * half)
    t1 = min(t1, MAX_EXPONENT / lam)

    # ---- x-Koordinaten: Kalenderdatum oder relative Zeit --------------------
    use_dates = stock.reference is not None
    if use_dates:
        x_ref = mdates.date2num(stock.reference)
        x_scale = 86400.0                        # matplotlib-Datumszahlen sind Tage
    else:
        x_ref = 0.0
        t_unit = best_time_unit(max(abs(t0), abs(t1)))
        x_scale = TIME_UNITS[t_unit]

    def to_x(t):
        return x_ref + np.asarray(t, dtype=float) / x_scale

    # ---- Einheiten der Aktivitätsachse -------------------------------------
    top_value = stock.activity_at(t0)
    primary, secondary = _resolve_units(unit, top_value)
    f1, f2 = ACTIVITY_UNITS[primary], ACTIVITY_UNITS[secondary]

    # ---- Kurven berechnen ---------------------------------------------------
    t_free = np.linspace(t0, t1, 400)
    y_free = stock.activity * np.exp(-lam * t_free) / f1

    # Vorrat mit Entnahmen: stückweise Exponentialkurven, an jeder Entnahme
    # springt die (referenzbezogene) Restaktivität nach unten.
    edges = [t0] + [w.time for w in served] + [t1]
    ref_left = stock.activity
    seg_t, seg_y = [], []
    for i in range(len(edges) - 1):
        if i > 0:
            w = served[i - 1]
            ref_left = max(0.0, ref_left - w.activity * math.exp(lam * w.time))
        ts = np.linspace(edges[i], edges[i + 1], 60)
        seg_t.append(ts)
        seg_y.append(ref_left * np.exp(-lam * ts) / f1)
    t_stock, y_stock = np.concatenate(seg_t), np.concatenate(seg_y)

    # ---- Zeichnen -----------------------------------------------------------
    if fig is None:
        fig = Figure(figsize=(9.5, 5.6), dpi=100)
    fig.clear()
    fig.set_facecolor(SURFACE)
    ax = fig.add_subplot(111)
    ax.set_facecolor(SURFACE)

    ax.plot(to_x(t_free), y_free, color=COLOR_MUTED, lw=1.3, ls=(0, (5, 3)), zorder=2)
    ax.plot(to_x(t_stock), y_stock, color=COLOR_STOCK, lw=2.0, zorder=3,
            solid_joinstyle="round")

    floor = None
    if log:
        # Auf der log-Achse gibt es keine Null: unteres Ende sinnvoll begrenzen.
        positive = [v for v in list(y_stock) + [w.activity / f1 for w in result.withdrawals]
                    if v > 0]
        floor = (min(positive) if positive else y_free.min()) / 3.0

    for w in served:
        lo = w.after / f1 if not log else max(w.after / f1, floor)
        ax.plot(to_x([w.time, w.time]), [w.before / f1, lo],
                color=COLOR_WITHDRAWAL, lw=2.0, zorder=4, solid_capstyle="round")
    if served:
        ax.plot(to_x([w.time for w in served]), [w.activity / f1 for w in served],
                ls="none", marker="D", ms=7, mfc=COLOR_WITHDRAWAL, mec=SURFACE, mew=1.5,
                zorder=5)
    if failed:
        ax.plot(to_x([w.time for w in failed]), [w.activity / f1 for w in failed],
                ls="none", marker="X", ms=9, mfc=COLOR_FAILED, mec=SURFACE, mew=1.2, zorder=5)

    # ---- Beschriftung der Entnahmen ----------------------------------------
    if annotate and result.withdrawals:
        rows = list(result.withdrawals)
        if len(rows) > MAX_LABELS:
            rows = [rows[0], rows[-1]]       # sonst wird es unlesbar
        for w in rows:
            # Die Beschriftung weicht der Vorratskurve aus: Läuft die Kurve
            # nach der Entnahme oberhalb des Markers weiter, steht der Text
            # darunter, sonst rechts daneben; nicht gedeckte Wünsche oben.
            if not w.ok:
                offset, ha, va = (0, 9), "center", "bottom"
            elif w.after >= w.activity * (1 - 1e-9):
                offset, ha, va = (0, -9), "center", "top"
            else:
                offset, ha, va = (9, 0), "left", "center"
            ax.annotate(
                format_activity(w.activity, primary, 3),
                xy=(float(to_x(w.time)), w.activity / f1),
                xytext=offset, textcoords="offset points",
                ha=ha, va=va, fontsize=8.5, color=COLOR_TEXT, zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", fc=SURFACE, ec="none", alpha=0.85),
            )

    # ---- Achsen -------------------------------------------------------------
    ax.set_ylabel(tr("Aktivität / {primary}", primary=primary), color=COLOR_TEXT_2)
    if log:
        ax.set_yscale("log")
        ax.set_ylim(floor, top_value / f1 * 1.6)
    else:
        ax.set_ylim(0, top_value / f1 * 1.08)
    # Kleiner Rand links, damit Marker und Beschriftung bei t0 nicht abgeschnitten werden.
    ax.set_xlim(float(to_x(t0 - 0.04 * (t1 - t0))), float(to_x(t1)))

    if use_dates:
        locator = mdates.AutoDateLocator(minticks=4, maxticks=8, interval_multiples=False)
        ax.xaxis.set_major_locator(locator)
        long_fmt, short_fmt = axis_date_formats()
        fmt = long_fmt if (t1 - t0) > 3 * 86400 else short_fmt
        ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))
        ax.set_xlabel(tr("Datum"), color=COLOR_TEXT_2)
    else:
        ax.set_xlabel(tr("Zeit nach Referenzzeitpunkt / {t_unit}", t_unit=t_unit), color=COLOR_TEXT_2)

    # Zweite y-Achse: dieselbe Aktivität in der anderen Einheitenfamilie.
    ratio = f1 / f2
    ax_r = ax.secondary_yaxis("right", functions=(lambda y: y * ratio, lambda y: y / ratio))
    ax_r.set_ylabel(tr("Aktivität / {secondary}", secondary=secondary), color=COLOR_TEXT_2)

    # Zweite x-Achse: Halbwertszeiten – oder, wenn der Zeitraum dafür zu kurz
    # ist, die verstrichene Zeit seit dem Referenzzeitpunkt.
    if (t1 - t0) >= 0.2 * half:
        top_scale, top_label = half, tr("Zeit / Halbwertszeiten ({name})", name=stock.nuclide.name)
    elif use_dates:
        u = best_time_unit(max(abs(t0), abs(t1)))
        top_scale, top_label = TIME_UNITS[u], tr("Zeit nach Referenzzeitpunkt / {u}", u=u)
    else:
        top_scale = None
    if top_scale:
        k = x_scale / top_scale
        ax_t = ax.secondary_xaxis(
            "top", functions=(lambda x: (x - x_ref) * k, lambda s: s / k + x_ref))
        ax_t.set_xlabel(top_label, color=COLOR_TEXT_2)
        ax_t.tick_params(colors=COLOR_TEXT_2, labelsize=9)
        ax_t.spines["top"].set_color(COLOR_GRID)

    ax.grid(True, color=COLOR_GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color(COLOR_GRID)
    ax_r.spines["right"].set_color(COLOR_GRID)
    for a in (ax, ax_r):
        a.tick_params(colors=COLOR_TEXT_2, labelsize=9)

    # ---- Legende und Titel --------------------------------------------------
    handles = [
        Line2D([], [], color=COLOR_STOCK, lw=2.0, label=tr("Vorrat (mit Entnahmen)")),
        Line2D([], [], color=COLOR_MUTED, lw=1.3, ls=(0, (5, 3)), label=tr("Zerfall ohne Entnahmen")),
    ]
    if served:
        handles.append(Line2D([], [], color=COLOR_WITHDRAWAL, lw=2.0, marker="D", ms=6,
                              mec=SURFACE, label=tr("Entnahme (Marker: entnommene Aktivität)")))
    if failed:
        handles.append(Line2D([], [], ls="none", marker="X", ms=8, mfc=COLOR_FAILED,
                              mec=SURFACE, label=tr("nicht gedeckt")))
    ax.legend(handles=handles, loc="best" if log else "upper right", frameon=True, facecolor=SURFACE,
              edgecolor=COLOR_GRID, fontsize=9, labelcolor=COLOR_TEXT)

    if title is None:
        title = (tr("{name}: {activity} zum Referenzzeitpunkt", name=stock.nuclide.name, activity=format_activity(stock.activity, primary)))
        if result.withdrawals:
            title += tr(", {n_served} Entnahme(n)", n_served=result.n_served)
    ax.set_title(title, color=COLOR_TEXT, fontsize=11, loc="left", pad=10)

    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------
# Zerfallsketten
# --------------------------------------------------------------------------

#: Feste Farbfolge für die Glieder einer Kette (Mutter zuerst).
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300",
                 "#6250d6", "#e34948"]
_SERIES_DASHES = ["solid", (0, (5, 2)), (0, (1, 1.5))]

#: Höchstzahl der Glieder, die ohne ausdrückliche Auswahl gezeichnet werden.
MAX_DEFAULT_MEMBERS = len(SERIES_COLORS)


def default_plot_members(chain, limit: int = MAX_DEFAULT_MEMBERS) -> list[str]:
    """Glieder, die ohne ausdrückliche Auswahl gezeichnet werden.

    Kurze Ketten werden vollständig gezeigt.  Bei langen Reihen (U-238: 20
    radioaktive Glieder) wären mehr als acht Kurven nicht mehr unterscheidbar;
    dann werden die Mutter und die langlebigsten Töchter gewählt – sie
    bestimmen die Zeitskalen des Einwachsens (bei U-238 z. B. U-234, Th-230,
    Ra-226, Pb-210, Po-210, Th-234, Rn-222).  Die Reihenfolge folgt der Kette.
    """
    names = chain.radioactive
    if len(names) <= limit:
        return list(names)
    daughters = sorted((n for n in names if n != chain.head),
                       key=lambda n: chain.nuclides[n].half_life_s, reverse=True)
    chosen = {chain.head, *daughters[:limit - 1]}
    return [n for n in names if n in chosen]


def chain_styles(chain) -> dict[str, tuple[str, object]]:
    """Feste Farbe und Strichart je Glied.

    Die Standardauswahl (:func:`default_plot_members`) bekommt die acht
    Farben mit durchgezogener Linie; weitere Glieder wiederholen die Farben
    gestrichelt bzw. gepunktet.  Die Zuordnung hängt nur von der Kette ab,
    nicht von der aktuellen Auswahl – blendet man Glieder zu oder ab, behalten
    die übrigen ihre Farbe.
    """
    default = default_plot_members(chain)
    styles = {n: (SERIES_COLORS[i], "solid") for i, n in enumerate(default)}
    extra = [n for n in chain.radioactive if n not in styles]
    for i, n in enumerate(extra):
        styles[n] = (SERIES_COLORS[i % len(SERIES_COLORS)],
                     _SERIES_DASHES[1 + (i // len(SERIES_COLORS)) % (len(_SERIES_DASHES) - 1)])
    return styles


def auto_time_end(times, log_time: bool = False) -> float:
    """Ende der Zeitachse, wenn nur Zeitpunkte vorgegeben sind.

    Linear reichen 20 % Rand; auf der logarithmischen Achse wären das nur
    0,08 Dekaden – dort wird bis zum Dreifachen gezeichnet.
    """
    return (3.0 if log_time else 1.2) * max(times)


def plot_chain(
    solution,
    t_end: float,
    marks=(),
    spans=(),
    measured=(),
    reference=None,
    fig: Figure | None = None,
    unit: str | None = None,
    log: bool = False,
    title: str | None = None,
    members=None,
    log_time: bool = False,
) -> Figure:
    """Zeichnet die Aktivitäten der Glieder einer Zerfallskette über der Zeit.

    Args:
        solution: :class:`~activity_partitioning.chains.ChainSolution`.
        t_end: Ende der Zeitachse in s (Beginn ist immer 0).
        marks: Zeitpunkte (s), die als senkrechte Linien mit Punkten auf den
            Kurven hervorgehoben werden – z. B. die abgefragten Zeiten.
        spans: Unsicherheitsbereiche ``(von, bis)`` in s, als Band hinterlegt
            (für die Rückrechnung; ``bis`` darf ``inf`` sein).
        measured: Messpunkte ``(Nuklid, Zeit in s, Aktivität in Bq)``.
        reference: Kalenderzeitpunkt für ``t = 0``; dann Datumsachse
            (nicht zusammen mit ``log_time``).
        fig: Vorhandene Figure, die geleert wird; sonst eine neue.
        unit: Aktivitätseinheit der linken Achse oder ``"Bq*"`` / ``"Ci*"``.
        log: Logarithmische Aktivitätsachse (sinnvoll bei sehr
            unterschiedlich aktiven Gliedern).
        title: Eigener Titel.
        members: Zu zeichnende Glieder; ``None`` = :func:`default_plot_members`.
            Gemessene Glieder werden immer gezeichnet.
        log_time: Logarithmische Zeitachse.  Für die großen Zerfallsreihen
            die einzige Darstellung, in der man das Einwachsen über Sekunden
            bis Jahrmillionen in einem Bild sieht.

    Returns:
        Die Figure.
    """
    chain = solution.chain
    styles = chain_styles(chain)
    wanted = default_plot_members(chain) if members is None else list(members)
    wanted += [name for name, _t, _a in measured]
    names = [n for n in chain.radioactive if n in set(wanted)]
    if not names:
        names = [chain.head]
    hidden = len(chain.radioactive) - len(names)

    if log_time:
        # Untere Grenze: deutlich vor dem Einwachsen des kurzlebigsten
        # gezeigten Glieds, höchstens 15 Größenordnungen vor dem Ende.
        shortest = min(chain.nuclides[n].half_life_s for n in names)
        t_start = min(max(t_end * 1e-15, shortest * 1e-3), t_end * 1e-3)
        times = np.geomspace(t_start, t_end, 360)
    else:
        t_start = 0.0
        times = np.linspace(0.0, t_end, 300)
    curves = solution.curves(times, names)

    top_value = max(max(values) for values in curves.values()) or 1.0
    primary, secondary = _resolve_units(unit, top_value)
    f1, f2 = ACTIVITY_UNITS[primary], ACTIVITY_UNITS[secondary]

    use_dates = reference is not None and not log_time
    if use_dates:
        x_ref, x_scale = mdates.date2num(reference), 86400.0
    else:
        t_unit = best_time_unit(t_end)
        x_ref, x_scale = 0.0, TIME_UNITS[t_unit]

    def to_x(t):
        return x_ref + np.asarray(t, dtype=float) / x_scale

    def visible(t: float) -> bool:
        return t_start <= t <= t_end and (t > 0 or not log_time)

    if fig is None:
        fig = Figure(figsize=(9.5, 5.6), dpi=100)
    fig.clear()
    fig.set_facecolor(SURFACE)
    ax = fig.add_subplot(111)
    ax.set_facecolor(SURFACE)

    floor = top_value / f1 * 1e-6
    for low, high in spans:
        low, high = max(low, t_start), min(high, t_end)
        if high > low:
            ax.axvspan(float(to_x(low)), float(to_x(high)), color=COLOR_MUTED,
                       alpha=0.16, lw=0, zorder=1)

    for name in names:
        color, dash = styles[name]
        ax.plot(to_x(times), np.asarray(curves[name]) / f1, color=color, ls=dash, lw=2.0,
                zorder=3, label=name)

    for t in marks:
        if not visible(t):
            continue
        ax.axvline(float(to_x(t)), color=COLOR_MUTED, lw=1.0, ls=(0, (2, 2)), zorder=2)
        for name in names:
            value = solution.activity(name, t) / f1
            if not log or value >= floor:
                ax.plot([float(to_x(t))], [value], marker="o", ms=6, mfc=styles[name][0],
                        mec=SURFACE, mew=1.3, zorder=4)
    for name, t, activity in measured:
        if visible(t):
            ax.plot([float(to_x(t))], [activity / f1], marker="D", ms=9, mfc=styles[name][0],
                    mec=COLOR_TEXT, mew=1.4, zorder=5)

    ax.set_ylabel(tr("Aktivität / {primary}", primary=primary), color=COLOR_TEXT_2)
    if log:
        ax.set_yscale("log")
        ax.set_ylim(floor, top_value / f1 * 2.0)
    else:
        ax.set_ylim(0, top_value / f1 * 1.08)
    if log_time:
        ax.set_xscale("log")
    ax.set_xlim(float(to_x(t_start)), float(to_x(t_end)))
    if use_dates:
        ax.xaxis.set_major_locator(
            mdates.AutoDateLocator(minticks=4, maxticks=8, interval_multiples=False))
        long_fmt, short_fmt = axis_date_formats()
        fmt = long_fmt if t_end > 3 * 86400 else short_fmt
        ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))
        ax.set_xlabel(tr("Datum"), color=COLOR_TEXT_2)
    else:
        scale_text = tr(" (logarithmisch)") if log_time else ""
        ax.set_xlabel(tr("Zeit seit Zeitpunkt 0 / {t_unit}{scale_text}", t_unit=t_unit, scale_text=scale_text), color=COLOR_TEXT_2)

    ratio = f1 / f2
    ax_r = ax.secondary_yaxis("right", functions=(lambda y: y * ratio, lambda y: y / ratio))
    ax_r.set_ylabel(tr("Aktivität / {secondary}", secondary=secondary), color=COLOR_TEXT_2)

    # Obere Achse: Zeit in Halbwertszeiten der Mutter bzw. – wenn die Mutter
    # dafür zu langlebig ist – der langlebigsten Tochter.  Bei logarithmischer
    # Zeit entfällt sie (die Halbwertszeiten stehen in der Kettenübersicht).
    head_half = chain.nuclides[chain.head].half_life_s
    scale_name, scale = chain.head, head_half
    if t_end < 0.2 * head_half:
        daughters = [n for n in chain.radioactive if n != chain.head
                     and chain.nuclides[n].half_life_s < head_half]
        if daughters:
            scale_name = max(daughters, key=lambda n: chain.nuclides[n].half_life_s)
            scale = chain.nuclides[scale_name].half_life_s
    if not log_time and 0.2 * scale <= t_end <= 500 * scale:
        k = x_scale / scale
        ax_t = ax.secondary_xaxis(
            "top", functions=(lambda x: (x - x_ref) * k, lambda s: s / k + x_ref))
        ax_t.set_xlabel(tr("Zeit / Halbwertszeiten von {scale_name}", scale_name=scale_name), color=COLOR_TEXT_2)
        ax_t.tick_params(colors=COLOR_TEXT_2, labelsize=9)
        ax_t.spines["top"].set_color(COLOR_GRID)

    ax.grid(True, color=COLOR_GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color(COLOR_GRID)
    ax_r.spines["right"].set_color(COLOR_GRID)
    for a in (ax, ax_r):
        a.tick_params(colors=COLOR_TEXT_2, labelsize=9)

    handles, labels = ax.get_legend_handles_labels()
    if measured:
        handles.append(Line2D([], [], ls="none", marker="D", ms=8, mfc=SURFACE,
                              mec=COLOR_TEXT, mew=1.4))
        labels.append(tr("Messwert"))
    if spans:
        from matplotlib.patches import Patch
        handles.append(Patch(color=COLOR_MUTED, alpha=0.16, lw=0))
        labels.append(tr("Bereich aus Messunsicherheit"))
    if hidden:
        handles.append(Line2D([], [], ls="none"))
        labels.append(tr("+ {hidden} weitere Glieder (nicht gezeigt)", hidden=hidden))
    ax.legend(handles, labels, loc="best", frameon=True, facecolor=SURFACE,
              edgecolor=COLOR_GRID, fontsize=9, labelcolor=COLOR_TEXT,
              ncols=2 if len(handles) > 6 else 1)
    ax.set_title(title or tr("Zerfallskette {head}", head=chain.head), color=COLOR_TEXT, fontsize=11,
                 loc="left", pad=10)
    fig.tight_layout()
    return fig


def _short_list(names, limit: int = 3) -> str:
    """Kurze Aufzählung für Titel: höchstens ``limit`` Namen, dann "+ N"."""
    names = list(names)
    text = ", ".join(names[:limit])
    return text + (f" + {len(names) - limit}" if len(names) > limit else "")


def plot_inverse(result, member: str, activity: float, fig: Figure | None = None,
                 unit: str | None = None, log: bool = False, measured_at=None,
                 members=None, log_time: bool = False) -> Figure:
    """Veranschaulicht eine Rückrechnung (:class:`~activity_partitioning.chains.InverseResult`).

    * Altersbestimmung: Verlauf ab reiner Mutter für die erste Lösung, alle
      Lösungszeiten als senkrechte Linien, Unsicherheitsbereiche als Band und
      der Messwert als Raute.
    * Gleichgewicht: Einwachsen der Töchter aus reiner Mutter bis zum
      Gleichgewicht; markiert ist das Mindestalter.

    Args:
        result: Ergebnis der Rückrechnung.
        member: Gemessenes Nuklid.
        activity: Gemessene Aktivität in Bq.
        measured_at: Kalenderzeitpunkt der Messung (dann Datumsachse).
        members, log_time: wie bei :func:`plot_chain`.
    """
    from datetime import timedelta
    chain = result.chain
    head_lam = chain.lam(chain.head)
    if result.solutions:
        first = result.solutions[0]
        template = result.initial or {chain.head: 1.0}
        n0 = first.head_initial / head_lam
        solution = chain.solve({name: value * n0 for name, value in template.items()})
        finite = [e.high if math.isfinite(e.high) else e.time for e in result.solutions]
        # Auf der log. Zeitachse braucht die Lösung mehr Abstand zum Rand.
        t_end = (5.0 if log_time else 1.35) * max(finite) or chain.default_horizon()
        reference = measured_at - timedelta(seconds=first.time) if measured_at else None
        spans = [(e.low, e.high) for e in result.solutions if e.high > e.low]
        return plot_chain(
            solution, t_end, marks=[e.time for e in result.solutions], spans=spans,
            measured=[(member, e.time, activity) for e in result.solutions],
            reference=reference, fig=fig, unit=unit, log=log, members=members,
            log_time=log_time,
            title=tr("Rückrechnung {head} – bei t = 0 ", head=chain.head)
                  + (tr("nur Mutter") if not result.separated
                     else tr("abgetrennt: {short_list}", short_list=_short_list(result.separated))))
    # Gleichgewicht bzw. nur Mindestalter: Einstellung aus reiner Mutter zeigen.
    t_mark = result.min_age or chain.equilibrium_time() or 0.0
    t_end = (5.0 if log_time else 1.6) * t_mark if t_mark > 0 else chain.default_horizon()
    unit_solution = chain.solve({chain.head: 1.0})
    reached = unit_solution.activity(member, t_mark)
    n0 = activity / reached if reached > 0 else activity / head_lam
    return plot_chain(
        chain.solve({chain.head: n0}), t_end, marks=[t_mark] if t_mark else [],
        measured=[(member, t_mark, activity)], fig=fig, unit=unit, log=log,
        members=members, log_time=log_time,
        title=tr("{head}: Einstellung des Gleichgewichts aus reiner Mutter (Mindestalter "
                 "markiert)", head=chain.head))
