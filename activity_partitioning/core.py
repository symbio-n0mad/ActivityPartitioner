"""Rechenkern: Zerfall, Stammlösung und das Aufteilen von Aktivität auf Zeitpunkte.

Grundlage ist das Zerfallsgesetz

.. math::

    A(t) = A_0 \\, e^{-\\lambda t}, \\qquad \\lambda = \\frac{\\ln 2}{T_{1/2}}

mit der Aktivität :math:`A_0` zum Referenzzeitpunkt :math:`t = 0`.

**Die zentrale Idee** aller Planungsrechnungen: Eine Entnahme der Aktivität
:math:`A_i` zum Zeitpunkt :math:`t_i` entspricht – auf den Referenzzeitpunkt
zurückgerechnet – der Aktivität

.. math::

    a_i = A_i \\, e^{\\lambda t_i}

Diese *referenzbezogenen* Aktivitäten zerfallen rechnerisch nicht mehr und
dürfen deshalb einfach addiert werden.  Ein Plan ist genau dann durchführbar,
wenn

.. math::

    \\sum_i A_i \\, e^{\\lambda t_i} \\; \\le \\; A_0

gilt.  Der Quotient :math:`f_i = a_i / A_0` ist zugleich der **Volumenanteil**
der Stammlösung, der für Entnahme :math:`i` benötigt wird – unabhängig davon,
*wann* pipettiert wird.  Man kann die Portionen also auch sofort aliquotieren.

Alle Aufgaben sind damit geschlossen lösbar; ein numerischer Löser ist nicht
nötig (die Tests prüfen die Formeln zusätzlich gegen SciPy).

Zeiten sind in diesem Modul immer Sekunden relativ zum Referenzzeitpunkt
(negativ = vor dem Referenzzeitpunkt, z. B. bei einem Kalibrierdatum in der
Zukunft), Aktivitäten immer Bq.
"""

from __future__ import annotations

from .i18n import tr

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from .nuclides import Nuclide
from .units import N_A, Quantity, parse_quantity

#: Relative Toleranz für "reicht gerade noch"-Vergleiche (Rundungsfehler).
REL_TOL = 1e-9

#: Größter zulässiger Exponent :math:`\lambda t` (ca. 1000 Halbwertszeiten).
MAX_EXPONENT = 700.0

#: Obergrenze für die Zahl der Durchläufe bei der Reichweitenberechnung.
MAX_RUNS = 100_000


class PlanError(ValueError):
    """Eine Planung ist mit den gegebenen Eingaben nicht berechenbar."""


def growth(lam: float, t: float) -> float:
    """Rückrechnungsfaktor :math:`e^{\\lambda t}` auf den Referenzzeitpunkt.

    Raises:
        PlanError: wenn ``t`` so weit in der Zukunft liegt, dass praktisch
            keine Aktivität mehr vorhanden ist (über ~1000 Halbwertszeiten).
    """
    x = lam * t
    if x > MAX_EXPONENT:
        raise PlanError(
            tr("Ein Zeitpunkt liegt mehr als ca. 1000 Halbwertszeiten nach dem "
               "Referenzzeitpunkt – dort ist keine Aktivität mehr vorhanden.")
        )
    return math.exp(x)


def decay(a0: float, lam: float, t: float) -> float:
    """Aktivität nach der Zeit ``t``: :math:`A(t) = A_0 e^{-\\lambda t}`."""
    return a0 * math.exp(-lam * t)


def time_to_activity(a0: float, target: float, lam: float) -> float:
    """Zeit, nach der die Aktivität von ``a0`` auf ``target`` gefallen ist.

    .. math:: t = \\frac{1}{\\lambda} \\ln\\frac{A_0}{A_\\mathrm{Ziel}}

    Das Ergebnis ist negativ, wenn ``target`` größer als ``a0`` ist (der
    Zeitpunkt liegt dann vor dem Referenzzeitpunkt).
    """
    if a0 <= 0 or target <= 0:
        raise PlanError(tr("Aktivitäten müssen größer als null sein."))
    return math.log(a0 / target) / lam


# --------------------------------------------------------------------------
# Stammlösung
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Stock:
    """Die vorhandene Aktivität ("Stammlösung") zum Referenzzeitpunkt.

    Attributes:
        nuclide: Das Radionuklid.
        activity: Aktivität :math:`A_0` in Bq zum Referenzzeitpunkt.
        volume: Volumen :math:`V_0` in L (optional).  Ist es bekannt, werden
            zu jeder Entnahme die Pipettiervolumina berechnet.
        specific_activity: Spezifische Aktivität in Bq/mol zum
            Referenzzeitpunkt bei **geträgertem** Material.  ``None`` bedeutet
            trägerfrei, dann gilt :math:`a = \\lambda N_\\mathrm{A}`.
        reference: Kalenderzeitpunkt, der :math:`t = 0` entspricht (optional).
        molar_mass: Molmasse :math:`M` in g/mol des Materials, auf das sich
            Massen beziehen (optional): trägerfrei die des Nuklids, geträgert
            die des gesamten Materials (Element oder Verbindung).  Damit werden
            Massenangaben umgerechnet und zu jeder Entnahme die Masse
            ausgewiesen, :math:`m = n \\cdot M`.
    """

    nuclide: Nuclide
    activity: float
    volume: float | None = None
    specific_activity: float | None = None
    reference: datetime | None = None
    molar_mass: float | None = None

    def __post_init__(self) -> None:
        if self.nuclide.stable:
            raise PlanError(tr("{name} ist stabil und hat keine Aktivität.", name=self.nuclide.name))
        if not (self.activity > 0 and math.isfinite(self.activity)):
            raise PlanError(tr("Die Aktivität der Stammlösung muss größer als null sein."))
        if self.volume is not None and not self.volume > 0:
            raise PlanError(tr("Das Volumen der Stammlösung muss größer als null sein."))
        if self.molar_mass is not None and not (self.molar_mass > 0
                                                and math.isfinite(self.molar_mass)):
            raise PlanError(tr("Die Molmasse muss größer als null sein."))
        if self.specific_activity is not None:
            if not self.specific_activity > 0:
                raise PlanError(tr("Die spezifische Aktivität muss größer als null sein."))
            limit = self.nuclide.max_specific_activity
            if self.specific_activity > limit * (1 + 1e-6):
                raise PlanError(
                    tr("Die spezifische Aktivität übersteigt den trägerfreien Maximalwert von {name} "
                       "(λ·N_A = {limit:.4g} Bq/mol).", name=self.nuclide.name, limit=limit)
                )

    @property
    def lam(self) -> float:
        """Zerfallskonstante :math:`\\lambda` des Nuklids in 1/s."""
        return self.nuclide.decay_constant

    @property
    def carrier_free(self) -> bool:
        """``True``, wenn keine spezifische Aktivität angegeben ist (trägerfrei)."""
        return self.specific_activity is None

    def activity_at(self, t: float) -> float:
        """Aktivität der unangetasteten Stammlösung zum Zeitpunkt ``t`` in Bq."""
        return decay(self.activity, self.lam, t)

    def amount_at(self, t: float = 0.0) -> float:
        """Stoffmenge in mol zum Zeitpunkt ``t``.

        * trägerfrei: nur die radioaktiven Atome,
          :math:`n(t) = A(t) / (\\lambda N_\\mathrm{A})`
        * geträgert: die gesamte (zeitlich konstante) Substanzmenge,
          :math:`n = A_0 / a_0` mit der spezifischen Aktivität :math:`a_0`.
        """
        if self.specific_activity is None:
            return self.activity_at(t) / (self.lam * N_A)
        return self.activity / self.specific_activity

    def mass_at(self, t: float = 0.0) -> float | None:
        """Masse in g zum Zeitpunkt ``t`` (:math:`m = n \\cdot M`); ``None`` ohne Molmasse."""
        if self.molar_mass is None:
            return None
        return self.amount_at(t) * self.molar_mass

    def datetime_of(self, t: float) -> datetime | None:
        """Kalenderzeitpunkt zur relativen Zeit ``t`` (``None`` ohne Referenzdatum)."""
        if self.reference is None:
            return None
        return self.reference + timedelta(seconds=t)

    @classmethod
    def from_quantity(
        cls,
        nuclide: Nuclide,
        quantity: Quantity | str,
        volume: float | None = None,
        specific_activity: float | None = None,
        reference: datetime | None = None,
        molar_mass: float | None = None,
    ) -> "Stock":
        """Erzeugt die Stammlösung aus einer beliebigen Mengenangabe.

        Die Aktivität :math:`A_0` ergibt sich je nach Art der Angabe:

        ========================  ==========================================
        Angabe                    Umrechnung
        ========================  ==========================================
        Aktivität                 :math:`A_0 = A`
        Aktivitätskonzentration   :math:`A_0 = c_A \\cdot V_0`
        Stoffmenge, trägerfrei    :math:`A_0 = \\lambda N_\\mathrm{A} \\, n`
        Teilchenzahl, trägerfrei  :math:`A_0 = \\lambda N`
        Stoffmenge, geträgert     :math:`A_0 = a_0 \\cdot n_\\mathrm{gesamt}`
        Masse                     wie Stoffmenge mit :math:`n = m / M`
        Konzentration             wie oben mit :math:`n = c \\cdot V_0`
        ========================  ==========================================

        Args:
            nuclide: Das Radionuklid.
            quantity: Mengenangabe als Text (``"37 MBq"``, ``"1 mCi/mL"``,
                ``"3 pmol"``, ``"2 nM"``, ``"1e12 Teilchen"``) oder bereits
                geparst.
            volume: Volumen in L; Pflicht bei Konzentrationsangaben.
            specific_activity: Bq/mol bei geträgertem Material, sonst ``None``.
            reference: Kalenderzeitpunkt, auf den sich die Angabe bezieht.
            molar_mass: Molmasse in g/mol; Pflicht bei Massenangaben
                (``"1 g"``, ``"2 mg/mL"``).
        """
        q = parse_quantity(quantity) if isinstance(quantity, str) else quantity
        if q.per == "amount":
            raise PlanError(
                tr("Eine spezifische Aktivität allein legt die Menge nicht fest – bitte "
                   "Aktivität, Stoffmenge oder eine Konzentration angeben.")
            )
        value = q.value
        if q.per == "volume":
            if volume is None:
                raise PlanError(tr("Für eine Konzentrationsangabe wird das Volumen benötigt."))
            value *= volume
        if q.kind == "mass":
            if not molar_mass:
                raise PlanError(tr("Für eine Massenangabe wird die Molmasse benötigt."))
            value /= molar_mass                     # n = m / M
        if q.kind in ("amount", "mass"):
            factor = specific_activity if specific_activity is not None \
                else nuclide.max_specific_activity
            value *= factor
        return cls(nuclide, value, volume, specific_activity, reference, molar_mass)


# --------------------------------------------------------------------------
# Entnahmeplan
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Request:
    """Eine geplante Entnahme.

    Genau eines von ``activity`` und ``weight`` muss gesetzt sein:

    * ``activity``: feste Aktivität in Bq, die zum Zeitpunkt ``time``
      entnommen werden soll.
    * ``weight``: relativer Anteil.  Alle Anteils-Entnahmen teilen sich die
      Aktivität, die nach Abzug der festen Entnahmen übrig ist, so dass
      Entnahme :math:`j` die Aktivität :math:`w_j \\cdot x` erhält (bei
      lauter Gewichten 1 also alle dieselbe Aktivität).
    """

    time: float
    activity: float | None = None
    weight: float | None = None
    label: str = ""

    def __post_init__(self) -> None:
        if (self.activity is None) == (self.weight is None):
            raise PlanError(tr("Eine Entnahme braucht entweder eine feste Aktivität oder ein Gewicht."))
        value = self.activity if self.activity is not None else self.weight
        if not (value > 0 and math.isfinite(value)):
            raise PlanError(tr("Aktivitäten und Gewichte von Entnahmen müssen größer als null sein."))

    @classmethod
    def fixed(cls, time: float, activity: float, label: str = "") -> "Request":
        """Entnahme mit fester Aktivität (Bq)."""
        return cls(time, activity=activity, label=label)

    @classmethod
    def share(cls, time: float, weight: float = 1.0, label: str = "") -> "Request":
        """Entnahme, die einen (gewichteten) Anteil der verfügbaren Aktivität erhält."""
        return cls(time, weight=weight, label=label)


@dataclass(frozen=True)
class Withdrawal:
    """Ergebniszeile eines Plans: eine (versuchte) Entnahme.

    Attributes:
        time: Zeitpunkt in s relativ zur Referenz.
        activity: Entnommene Aktivität in Bq *zum Entnahmezeitpunkt*.
        before: Aktivität im Vorrat unmittelbar vor der Entnahme (Bq).
        after: Aktivität im Vorrat unmittelbar nach der Entnahme (Bq).
        fraction: Anteil :math:`f_i = A_i e^{\\lambda t_i} / A_0` am
            ursprünglichen Vorrat (= Volumenanteil der Stammlösung).
        volume: Zu pipettierendes Volumen in L (``None`` ohne Vorratsvolumen).
        amount: Entnommene Stoffmenge in mol (siehe :meth:`Stock.amount_at`).
        mass: Entnommene Masse in g (``None`` ohne Molmasse).
        ok: ``False``, wenn der Vorrat für diese Entnahme nicht mehr reicht.
            ``activity`` ist dann der *Wunsch*, entnommen wird nichts.
        is_share: ``True`` bei Anteils-Entnahmen, ``False`` bei festen.
        label: Freie Bezeichnung.
    """

    time: float
    activity: float
    before: float
    after: float
    fraction: float
    volume: float | None
    amount: float
    ok: bool
    is_share: bool
    label: str = ""
    mass: float | None = None


@dataclass(frozen=True)
class PlanResult:
    """Ergebnis einer Planungsrechnung.

    Attributes:
        stock: Die zugrunde liegende Stammlösung.
        withdrawals: Alle Entnahmen in zeitlicher Reihenfolge.
        share_unit: Aktivität :math:`x` in Bq, die auf ein Gewicht von 1
            entfällt (``None``, wenn es keine Anteils-Entnahmen gibt).
        remaining_ref: Unverbrauchter Rest, zurückgerechnet auf den
            Referenzzeitpunkt (Bq).
        reserve: Geforderte Reserve in Bq (zum Zeitpunkt ``reserve_time``).
        reserve_time: Zeitpunkt, zu dem die Reserve vorhanden sein soll (s).
        shortfall_ref: Fehlbetrag in Bq (referenzbezogen), falls der Vorrat
            nicht für alle Entnahmen samt Reserve reicht, sonst 0.
        capped: ``True``, wenn eine Reichweitenberechnung an der Obergrenze
            für die Zahl der Durchläufe abgebrochen wurde.
    """

    stock: Stock
    withdrawals: tuple[Withdrawal, ...]
    share_unit: float | None = None
    remaining_ref: float = 0.0
    reserve: float = 0.0
    reserve_time: float | None = None
    shortfall_ref: float = 0.0
    capped: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def feasible(self) -> bool:
        """``True``, wenn alle Entnahmen (und die Reserve) gedeckt sind."""
        return self.shortfall_ref <= 0 and all(w.ok for w in self.withdrawals)

    @property
    def n_served(self) -> int:
        """Anzahl der gedeckten Entnahmen."""
        return sum(1 for w in self.withdrawals if w.ok)

    @property
    def end_time(self) -> float:
        """Zeitpunkt der letzten Entnahme (bzw. 0 ohne Entnahmen)."""
        return self.withdrawals[-1].time if self.withdrawals else 0.0

    @property
    def total_withdrawn(self) -> float:
        """Summe der tatsächlich entnommenen Aktivitäten (jeweils zum Entnahmezeitpunkt)."""
        return sum(w.activity for w in self.withdrawals if w.ok)

    @property
    def used_fraction(self) -> float:
        """Genutzter Anteil des ursprünglichen Vorrats (0 ... 1)."""
        return sum(w.fraction for w in self.withdrawals if w.ok)

    @property
    def remaining_volume(self) -> float | None:
        """Restvolumen der Stammlösung nach allen Entnahmen (L)."""
        if self.stock.volume is None:
            return None
        return self.stock.volume * max(0.0, 1.0 - self.used_fraction)

    def remaining_at(self, t: float) -> float:
        """Aktivität im Vorrat zum Zeitpunkt ``t`` unter Berücksichtigung der Entnahmen.

        .. math::

            A_\\mathrm{Rest}(t) = \\Bigl(A_0 - \\sum_{t_i \\le t} A_i e^{\\lambda t_i}\\Bigr)
            e^{-\\lambda t}
        """
        lam = self.stock.lam
        ref = self.stock.activity
        for w in self.withdrawals:
            if w.ok and w.time <= t:
                ref -= w.activity * growth(lam, w.time)
        return max(0.0, ref) * math.exp(-lam * t)


def _build(stock: Stock, items: Sequence[tuple[Request, float]], limit_ref: float | None = None,
           **extra) -> PlanResult:
    """Geht die Entnahmen chronologisch durch und bucht sie vom Vorrat ab.

    Args:
        stock: Stammlösung.
        items: Paare ``(Entnahmewunsch, Aktivität in Bq)``, zeitlich sortiert.
        limit_ref: Referenzbezogene Aktivität, die höchstens verbraucht werden
            darf (Vorrat minus Reserve).  Standard: der gesamte Vorrat.

    Sobald eine Entnahme nicht mehr gedeckt ist, gelten sie und alle späteren
    als nicht durchführbar (``ok = False``).
    """
    lam, a0 = stock.lam, stock.activity
    limit = a0 if limit_ref is None else limit_ref
    used = 0.0          # bisher verbrauchte, referenzbezogene Aktivität
    exhausted = False
    rows: list[Withdrawal] = []
    for request, activity in items:
        g = growth(lam, request.time)
        need = activity * g
        ok = not exhausted and used + need <= limit * (1 + REL_TOL) + 1e-300
        if not ok:
            exhausted = True
        before = (a0 - used) / g
        if ok:
            used = min(used + need, a0)
            if a0 - used <= a0 * REL_TOL:
                used = a0       # Rundungsreste nicht als "Rest" ausweisen
        fraction = need / a0
        if stock.carrier_free:
            amount = activity / (lam * N_A)
        else:
            amount = activity * g / stock.specific_activity
        rows.append(Withdrawal(
            time=request.time,
            activity=activity,
            before=before,
            after=(a0 - used) / g,
            fraction=fraction,
            volume=None if stock.volume is None else fraction * stock.volume,
            amount=amount,
            ok=ok,
            is_share=request.weight is not None,
            label=request.label,
            mass=None if stock.molar_mass is None else amount * stock.molar_mass,
        ))
    return PlanResult(stock=stock, withdrawals=tuple(rows), remaining_ref=a0 - used, **extra)


def _reserve_ref(stock: Stock, reserve: float, reserve_time: float | None,
                 times: Iterable[float]) -> tuple[float, float | None]:
    """Rechnet die geforderte Reserve auf den Referenzzeitpunkt zurück."""
    if reserve < 0:
        raise PlanError(tr("Die Reserve darf nicht negativ sein."))
    if reserve == 0:
        return 0.0, reserve_time
    if reserve_time is None:
        reserve_time = max(times, default=0.0)
    return reserve * growth(stock.lam, reserve_time), reserve_time


def solve_plan(
    stock: Stock,
    requests: Iterable[Request],
    reserve: float = 0.0,
    reserve_time: float | None = None,
) -> PlanResult:
    """Berechnet einen Entnahmeplan aus festen und/oder Anteils-Entnahmen.

    Mit den festen Entnahmen :math:`A_i` (Zeiten :math:`t_i`), den
    Anteils-Entnahmen mit Gewichten :math:`w_j` (Zeiten :math:`t_j`) und einer
    Reserve :math:`R`, die zum Zeitpunkt :math:`t_R` noch vorhanden sein soll,
    lautet die Bilanz

    .. math::

        A_0 = \\sum_i A_i e^{\\lambda t_i} + x \\sum_j w_j e^{\\lambda t_j}
              + R\\, e^{\\lambda t_R}

    und damit

    .. math::

        x = \\frac{A_0 - R\\, e^{\\lambda t_R} - \\sum_i A_i e^{\\lambda t_i}}
                 {\\sum_j w_j e^{\\lambda t_j}}

    Jede Anteils-Entnahme erhält :math:`w_j \\cdot x`.  Sind alle Gewichte 1
    und gibt es keine festen Entnahmen, ist das die gleichmäßige Aufteilung:
    jede Portion hat *zu ihrem Entnahmezeitpunkt* dieselbe Aktivität.

    Gibt es nur feste Entnahmen, wird geprüft, wie weit der Vorrat reicht; ein
    unverbrauchter Rest bleibt in ``remaining_ref`` stehen.

    Args:
        stock: Die Stammlösung.
        requests: Entnahmewünsche in beliebiger Reihenfolge.
        reserve: Aktivität in Bq, die übrig bleiben soll.
        reserve_time: Zeitpunkt (s), zu dem die Reserve gilt; Standard ist der
            Zeitpunkt der letzten Entnahme.

    Returns:
        Das Ergebnis mit allen Entnahmen in zeitlicher Reihenfolge.
    """
    requests = sorted(requests, key=lambda r: r.time)
    lam, a0 = stock.lam, stock.activity
    res_ref, reserve_time = _reserve_ref(stock, reserve, reserve_time, (r.time for r in requests))

    fixed_ref = sum(r.activity * growth(lam, r.time) for r in requests if r.activity is not None)
    weight_ref = sum(r.weight * growth(lam, r.time) for r in requests if r.weight is not None)

    available = a0 - res_ref - fixed_ref
    share_unit: float | None = None
    shortfall = 0.0
    notes: list[str] = []

    if weight_ref > 0:
        if available > 0:
            share_unit = available / weight_ref
        else:
            # Feste Entnahmen (+ Reserve) brauchen schon alles: für die
            # Anteile bleibt nichts, sie entfallen.
            share_unit = 0.0
            shortfall = -available
            notes.append(tr("Feste Entnahmen und Reserve verbrauchen den gesamten Vorrat – für die "
                            "Anteils-Entnahmen bleibt nichts übrig."))
    elif available < -a0 * REL_TOL:
        shortfall = -available

    items = [
        (r, r.activity if r.activity is not None else r.weight * share_unit)
        for r in requests
        if r.activity is not None or share_unit
    ]
    return _build(
        stock, items, limit_ref=a0 - res_ref,
        share_unit=share_unit, reserve=reserve, reserve_time=reserve_time,
        shortfall_ref=shortfall, notes=tuple(notes),
    )


def split_equally(
    stock: Stock,
    times: Iterable[float],
    reserve: float = 0.0,
    reserve_time: float | None = None,
) -> PlanResult:
    """Teilt den Vorrat so auf, dass zu jedem Zeitpunkt dieselbe Aktivität entnommen wird.

    .. math:: A = \\frac{A_0 - R\\,e^{\\lambda t_R}}{\\sum_i e^{\\lambda t_i}}

    Kurzform von :func:`solve_plan` mit lauter Anteils-Entnahmen vom Gewicht 1.
    """
    return solve_plan(stock, [Request.share(t) for t in times], reserve, reserve_time)


def max_runs(
    stock: Stock,
    per_run: float | Sequence[float],
    start: float,
    interval: float,
    reserve: float = 0.0,
    limit: int | None = None,
) -> PlanResult:
    """Reichweite: Für wie viele regelmäßige Durchläufe reicht der Vorrat?

    Die Durchläufe finden bei :math:`t_k = t_\\mathrm{Start} + k\\,\\Delta t`
    (:math:`k = 0, 1, \\dots`) statt und benötigen jeweils die Aktivität
    :math:`A`.  Gesucht ist das größte :math:`n` mit

    .. math::

        \\sum_{k=0}^{n-1} A\\, e^{\\lambda (t_\\mathrm{Start} + k \\Delta t)}
        = A\\, e^{\\lambda t_\\mathrm{Start}}
          \\frac{e^{\\lambda n \\Delta t} - 1}{e^{\\lambda \\Delta t} - 1}
        \\;\\le\\; A_0

    also

    .. math::

        n = \\left\\lfloor \\frac{1}{\\lambda \\Delta t}
            \\ln\\!\\Bigl(1 + \\frac{A_0\\,(e^{\\lambda \\Delta t} - 1)}
            {A\\, e^{\\lambda t_\\mathrm{Start}}}\\Bigr) \\right\\rfloor

    Implementiert ist die äquivalente schrittweise Summation, weil sie auch
    wechselnde Aktivitäten und eine Reserve abdeckt.

    Args:
        stock: Die Stammlösung.
        per_run: Aktivität je Durchlauf in Bq – eine Zahl oder eine Folge, die
            zyklisch wiederholt wird (z. B. abwechselnd 100 und 50 kBq).
        start: Zeitpunkt des ersten Durchlaufs (s).
        interval: Abstand der Durchläufe (s), größer als null.
        reserve: Aktivität in Bq, die nach dem letzten Durchlauf noch
            vorhanden sein soll.
        limit: Optionale Obergrenze für die Zahl der Durchläufe.

    Returns:
        Plan mit genau den durchführbaren Durchläufen; ``remaining_ref``
        enthält den unverbrauchten Rest.
    """
    demands = [per_run] if isinstance(per_run, (int, float)) else list(per_run)
    if not demands or any(not d > 0 for d in demands):
        raise PlanError(tr("Die Aktivität je Durchlauf muss größer als null sein."))
    if not interval > 0:
        raise PlanError(tr("Das Intervall muss größer als null sein."))
    if reserve < 0:
        raise PlanError(tr("Die Reserve darf nicht negativ sein."))

    lam, a0 = stock.lam, stock.activity
    cap = MAX_RUNS if limit is None else min(limit, MAX_RUNS)
    items: list[tuple[Request, float]] = []
    used = 0.0
    capped = False
    k = 0
    while True:
        t = start + k * interval
        if lam * t > MAX_EXPONENT:
            break
        g = math.exp(lam * t)
        activity = demands[k % len(demands)]
        need = activity * g
        if used + need + reserve * g > a0 * (1 + REL_TOL):
            break
        if k >= cap:
            capped = limit is None
            break
        used += need
        items.append((Request.fixed(t, activity, label=tr("Durchlauf {v}", v=k + 1)), activity))
        k += 1

    return _build(
        stock, items,
        reserve=reserve, reserve_time=items[-1][0].time if items and reserve else None,
        capped=capped,
    )


def required_activity(
    nuclide: Nuclide,
    requests: Iterable[Request],
    reserve: float = 0.0,
    reserve_time: float | None = None,
) -> float:
    """Aktivität, die zum Referenzzeitpunkt vorhanden sein muss, um einen Plan zu erfüllen.

    .. math:: A_0 = \\sum_i A_i\\, e^{\\lambda t_i} + R\\, e^{\\lambda t_R}

    Nützlich für die Bestellung: Referenzzeitpunkt = Kalibrier-/Lieferdatum.

    Args:
        nuclide: Das Radionuklid.
        requests: Ausschließlich feste Entnahmen.
        reserve: Zusätzliche Reserve in Bq zum Zeitpunkt ``reserve_time``
            (Standard: Zeitpunkt der letzten Entnahme).
    """
    requests = list(requests)
    if any(r.activity is None for r in requests):
        raise PlanError(tr("Für die Bedarfsrechnung müssen alle Entnahmen feste Aktivitäten haben."))
    if not requests:
        raise PlanError(tr("Es sind keine Entnahmen angegeben."))
    lam = nuclide.decay_constant
    if reserve_time is None:
        reserve_time = max(r.time for r in requests)
    total = sum(r.activity * growth(lam, r.time) for r in requests)
    return total + reserve * growth(lam, reserve_time)
