"""Zerfallsketten und radioaktive Gleichgewichte.

Eine Zerfallskette ist ein Netz von Nukliden, in dem jedes Nuklid :math:`i`
mit der Zerfallskonstante :math:`\\lambda_i` zerfällt und dabei mit dem
Verzweigungsanteil :math:`b_{ik}` in die Tochter :math:`k` übergeht:

.. math::

    \\frac{\\mathrm{d}N_k}{\\mathrm{d}t}
    = -\\lambda_k N_k + \\sum_{i \\to k} b_{ik}\\, \\lambda_i N_i

**Lösung.**  Die Lösung dieses linearen Systems ist für jedes Nuklid eine
Summe von Exponentialfunktionen der eigenen und aller Vorfahren-Konstanten:

.. math::

    N_k(t) = \\sum_{j} c_{kj}\\, e^{-\\lambda_j t}

Die Koeffizienten folgen rekursiv entlang der Kette (das ist die
verallgemeinerte Bateman-Lösung; sie gilt auch für Verzweigungen und
beliebige Anfangsmengen):

.. math::

    c_{kj} = \\frac{\\sum_{i \\to k} b_{ik}\\,\\lambda_i\\, c_{ij}}
                  {\\lambda_k - \\lambda_j} \\quad (j \\ne k),
    \\qquad
    c_{kk} = N_k(0) - \\sum_{j \\ne k} c_{kj}

**Numerik.**  In realen Ketten stehen Halbwertszeiten von Mikrosekunden
neben Jahrmilliarden.  Die Differenzen :math:`\\lambda_k - \\lambda_j` und die
Summen über :math:`j` löschen sich dann in normaler Gleitkommarechnung
gegenseitig aus.  Deshalb werden die Koeffizienten und die Summen hier mit
:mod:`decimal` in hoher Stellenzahl (:data:`PRECISION`) gerechnet und erst das
Endergebnis in ``float`` umgewandelt.

**Gleichgewicht.**  Ist die Mutter (das erste Nuklid) langlebiger als alle
Glieder auf dem Weg zu einer Tochter :math:`k`, so stirbt jeder andere
Exponentialterm schneller aus, und das Aktivitätsverhältnis strebt gegen

.. math::

    \\frac{A_k}{A_1} \\;\\to\\; \\frac{\\lambda_k\\, c_{k1}}{\\lambda_1\\, c_{11}}

Für ein einfaches Mutter-Tochter-Paar ist das der bekannte Wert
:math:`b\\,\\lambda_2 / (\\lambda_2 - \\lambda_1)` (transientes Gleichgewicht;
für :math:`\\lambda_1 \\ll \\lambda_2` säkular, Verhältnis :math:`b`).

**Rückrechnung.**  Aus Messwerten lässt sich die seit der Abtrennung
vergangene Zeit bestimmen, solange das Gleichgewicht noch *nicht* erreicht
ist (:func:`age_from_ratio`, :func:`age_from_initial`).  Im Gleichgewicht
legt eine einzige Messung alle anderen Glieder fest, aber nicht mehr die Zeit
(:func:`members_in_equilibrium`).

Zeiten sind Sekunden, Mengen Teilchenzahlen :math:`N` bzw. Aktivitäten
:math:`A = \\lambda N` in Bq.
"""

from __future__ import annotations

from .i18n import N_, tr

import dataclasses
import math
from dataclasses import dataclass, field
from decimal import Context, Decimal, localcontext
from typing import Callable, Iterable, Sequence

from .nuclides import Nuclide, NuclideDB
from .units import N_A, Quantity, fmt_number, parse_quantity

#: Stellenzahl der internen Dezimalrechnung.
PRECISION = 120

#: Toleranz, ab der das Gleichgewicht als "eingestellt" gilt (1 %).
EQUILIBRIUM_TOLERANCE = 0.01

#: Exponentialterme mit :math:`\lambda_j t` oberhalb dieser Grenze werden als
#: null behandelt (:math:`e^{-2000} \approx 10^{-869}`).  Die Koeffizienten
#: :math:`c_{kj}` bleiben in allen hinterlegten Ketten weit unter
#: :math:`10^{100} N_0` (geprüft in den Tests), der Fehler ist also kleiner als
#: alles, was sich in ``float`` überhaupt darstellen lässt.
EXP_CUTOFF = 2000

#: Höchstzahl zwischengespeicherter Zeitpunkte je Kette.
_CACHE_SIZE = 20_000

_CONTEXT = Context(prec=PRECISION, Emin=-999_999_999, Emax=999_999_999)
_LN2 = _CONTEXT.ln(Decimal(2))


class ChainError(ValueError):
    """Eine Zerfallskette ist nicht aufstellbar oder eine Rechnung nicht lösbar."""


def chain_data_from_lookup(db, head: str):
    """Kettendaten durch Tiefensuche über ``db.get(name).decays``.

    Für Datenquellen ohne eigene Kettenfunktion (z. B. Testdaten).  Liefert
    dasselbe wie :meth:`activity_partitioning.nuclides.NuclideDB.chain_data`:
    ``(Glieder Mutter vor Tochter, {Name: Nuclide}, fehlende Töchter,
    offene Enden)``.

    Raises:
        KeyError: wenn das Mutternuklid unbekannt ist.
        ChainError: wenn die Zerfallswege einen Kreis enthalten.
    """
    first = db.get(head)
    nuclides: dict[str, Nuclide] = {}
    order: list[str] = []
    unknown: list[str] = []
    open_ends: list[str] = []
    state: dict[str, int] = {}                   # 1 = in Arbeit, 2 = fertig

    def visit(name: str) -> None:
        if state.get(name) == 2:
            return
        if state.get(name) == 1:
            raise ChainError(tr("Die Zerfallswege enthalten einen Kreis (bei {name}).", name=name))
        nuclide = db.get(name)
        state[name] = 1
        known = []
        for daughter, fraction in nuclide.decays:
            if daughter in db:
                known.append((daughter, fraction))
            elif daughter not in unknown:
                unknown.append(daughter)
        if not nuclide.stable and not nuclide.decays:
            open_ends.append(name)
        nuclide = dataclasses.replace(nuclide, decays=tuple(known)) if not nuclide.stable \
            else nuclide
        nuclides[name] = nuclide
        for daughter, _ in known:
            visit(daughter)
        state[name] = 2
        order.append(name)

    visit(first.name)
    order.reverse()
    return order, nuclides, tuple(unknown), tuple(open_ends)


class DecayChain:
    """Die Zerfallskette eines Mutternuklids mit allen (auch verzweigten) Töchtern.

    Args:
        db: Nukliddatenbank mit hinterlegten Zerfallswegen.
        head: Name des Mutternuklids (erstes Glied).
        molar_masses: Eigene Molmassen einzelner Glieder in g/mol (übersteuern
            die Werte aus der Datenbank, siehe :meth:`molar_mass`).

    Attributes:
        head: Kanonischer Name der Mutter.
        members: Alle Glieder in Zerfallsreihenfolge (jedes Nuklid steht
            hinter allen seinen Vorfahren); stabile Endprodukte am Schluss.
        nuclides: Zuordnung Name -> :class:`~activity_partitioning.nuclides.Nuclide`.
        notes: Hinweise zur Datenlage (z. B. unvollständige Verzweigungsanteile).

    Raises:
        ChainError: wenn Zerfallswege fehlen, eine Tochter nicht in der
            Datenbank steht oder die Daten einen Kreis enthalten.
    """

    def __init__(self, db: NuclideDB, head: str,
                 molar_masses: dict[str, float] | None = None) -> None:
        provider = getattr(db, "chain_data", None)
        try:
            if provider is not None:
                order, nuclides, unknown, open_ends = provider(head)
            else:
                order, nuclides, unknown, open_ends = chain_data_from_lookup(db, head)
        except KeyError as exc:
            raise ChainError(exc.args[0] if exc.args else str(exc)) from None
        first = nuclides[order[0]]
        if first.stable:
            raise ChainError(tr("{name} ist stabil und zerfällt nicht.", name=first.name))
        if not first.decays:
            raise ChainError(tr("Für {name} sind keine Zerfallswege bekannt.", name=first.name))
        self.head = first.name
        self.nuclides: dict[str, Nuclide] = dict(nuclides)
        self.notes: list[str] = []
        # Fehlende Töchter und unbekannte Zerfälle sind Datenlücken: anzeigen,
        # nicht stillschweigend als stabil behandeln (NUCDB-INTEGRATION 3.2).
        for name in unknown:
            self.notes.append(tr("Die Tochter {name} fehlt in der Nukliddatenbank; dieser Zweig "
                                 "ist nicht berücksichtigt.", name=name))
        for name in open_ends:
            self.notes.append(tr("Der Zerfall von {name} ist nicht bekannt; die Kette endet "
                                 "dort.", name=name))
        # Stabile Endprodukte ans Ende – rein für die Darstellung.
        self.members: list[str] = ([n for n in order if not self.nuclides[n].stable]
                                   + [n for n in order if self.nuclides[n].stable])
        self.parents: dict[str, list[tuple[str, float]]] = {n: [] for n in self.members}
        for name in self.members:
            nuclide = self.nuclides[name]
            total = sum(f for _, f in nuclide.decays)
            if nuclide.decays and total < 1 - 1e-4:
                self.notes.append(
                    tr("Die Verzweigungsanteile von {name} ergeben nur {value} % – der Rest führt aus "
                       "der hinterlegten Kette heraus.", name=name, value=fmt_number(total * 100)))
            for daughter, fraction in nuclide.decays:
                self.parents[daughter].append((name, fraction))

        # Zerfallskonstanten in hoher Genauigkeit; exakt gleiche Konstanten
        # würden in der Lösung durch null teilen und werden minimal getrennt.
        self._lam: dict[str, Decimal] = {}
        seen: set[Decimal] = set()
        with localcontext(_CONTEXT):
            for name in self.members:
                nuclide = self.nuclides[name]
                if nuclide.stable:
                    self._lam[name] = Decimal(0)
                    continue
                lam = _LN2 / Decimal(repr(nuclide.half_life_s))
                while lam in seen:
                    lam *= Decimal(1) + Decimal(10) ** -40
                seen.add(lam)
                self._lam[name] = lam
        # Zwischenspeicher: Zeitpunkt -> {Nuklid: exp(-λ t)}; gemeinsam für alle
        # Lösungen dieser Kette, weil die Exponentialfunktionen nur von λ und t
        # abhängen.  Das macht Rasterabtastung und Nullstellensuche schnell.
        self._exp_cache: dict[float, dict[str, Decimal]] = {}
        self._ratio_cache: dict[str, float | None] | None = None
        self._eq_time_cache: dict[float, float | None] = {}
        self.molar_masses: dict[str, float] = {}
        self.set_molar_masses(molar_masses or {})

    def _exp(self, j: str, t: float) -> Decimal:
        """:math:`e^{-\\lambda_j t}` in hoher Genauigkeit, zwischengespeichert.

        Muss innerhalb von ``localcontext(_CONTEXT)`` aufgerufen werden.
        """
        row = self._exp_cache.get(t)
        if row is None:
            if len(self._exp_cache) >= _CACHE_SIZE:
                self._exp_cache.clear()
            row = self._exp_cache[t] = {}
        value = row.get(j)
        if value is None:
            x = self._lam[j] * Decimal(repr(float(t)))
            value = Decimal(0) if x > EXP_CUTOFF else (-x).exp()
            row[j] = value
        return value

    # ------------------------------------------------------------------

    @property
    def radioactive(self) -> list[str]:
        """Die radioaktiven Glieder in Zerfallsreihenfolge."""
        return [n for n in self.members if not self.nuclides[n].stable]

    def lam(self, name: str) -> float:
        """Zerfallskonstante eines Glieds in 1/s (0 für stabile Endprodukte)."""
        return float(self._lam[name])

    def set_molar_masses(self, molar_masses: dict[str, float]) -> None:
        """Setzt eigene Molmassen (g/mol) für Glieder der Kette (leer = alle aus NucDB).

        Raises:
            ChainError: bei einem Nuklid außerhalb der Kette oder einem Wert ≤ 0.
        """
        checked = {}
        for name, value in molar_masses.items():
            if name not in self.nuclides:
                raise ChainError(tr("{name} gehört nicht zur Zerfallskette von {head}.",
                                    name=name, head=self.head))
            if not (value > 0 and math.isfinite(value)):
                raise ChainError(tr("Die Molmasse muss größer als null sein."))
            checked[name] = float(value)
        self.molar_masses = checked

    def molar_mass(self, name: str) -> float:
        """Molmasse eines Glieds in g/mol.

        Reihenfolge: eigene Angabe (:attr:`molar_masses`), Atommasse aus
        NucDB, sonst die Massenzahl als Näherung (Fehler meist < 0,1 %).
        """
        return self.molar_mass_info(name)[0]

    def molar_mass_info(self, name: str) -> tuple[float, str]:
        """Molmasse eines Glieds in g/mol und ihre Herkunft als kurzer Text."""
        if name in self.molar_masses:
            return self.molar_masses[name], tr("eigene Angabe")
        nuclide = self.nuclides[name]
        if nuclide.molar_mass is not None:
            return nuclide.molar_mass, nuclide.molar_mass_source or "NucDB"
        if nuclide.mass_number:
            return float(nuclide.mass_number), tr("Näherung: Massenzahl")
        raise ChainError(tr("Für {name} ist keine Molmasse bekannt – bitte angeben.", name=name))

    def atoms_from(self, name: str, quantity: Quantity | str) -> float:
        """Rechnet eine Mengenangabe für ein Glied in eine Teilchenzahl um.

        Erlaubt sind Aktivitäten (:math:`N = A/\\lambda`), Stoffmengen und
        Teilchenzahlen (:math:`N = n\\,N_\\mathrm{A}`) sowie Massen
        (:math:`N = m\\,N_\\mathrm{A} / M` mit der Molmasse aus
        :meth:`molar_mass`), jeweils als Gesamtmenge.
        """
        q = parse_quantity(quantity) if isinstance(quantity, str) else quantity
        if q.per is not None:
            raise ChainError(tr("Bitte eine Gesamtmenge angeben (keine Konzentration)."))
        if not q.value >= 0:
            raise ChainError(tr("Mengen dürfen nicht negativ sein."))
        if q.kind == "amount":
            return q.value * N_A
        if q.kind == "mass":
            return q.value / self.molar_mass(name) * N_A
        if self.nuclides[name].stable:
            raise ChainError(tr("{name} ist stabil – bitte Stoffmenge oder Teilchenzahl angeben.", name=name))
        return q.value / self.lam(name)

    def activity_from(self, name: str, quantity: Quantity | str) -> float:
        """Rechnet eine Mengenangabe für ein radioaktives Glied in eine Aktivität (Bq) um."""
        if self.nuclides[name].stable:
            raise ChainError(tr("{name} ist stabil und hat keine Aktivität.", name=name))
        return self.atoms_from(name, quantity) * self.lam(name)

    def default_horizon(self) -> float:
        """Sinnvolle Länge der Zeitachse, wenn der Benutzer keine vorgibt (s).

        Das Anderthalbfache der Einstellzeit des Gleichgewichts, höchstens
        aber sechs Halbwertszeiten der Mutter.  Stellt sich für einige Glieder
        kein Gleichgewicht ein (z. B. Am-241 hinter Pu-241), sind fünf
        Halbwertszeiten der Mutter interessanter: dann sieht man das Anreichern.
        """
        half = self.nuclides[self.head].half_life_s
        t_eq = self.equilibrium_time()
        if t_eq is None or None in self.equilibrium_ratios().values():
            return 5 * half
        return min(1.5 * t_eq, 6 * half)

    def solve(self, initial: dict[str, float]) -> "ChainSolution":
        """Löst die Kette für gegebene Anfangsmengen.

        Args:
            initial: Teilchenzahlen :math:`N_k(0)` je Nuklid; nicht genannte
                Glieder starten bei null.

        Returns:
            Die Lösung, auswertbar zu beliebigen Zeiten.
        """
        for name, value in initial.items():
            if name not in self.nuclides:
                raise ChainError(tr("{name} gehört nicht zur Zerfallskette von {head}.", name=name, head=self.head))
            if not (value >= 0 and math.isfinite(value)):
                raise ChainError(tr("Anfangsmengen müssen endlich und dürfen nicht negativ sein."))
        coeff: dict[str, dict[str, Decimal]] = {}
        with localcontext(_CONTEXT):
            for k in self._topological():
                lam_k = self._lam[k]
                terms: dict[str, Decimal] = {}
                for i, fraction in self.parents[k]:
                    feed = Decimal(repr(fraction)) * self._lam[i]
                    for j, c in coeff[i].items():
                        if j == i or self._lam[j] != 0:
                            terms[j] = terms.get(j, Decimal(0)) + feed * c
                row = {j: s / (lam_k - self._lam[j]) for j, s in terms.items()}
                row[k] = Decimal(repr(float(initial.get(k, 0.0)))) - sum(row.values(), Decimal(0))
                coeff[k] = row
        return ChainSolution(self, coeff)

    def _topological(self) -> list[str]:
        """Glieder so geordnet, dass jedes hinter allen seinen Müttern steht."""
        done: list[str] = []
        placed: set[str] = set()
        pending = list(self.members)
        while pending:
            for name in pending:
                if all(p in placed for p, _ in self.parents[name]):
                    done.append(name)
                    placed.add(name)
                    pending.remove(name)
                    break
        return done

    # ------------------------------------------------------------------
    # Gleichgewicht
    # ------------------------------------------------------------------

    def equilibrium_ratios(self) -> dict[str, float | None]:
        """Aktivitätsverhältnisse :math:`A_k / A_\\mathrm{Mutter}` im Gleichgewicht.

        Returns:
            Für jedes radioaktive Glied das Grenzverhältnis – oder ``None``,
            wenn sich für dieses Glied kein Gleichgewicht einstellt (weil auf
            dem Weg dorthin ein Nuklid langlebiger ist als die Mutter).
        """
        if self._ratio_cache is not None:
            return dict(self._ratio_cache)
        solution = self.solve({self.head: 1.0})
        lam_head = self._lam[self.head]
        ratios: dict[str, float | None] = {}
        with localcontext(_CONTEXT):
            for name in self.radioactive:
                row = solution.coeff[name]
                if any(self._lam[j] <= lam_head for j in row if j != self.head):
                    ratios[name] = None
                    continue
                ratios[name] = float(self._lam[name] * row.get(self.head, Decimal(0))
                                     / (lam_head * solution.coeff[self.head][self.head]))
        self._ratio_cache = ratios
        return dict(ratios)

    def equilibrium_time(self, tolerance: float = EQUILIBRIUM_TOLERANCE) -> float | None:
        """Zeit, nach der – ausgehend von reiner Mutter – das Gleichgewicht steht.

        "Eingestellt" heißt: Alle Aktivitätsverhältnisse weichen höchstens um
        ``tolerance`` (relativ) von ihrem Grenzwert ab.

        Berücksichtigt werden nur die Glieder, für die es ein Gleichgewicht
        gibt (siehe :meth:`equilibrium_ratios`).

        Returns:
            Die Zeit in s oder ``None``, wenn sich für kein Glied ein
            Gleichgewicht einstellt.
        """
        if tolerance in self._eq_time_cache:
            return self._eq_time_cache[tolerance]
        result = self._equilibrium_time(tolerance)
        self._eq_time_cache[tolerance] = result
        return result

    def _equilibrium_time(self, tolerance: float) -> float | None:
        ratios = self.equilibrium_ratios()
        targets = {n: r for n, r in ratios.items() if n != self.head and r}
        if not targets:
            return None
        solution = self.solve({self.head: 1.0})

        def off(t: float) -> float:
            """Größte relative Abweichung vom Gleichgewicht zur Zeit t."""
            head = solution.activity(self.head, t)
            if head <= 0:
                return 0.0
            return max(abs(solution.activity(n, t) / head / r - 1) for n, r in targets.items())

        grid = self.time_grid()
        for index in range(len(grid) - 1, -1, -1):          # von hinten: letzter Verstoß
            if off(grid[index]) > tolerance:
                if index == len(grid) - 1:
                    return None
                return _bisect(lambda t: off(t) - tolerance, grid[index], grid[index + 1])
        return 0.0

    def time_grid(self, points_per_decade: int = 40) -> list[float]:
        """Logarithmisches Zeitraster, das alle Zeitskalen der Kette abdeckt."""
        halves = [self.nuclides[n].half_life_s for n in self.radioactive]
        t_min = min(halves) * 1e-4
        t_max = min(max(halves) * 60, self.nuclides[self.head].half_life_s * 400)
        t_max = max(t_max, t_min * 10)
        count = max(2, int(math.log10(t_max / t_min) * points_per_decade))
        return [t_min * (t_max / t_min) ** (i / count) for i in range(count + 1)]

    def describe(self) -> list[str]:
        """Beschreibt die Kette in Textzeilen (Glieder, Halbwertszeiten, Verzweigungen)."""
        from .units import format_duration
        lines = []
        for name in self.members:
            nuclide = self.nuclides[name]
            if nuclide.stable:
                lines.append(tr("{name:8s} stabil", name=name)
                             + (f" – {nuclide.note}" if nuclide.note else ""))
                continue
            ways = ", ".join(d if f == 1 else f"{d} ({fmt_number(f * 100, 6)} %)"
                             for d, f in nuclide.decays)
            lines.append(f"{name:8s} T½ = {format_duration(nuclide.half_life_s, nuclide.unit, 6):12s}"
                         f" → {ways}")
        return lines


class ChainSolution:
    """Zeitverlauf aller Glieder einer Kette für feste Anfangsmengen.

    Wird von :meth:`DecayChain.solve` erzeugt.  ``coeff[k][j]`` ist der
    Koeffizient :math:`c_{kj}` der Lösung
    :math:`N_k(t) = \\sum_j c_{kj} e^{-\\lambda_j t}`.
    """

    def __init__(self, chain: DecayChain, coeff: dict[str, dict[str, Decimal]]) -> None:
        self.chain = chain
        self.coeff = coeff

    def _atoms(self, name: str, t: float) -> Decimal:
        exp = self.chain._exp
        total = Decimal(0)
        for j, c in self.coeff[name].items():
            e = exp(j, t)
            if e:
                total += c * e
        return total

    def atoms(self, name: str, t: float) -> float:
        """Teilchenzahl :math:`N_k(t)` (für ``t < 0`` nicht definiert)."""
        if t < 0:
            raise ChainError(tr("Zerfallsketten werden nur für Zeiten ab 0 berechnet."))
        with localcontext(_CONTEXT):
            return max(0.0, float(self._atoms(name, t)))

    def activity(self, name: str, t: float) -> float:
        """Aktivität :math:`A_k(t) = \\lambda_k N_k(t)` in Bq (0 für stabile Glieder)."""
        if t < 0:
            raise ChainError(tr("Zerfallsketten werden nur für Zeiten ab 0 berechnet."))
        with localcontext(_CONTEXT):
            return max(0.0, float(self.chain._lam[name] * self._atoms(name, t)))

    def activities(self, t: float) -> dict[str, float]:
        """Aktivitäten aller radioaktiven Glieder zur Zeit ``t``."""
        return {n: self.activity(n, t) for n in self.chain.radioactive}

    def curves(self, times: Sequence[float],
               names: Sequence[str] | None = None) -> dict[str, list[float]]:
        """Aktivitätsverläufe für viele Zeitpunkte (für Diagramme).

        Args:
            times: Zeitpunkte in s (nicht negativ).
            names: Glieder; Standard: alle radioaktiven.

        Jede Exponentialfunktion wird je Zeitpunkt nur einmal berechnet und
        für alle Glieder wiederverwendet.
        """
        chain = self.chain
        names = list(chain.radioactive if names is None else names)
        result: dict[str, list[float]] = {n: [] for n in names}
        with localcontext(_CONTEXT):
            for t in times:
                if t < 0:
                    raise ChainError(tr("Zerfallsketten werden nur für Zeiten ab 0 berechnet."))
                for name in names:
                    result[name].append(max(0.0, float(chain._lam[name] * self._atoms(name, t))))
        return result


# --------------------------------------------------------------------------
# Anfangszustände
# --------------------------------------------------------------------------

def initial_pure_parent(chain: DecayChain, quantity: Quantity | str) -> dict[str, float]:
    """Anfangszustand "nur Mutter": frisch abgetrenntes Mutternuklid."""
    return {chain.head: chain.atoms_from(chain.head, quantity)}


def parse_separated(chain: DecayChain, text: str) -> tuple[str, ...]:
    """Liest, welche Glieder zum Zeitpunkt 0 abgetrennt (also null) waren.

    Erlaubt sind, getrennt durch Semikolon oder Komma:

    * ein **Element** (``Th``) – alle Isotope dieses Elements in der Kette,
      so wie eine chemische Trennung wirkt;
    * ein **Nuklid** (``Th-230``);
    * ``ab Nuklid`` (``ab Th-230``) – dieses Nuklid und alle seine Nachfolger.

    Returns:
        Die abgetrennten radioaktiven Glieder in Kettenreihenfolge.

    Raises:
        ChainError: bei unbekannten Angaben oder wenn die Mutter selbst
            abgetrennt sein soll.
    """
    from .nuclides import canonical_name
    chosen: set[str] = set()
    for raw in text.replace(",", ";").split(";"):
        token = raw.strip()
        if not token:
            continue
        lowered = token.lower()
        prefix = next((p for p in ("ab ", "from ") if lowered.startswith(p)), None)
        if prefix:
            start = canonical_name(token[len(prefix):])
            if start not in chain.nuclides:
                raise ChainError(tr("{start} gehört nicht zur Zerfallskette von {head}.", start=start, head=chain.head))
            todo = [start]
            while todo:
                name = todo.pop()
                if name not in chosen:
                    chosen.add(name)
                    todo += [d for d, _ in chain.nuclides[name].decays]
        elif token.isalpha():
            symbol = token.capitalize()
            members = [n for n in chain.nuclides if n.split("-")[0] == symbol]
            if not members:
                raise ChainError(tr("Kein Isotop von {symbol} in der Zerfallskette von {head}.", symbol=symbol, head=chain.head))
            chosen.update(members)
        else:
            name = canonical_name(token)
            if name not in chain.nuclides:
                raise ChainError(tr("{name} gehört nicht zur Zerfallskette von {head}.", name=name, head=chain.head))
            chosen.add(name)
    if chain.head in chosen:
        raise ChainError(tr("Die Mutter {head} kann nicht abgetrennt sein – sie ist die Bezugsgröße.", head=chain.head))
    return tuple(n for n in chain.radioactive if n in chosen)


def initial_equilibrium(chain: DecayChain, quantity: Quantity | str,
                        separated: Iterable[str] = ()) -> dict[str, float]:
    """Anfangszustand "Mutter im Gleichgewicht mit ihren Töchtern".

    Jede Tochter :math:`k` erhält :math:`N_k = r_k\\,A_1/\\lambda_k` mit dem
    Gleichgewichtsverhältnis :math:`r_k`.

    Args:
        chain: Die Zerfallskette.
        quantity: Menge der Mutter.
        separated: Glieder, die abweichend davon bei null starten (z. B.
            chemisch abgetrennt, siehe :func:`parse_separated`).

    Raises:
        ChainError: wenn sich für ein nicht abgetrenntes Glied kein
            Gleichgewicht einstellt.
    """
    separated = set(separated)
    n_head = chain.atoms_from(chain.head, quantity)
    a_head = n_head * chain.lam(chain.head)
    initial = {chain.head: n_head}
    for name, ratio in chain.equilibrium_ratios().items():
        if name == chain.head or name in separated:
            continue
        if ratio is None:
            raise ChainError(
                tr("Für {name} stellt sich kein Gleichgewicht mit {head} ein (ein Glied auf dem "
                   "Weg ist langlebiger als die Mutter). Bitte {name} als abgetrennt angeben oder "
                   "den Anfangszustand „nur Mutter“ wählen.", name=name, head=chain.head))
        initial[name] = a_head * ratio / chain.lam(name)
    return initial


def separated_assumption(separated: Sequence[str]) -> str:
    """Annahme-Text für den Anfangszustand "Gleichgewicht außer abgetrennten Gliedern"."""
    return (tr("Zum Zeitpunkt 0 standen alle Glieder im Gleichgewicht mit der Mutter, außer "
               "den abgetrennten ({v}) – diese waren null.", v=', '.join(separated)))


#: Wählbare Anfangszustände der Vorwärtsrechnung: Schlüssel -> Beschreibung.
INITIAL_STATES = {
    "nur-mutter": N_("Zum Zeitpunkt 0 liegt nur die Mutter vor (frisch abgetrennt)"),
    "gleichgewicht": N_("Zum Zeitpunkt 0 steht die Mutter im Gleichgewicht mit ihren Töchtern"),
}

#: Englische Schreibweisen der Anfangszustände (Kommandozeile).
STATE_ALIASES = {"parent-only": "nur-mutter", "equilibrium": "gleichgewicht"}


def state_key(text: str) -> str:
    """Interner Schlüssel eines Anfangszustands aus deutscher oder englischer Schreibweise."""
    key = STATE_ALIASES.get(text.strip().lower(), text.strip().lower())
    if key not in INITIAL_STATES:
        raise ChainError(tr("Unbekannter Anfangszustand '{state}'.", state=text))
    return key


def build_initial(chain: DecayChain, quantity: Quantity | str, state: str = "nur-mutter",
                  extra: dict[str, Quantity | str] | None = None,
                  separated: Sequence[str] = ()) -> dict[str, float]:
    """Stellt den Anfangszustand einer Vorwärtsrechnung zusammen.

    Args:
        chain: Die Zerfallskette.
        quantity: Menge der Mutter zum Zeitpunkt 0.
        state: ``"nur-mutter"`` oder ``"gleichgewicht"`` (:data:`INITIAL_STATES`).
        extra: Zusätzlich vorgegebene Anfangsmengen einzelner Töchter; sie
            ersetzen den Wert aus ``state``.
        separated: Nur bei ``"gleichgewicht"``: Glieder, die bei null starten.

    Returns:
        Teilchenzahlen je Nuklid zum Zeitpunkt 0.
    """
    from .nuclides import canonical_name
    if state == "nur-mutter":
        initial = initial_pure_parent(chain, quantity)
    elif state == "gleichgewicht":
        initial = initial_equilibrium(chain, quantity, separated)
    else:
        raise ChainError(tr("Unbekannter Anfangszustand '{state}'.", state=state))
    for name, value in (extra or {}).items():
        name = canonical_name(name)
        if name not in chain.nuclides:
            raise ChainError(tr("{name} gehört nicht zur Zerfallskette von {head}.", name=name, head=chain.head))
        initial[name] = chain.atoms_from(name, value)
    if not initial.get(chain.head, 0) > 0:
        raise ChainError(tr("Die Menge der Mutter muss größer als null sein."))
    return initial


# --------------------------------------------------------------------------
# Rückrechnung aus Messwerten
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class AgeEstimate:
    """Eine mögliche Lösung für die seit der Abtrennung vergangene Zeit.

    Attributes:
        time: Bester Wert in s.
        low: Untere Grenze in s (aus der Messunsicherheit).
        high: Obere Grenze in s; ``math.inf``, wenn nach oben offen.
        activities: Aktivitäten aller radioaktiven Glieder zum Messzeitpunkt (Bq).
        head_initial: Aktivität der Mutter zum Zeitpunkt 0 (Bq).
    """

    time: float
    low: float
    high: float
    activities: dict[str, float]
    head_initial: float


@dataclass(frozen=True)
class InverseResult:
    """Ergebnis einer Rückrechnung.

    Attributes:
        chain: Die Zerfallskette.
        solutions: Mögliche Zeiten (leer, wenn es keine Lösung gibt; mehrere,
            wenn die Messung mehrdeutig ist).
        warnings: Hinweise und Warnungen im Klartext.
        assumptions: Die Annahmen, unter denen das Ergebnis gilt.
        activities: Nur bei :func:`members_in_equilibrium`: Aktivitäten aller
            Glieder im Gleichgewicht (Bq).
        min_age: Bei Gleichgewicht: Zeit, die seit der Abtrennung mindestens
            vergangen sein muss (s), sonst ``None``.
        relative_uncertainty: Angesetzte relative Messunsicherheit.
        initial: Anfangszustand je Teilchen der Mutter (für Diagramme).
        separated: Bei Zeitpunkt 0 abgetrennte Glieder (leer = "nur Mutter").
    """

    chain: DecayChain
    solutions: tuple[AgeEstimate, ...] = ()
    warnings: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    activities: dict[str, float] = field(default_factory=dict)
    min_age: float | None = None
    relative_uncertainty: float = 0.0
    initial: dict[str, float] = field(default_factory=dict)
    separated: tuple[str, ...] | None = None


# Annahmen als (deutsche) Katalogschlüssel; angezeigt werden sie mit tr(...).
ASSUMPTION_CLOSED = N_("Geschlossenes System: Seit dem Zeitpunkt 0 ist kein Glied der Kette "
                       "entwichen, abgetrennt oder hinzugekommen (z. B. kein Edelgasverlust, "
                       "keine Elution).")
ASSUMPTION_CLOSED_REF = N_("Geschlossenes System: Seit dem Referenzzeitpunkt ist kein Glied der "
                           "Kette entwichen, abgetrennt oder hinzugekommen (z. B. kein "
                           "Edelgasverlust, keine Elution).")
ASSUMPTION_PURE = N_("Zum Zeitpunkt 0 lag ausschließlich das Mutternuklid vor (frisch abgetrennt).")
ASSUMPTION_EQUILIBRIUM = N_("Das radioaktive Gleichgewicht ist vollständig eingestellt.")

#: Anfangszustand als Satz: (Zustand, bezogen auf Referenzzeitpunkt?) -> Text.
_STATE_SENTENCES = {
    ("nur-mutter", False): N_("Zum Zeitpunkt 0 liegt nur die Mutter vor (frisch abgetrennt)."),
    ("gleichgewicht", False): N_("Zum Zeitpunkt 0 steht die Mutter im Gleichgewicht mit ihren "
                                 "Töchtern."),
    ("nur-mutter", True): N_("Zum Referenzzeitpunkt liegt nur die Mutter vor (frisch abgetrennt)."),
    ("gleichgewicht", True): N_("Zum Referenzzeitpunkt steht die Mutter im Gleichgewicht mit "
                                "ihren Töchtern."),
}


def closed_system_text(reference: bool = False) -> str:
    """Annahme "geschlossenes System" in der aktuellen Sprache.

    Args:
        reference: ``True`` = bezogen auf den Referenzzeitpunkt des
            Aufteilungsplans statt auf den Zeitpunkt 0 der Kette.
    """
    return tr(ASSUMPTION_CLOSED_REF if reference else ASSUMPTION_CLOSED)


def initial_state_text(state: str, reference: bool = False) -> str:
    """Anfangszustand (:data:`INITIAL_STATES`) als Annahme-Satz in der aktuellen Sprache."""
    return tr(_STATE_SENTENCES[(state, reference)])


def _bisect(f: Callable[[float], float], a: float, b: float, iterations: int = 80,
            rel_tol: float = 1e-13) -> float:
    """Nullstelle von ``f`` zwischen ``a`` und ``b`` (Vorzeichenwechsel vorausgesetzt).

    Bricht ab, sobald das Intervall relativ kleiner als ``rel_tol`` ist.
    """
    fa = f(a)
    for _ in range(iterations):
        if b - a <= rel_tol * abs(b):
            break
        m = 0.5 * (a + b)
        fm = f(m)
        if fm == 0:
            return m
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)


def _roots(f: Callable[[float], float], target: float, grid: Sequence[float],
           values: Sequence[float]) -> list[float]:
    """Alle Zeiten auf dem Raster, zu denen ``f`` den Wert ``target`` annimmt."""
    roots = []
    for i in range(len(grid) - 1):
        d0, d1 = values[i] - target, values[i + 1] - target
        if d0 == 0:
            roots.append(grid[i])
        elif (d0 > 0) != (d1 > 0) and d1 != 0:
            roots.append(_bisect(lambda t: f(t) - target, grid[i], grid[i + 1]))
    if values[-1] == target:
        roots.append(grid[-1])
    return roots


def _scaled(template: dict[str, float], n0: float) -> dict[str, float]:
    """Anfangszustand je Mutter-Teilchen auf ``n0`` Teilchen der Mutter hochgerechnet."""
    return {name: value * n0 for name, value in template.items()}


def _template(chain: DecayChain, separated: Sequence[str] | None) -> dict[str, float]:
    """Anfangszustand für ein Teilchen der Mutter.

    ``separated is None`` bedeutet "nur Mutter"; sonst Gleichgewicht außer den
    abgetrennten Gliedern.
    """
    if separated is None:
        return {chain.head: 1.0}
    return initial_equilibrium(chain, Quantity("amount", 1.0 / N_A), separated)


def _initial_assumption(separated: Sequence[str] | None) -> str:
    return tr(ASSUMPTION_PURE) if separated is None else separated_assumption(separated)


def _estimate(chain: DecayChain, f: Callable[[float], float], target: float, rel_unc: float,
              scale: Callable[[float], float],
              template: dict[str, float]) -> tuple[list[AgeEstimate], list[float]]:
    """Sucht alle Zeiten mit ``f(t) = target`` und ihre Unsicherheitsbereiche.

    Der Bereich einer Lösung reicht bis zur jeweils nächsten Zeit, zu der ``f``
    den um die Messunsicherheit verschobenen Wert annimmt.  Wird ein solcher
    Wert nie erreicht, bleibt der Bereich nach dieser Seite offen.

    Args:
        scale: Liefert zur Zeit ``t`` die Teilchenzahl der Mutter bei ``t = 0``,
            die zum Messwert passt.
        template: Anfangszustand je Teilchen der Mutter.
    """
    grid = [0.0] + chain.time_grid()
    values = [f(t) for t in grid]
    centre = _roots(f, target, grid, values)
    bounds = sorted(_roots(f, target * (1 - rel_unc), grid, values)
                    + _roots(f, target * (1 + rel_unc), grid, values)) if rel_unc > 0 else []
    estimates = []
    for t in centre:
        low = max((b for b in bounds if b < t), default=0.0) if rel_unc > 0 else t
        high = min((b for b in bounds if b > t), default=math.inf) if rel_unc > 0 else t
        n0 = scale(t)
        solution = chain.solve(_scaled(template, n0))
        estimates.append(AgeEstimate(t, low, high, solution.activities(t),
                                     n0 * chain.lam(chain.head)))
    return estimates, values


def _check_member(chain: DecayChain, member: str) -> str:
    """Prüft, dass ``member`` eine radioaktive Tochter (nicht die Mutter) der Kette ist."""
    from .nuclides import canonical_name
    name = canonical_name(member)
    if name not in chain.nuclides:
        raise ChainError(tr("{member} gehört nicht zur Zerfallskette von {head}.", member=member, head=chain.head))
    if chain.nuclides[name].stable:
        raise ChainError(tr("{name} ist stabil und hat keine Aktivität.", name=name))
    return name


def _age_warnings(estimates: Sequence[AgeEstimate], rel_unc: float) -> list[str]:
    """Allgemeine Warnungen zu Mehrdeutigkeit und schlechter Bestimmtheit."""
    warnings = []
    if len(estimates) > 1:
        warnings.append(
            tr("Die Messung ist mehrdeutig: {len} verschiedene Zeiten passen zu den "
               "Messwerten. Zusatzwissen (z. B. ungefähres Alter) ist nötig, um zu "
               "entscheiden.", len=len(estimates)))
    for e in estimates:
        if math.isinf(e.high):
            warnings.append(
                tr("Innerhalb der Messunsicherheit ist die Zeit nach oben offen – es lässt sich "
                   "nur ein Mindestalter angeben."))
            break
        if e.time > 0 and (e.high - e.low) / e.time > 1.0:
            warnings.append(
                tr("Die Zeit ist schlecht bestimmt: Der Unsicherheitsbereich ist größer als der "
                   "Wert selbst (Messung nahe am Gleichgewicht oder am Maximum der Tochter)."))
            break
    if rel_unc == 0:
        warnings.append(tr("Ohne Angabe einer Messunsicherheit wird kein Zeitbereich berechnet."))
    return warnings


def age_from_ratio(chain: DecayChain, member: str, member_activity: float,
                   head_activity: float, relative_uncertainty: float = 0.0,
                   separated: Sequence[str] | None = None) -> InverseResult:
    """Vergangene Zeit aus dem gemessenen Aktivitätsverhältnis Tochter/Mutter.

    Unter den Annahmen "geschlossenes System" und einem bekannten
    Anfangszustand – nur Mutter oder Gleichgewicht außer abgetrennten
    Gliedern – wächst die Tochter ein; gesucht ist :math:`t` mit

    .. math:: \\frac{A_k(t)}{A_1(t)} = \\frac{A_k^\\mathrm{mess}}{A_1^\\mathrm{mess}}

    Die Gleichung wird numerisch gelöst (Raster über alle Zeitskalen, dann
    Intervallhalbierung), weil sie für längere Ketten nicht nach :math:`t`
    auflösbar ist und mehrere Lösungen haben kann.

    Args:
        chain: Die Zerfallskette.
        member: Gemessene Tochter.
        member_activity: Gemessene Aktivität der Tochter in Bq.
        head_activity: Zur selben Zeit gemessene Aktivität der Mutter in Bq.
        relative_uncertainty: Relative Unsicherheit des *Verhältnisses*
            (z. B. 0.07 für 7 %).
        separated: ``None`` = zum Zeitpunkt 0 nur Mutter.  Sonst standen alle
            Glieder im Gleichgewicht, außer diesen (z. B. bei der
            Th-230/U-Datierung: ``("Th-234", "Th-230")``, siehe
            :func:`parse_separated`).

    Raises:
        ChainError: auch dann, wenn sich das Verhältnis bei diesem
            Anfangszustand gar nicht mit der Zeit ändert.
    """
    name = _check_member(chain, member)
    if name == chain.head:
        raise ChainError(tr("Bitte eine Tochter wählen – die Mutter ist die Bezugsgröße."))
    if not (member_activity > 0 and head_activity > 0):
        raise ChainError(tr("Beide Messwerte müssen größer als null sein."))
    target = member_activity / head_activity
    template = _template(chain, separated)
    unit = chain.solve(template)

    def ratio(t: float) -> float:
        head = unit.activity(chain.head, t)
        return unit.activity(name, t) / head if head > 0 else math.inf

    def scale(t: float) -> float:
        return head_activity / unit.activity(chain.head, t)

    _require_change(chain, ratio, name, separated, relative_uncertainty)
    estimates, values = _estimate(chain, ratio, target, relative_uncertainty, scale, template)
    warnings = _age_warnings(estimates, relative_uncertainty)
    limit = chain.equilibrium_ratios().get(name)
    top = max(v for v in values if math.isfinite(v))
    tolerance = max(relative_uncertainty, 1e-3)
    min_age = None
    if limit is not None and limit * (1 - tolerance) <= target <= max(limit, top) * (1 + tolerance):
        warnings.insert(0, (
            tr("Das gemessene Verhältnis {value} entspricht innerhalb der Unsicherheit dem "
               "Gleichgewichtswert {value2}. Im Gleichgewicht ist die Zeit nicht mehr "
               "bestimmbar – es gibt nur ein Mindestalter.", value=fmt_number(target), value2=fmt_number(limit))))
        if not estimates:
            # Bester Wert liegt (knapp) über dem Grenzwert: nur die untere Schranke zählt.
            grid = [0.0] + chain.time_grid()
            lower = _roots(ratio, target * (1 - tolerance), grid, values)
            min_age = max(lower) if lower else None
    if not estimates and min_age is None:
        if target > top:
            origin = tr("reiner Mutter") if separated is None else tr("dem gewählten Anfangszustand")
            warnings.insert(0, (
                tr("Das gemessene Verhältnis {value} ist größer als jeder Wert, der aus {origin} "
                   "entstehen kann (höchstens {value2}). Mindestens eine Annahme ist verletzt: "
                   "Tochter war anfangs schon vorhanden, Mutter wurde abgetrennt, oder das System "
                   "ist nicht geschlossen.", value=fmt_number(target), origin=origin, value2=fmt_number(top))))
        else:
            bottom = min(values)
            if target < bottom:
                warnings.insert(0, (
                    tr("Das gemessene Verhältnis {value} ist kleiner als jeder Wert, der bei diesem "
                       "Anfangszustand auftritt (mindestens {value2}). Mindestens eine Annahme ist "
                       "verletzt.", value=fmt_number(target), value2=fmt_number(bottom))))
            else:
                warnings.insert(0, tr("Zu diesem Verhältnis wurde keine passende Zeit gefunden."))
    return InverseResult(chain, tuple(estimates), tuple(warnings),
                         (closed_system_text(), _initial_assumption(separated)), min_age=min_age,
                         relative_uncertainty=relative_uncertainty, initial=template,
                         separated=None if separated is None else tuple(separated))


def _require_change(chain: DecayChain, f: Callable[[float], float], name: str,
                    separated: Sequence[str] | None, relative_uncertainty: float) -> None:
    """Bricht ab, wenn sich die Messgröße bei diesem Anfangszustand nicht messbar ändert.

    Beispiel: U-234/U-238 bei der Th-230/U-Datierung – U-234 startet im
    Gleichgewicht und bleibt praktisch dort (nur das fehlende Th-234 lässt es
    für einige Monate um ~10⁻⁵ einbrechen); daraus lässt sich keine Zeit
    gewinnen.  "Messbar" heißt: Die Schwankung über alle Zeiten ist größer
    als die Messunsicherheit (mindestens 0,1 %).
    """
    samples = [f(t) for t in [0.0] + chain.time_grid(points_per_decade=10)]
    finite = [v for v in samples if math.isfinite(v)]
    if not finite:
        return
    spread = (max(finite) - min(finite)) / max(abs(v) for v in finite)
    if spread <= max(relative_uncertainty, 1e-3):
        state = (tr("bleibt {name} praktisch im Gleichgewicht", name=name) if separated is not None
                 else tr("ändert sich {name} praktisch nicht", name=name))
        raise ChainError(
            tr("Bei diesem Anfangszustand {state}: Das Verhältnis {name}/{head} schwankt über "
               "alle Zeiten nur um {value} % – weniger als die Messunsicherheit. Eine "
               "Zeitbestimmung ist so nicht möglich; {name} müsste zum Zeitpunkt 0 abgetrennt "
               "gewesen sein oder hinter einem abgetrennten Glied stehen.", state=state, name=name, head=chain.head, value=fmt_number(spread * 100, 2)))


def age_from_initial(chain: DecayChain, member: str, member_activity: float,
                     head_initial_activity: float,
                     relative_uncertainty: float = 0.0,
                     separated: Sequence[str] | None = None) -> InverseResult:
    """Vergangene Zeit aus einer Tochtermessung bei bekannter Anfangsmenge der Mutter.

    Gesucht ist :math:`t` mit :math:`A_k(t) = A_k^\\mathrm{mess}` für die
    Anfangsbedingung :math:`A_1(0) = A_{1,0}`, alle Töchter null.  Weil eine
    Tochter erst ansteigt und später mit der Mutter wieder abfällt, gibt es
    in der Regel **zwei** Lösungen.

    Args:
        chain: Die Zerfallskette.
        member: Gemessenes Glied (Tochter oder die Mutter selbst).
        member_activity: Gemessene Aktivität in Bq.
        head_initial_activity: Aktivität der Mutter zum Zeitpunkt 0 in Bq.
        relative_uncertainty: Relative Unsicherheit des Messwerts.
        separated: wie bei :func:`age_from_ratio`.
    """
    name = _check_member(chain, member)
    if not (member_activity > 0 and head_initial_activity > 0):
        raise ChainError(tr("Messwert und Anfangsaktivität müssen größer als null sein."))
    n0 = head_initial_activity / chain.lam(chain.head)
    template = _template(chain, separated)
    solution = chain.solve(_scaled(template, n0))

    def activity(t: float) -> float:
        return solution.activity(name, t)

    estimates, values = _estimate(chain, activity, member_activity, relative_uncertainty,
                                  lambda _t: n0, template)
    warnings = _age_warnings(estimates, relative_uncertainty)
    if not estimates:
        top = max(values)
        if member_activity > top:
            warnings.insert(0, (
                tr("Die gemessene Aktivität von {name} ist größer als das Maximum, das aus der "
                   "angegebenen Anfangsmenge entstehen kann. Mindestens eine Annahme ist "
                   "verletzt, oder die Anfangsmenge der Mutter war größer.", name=name)))
        else:
            warnings.insert(0, tr("Zu diesem Messwert wurde keine passende Zeit gefunden (die Aktivität ist "
                                  "bereits unter den berechneten Bereich gefallen)."))
    return InverseResult(chain, tuple(estimates), tuple(warnings),
                         (closed_system_text(), _initial_assumption(separated)),
                         relative_uncertainty=relative_uncertainty, initial=template,
                         separated=None if separated is None else tuple(separated))


def members_in_equilibrium(chain: DecayChain, member: str, member_activity: float,
                           relative_uncertainty: float = 0.0) -> InverseResult:
    """Alle Glieder der Kette aus einer einzigen Messung – bei eingestelltem Gleichgewicht.

    Im Gleichgewicht stehen alle Aktivitäten in festen Verhältnissen
    :math:`r_k = A_k / A_1` (:meth:`DecayChain.equilibrium_ratios`).  Aus der
    Messung eines Glieds :math:`m` folgt daher

    .. math:: A_k = A_m^\\mathrm{mess} \\cdot \\frac{r_k}{r_m}

    Die seit der Einstellung vergangene Zeit ist daraus **nicht** bestimmbar;
    angegeben wird nur die Zeit, die seit einer Abtrennung der Mutter
    mindestens vergangen sein muss, damit das Gleichgewicht steht.

    Args:
        chain: Die Zerfallskette.
        member: Gemessenes Glied.
        member_activity: Gemessene Aktivität in Bq.
        relative_uncertainty: Relative Unsicherheit des Messwerts; sie
            überträgt sich unverändert auf alle berechneten Aktivitäten.
    """
    name = _check_member(chain, member)
    if not member_activity > 0:
        raise ChainError(tr("Der Messwert muss größer als null sein."))
    ratios = chain.equilibrium_ratios()
    warnings = []
    if ratios.get(name) is None or ratios[name] <= 0:
        raise ChainError(
            tr("Für {name} stellt sich kein Gleichgewicht mit {head} ein – die Rückrechnung "
               "über das Gleichgewicht ist nicht möglich.", name=name, head=chain.head))
    activities = {}
    for other, ratio in ratios.items():
        if ratio is None:
            warnings.append(tr("Für {other} stellt sich kein Gleichgewicht ein; es wird nicht berechnet.", other=other))
            continue
        activities[other] = member_activity * ratio / ratios[name]
    min_age = chain.equilibrium_time()
    half_head = chain.nuclides[chain.head].half_life_s
    slowest = max(chain.nuclides[n].half_life_s for n in chain.radioactive if n != chain.head)
    if half_head < 100 * slowest:
        warnings.append(
            tr("Transientes Gleichgewicht: Die Mutter zerfällt merklich. Die Verhältnisse der "
               "Glieder bleiben konstant, alle Aktivitäten fallen aber gemeinsam mit der "
               "Halbwertszeit der Mutter ab – die Werte gelten für den Messzeitpunkt."))
    warnings.append(tr("Im Gleichgewicht ist die seit der Einstellung vergangene Zeit nicht "
                       "bestimmbar; angegeben ist nur das Mindestalter."))
    return InverseResult(chain, (), tuple(warnings),
                         (closed_system_text(), tr(ASSUMPTION_EQUILIBRIUM)), activities, min_age,
                         relative_uncertainty)


# --------------------------------------------------------------------------
# Töchter im Aufteilungsplan
# --------------------------------------------------------------------------

ASSUMPTION_HOMOGENEOUS = N_("Homogene Lösung: Jede Portion enthält von jedem Glied denselben "
                            "Anteil wie vom Volumen (keine Adsorption an Gefäßwänden, keine "
                            "Fällung, kein Ausgasen).")


@dataclass(frozen=True)
class PortionDaughters:
    """Aktivitäten aller Glieder in den Portionen eines Aufteilungsplans.

    Attributes:
        chain: Die Zerfallskette des aufgeteilten Nuklids.
        state: Anfangszustand der Töchter zum Referenzzeitpunkt
            (Schlüssel aus :data:`INITIAL_STATES`).
        members: Gezeigte radioaktive Glieder (Mutter zuerst).
        hidden: Glieder, die wegen verschwindend kleiner Aktivität nicht
            gezeigt werden.
        times: Entnahmezeitpunkte der gedeckten Entnahmen (s).
        numbers: Nummern dieser Entnahmen im Plan (1-basiert).
        portions: Je Entnahme die Aktivitäten (Bq) in der Portion zum
            Entnahmezeitpunkt.
        rest_time: Zeitpunkt der letzten Entnahme (s).
        rest: Aktivitäten im Vorrat direkt nach der letzten Entnahme (Bq).
        assumptions: Annahmen, unter denen die Werte gelten.
    """

    chain: DecayChain
    state: str
    members: tuple[str, ...]
    hidden: tuple[str, ...]
    times: tuple[float, ...]
    numbers: tuple[int, ...]
    portions: tuple[dict[str, float], ...]
    rest_time: float
    rest: dict[str, float]
    assumptions: tuple[str, ...]


def portion_daughters(result, chain: DecayChain, state: str = "nur-mutter",
                      threshold: float = 1e-6) -> PortionDaughters:
    """Berechnet, welche Töchter jede Portion eines Aufteilungsplans mitnimmt.

    Der Aufteilungsplan (:func:`activity_partitioning.core.solve_plan`) teilt
    nur die Mutter auf.  Ist die Lösung homogen, nimmt jede Entnahme von
    *jedem* Glied denselben Anteil :math:`f_i` mit (den Volumenanteil).  Weil
    der Vorrat dabei nur maßstäblich kleiner wird, gilt exakt

    .. math:: A_{k,i} = f_i \\, A_k^\\mathrm{Vorrat}(t_i)

    mit der Aktivität :math:`A_k^\\mathrm{Vorrat}(t)` des unangetasteten
    Vorrats.  Der Rest nach der letzten Entnahme ist entsprechend
    :math:`(1 - \\sum_i f_i)\\, A_k^\\mathrm{Vorrat}(t_\\mathrm{letzte})`.

    Args:
        result: Ergebnis einer Planungsrechnung
            (:class:`~activity_partitioning.core.PlanResult`).
        chain: Zerfallskette des aufgeteilten Nuklids.
        state: Zustand der Töchter zum Referenzzeitpunkt (``"nur-mutter"``
            oder ``"gleichgewicht"``).
        threshold: Glieder, deren Aktivität in allen Portionen unter
            ``threshold`` mal der größten Mutteraktivität bleibt, werden nicht
            gezeigt (z. B. Tc-99 hinter Mo-99).

    Raises:
        ChainError: wenn die Kette nicht zum Nuklid passt oder Entnahmen vor
            dem Referenzzeitpunkt liegen.
    """
    stock = result.stock
    if stock.nuclide.name != chain.head:
        raise ChainError(tr("Die Zerfallskette gehört zu {head}, aufgeteilt wird aber {name}.", head=chain.head, name=stock.nuclide.name))
    served = [(i, w) for i, w in enumerate(result.withdrawals, start=1) if w.ok]
    if any(w.time < 0 for _, w in served):
        raise ChainError(tr("Töchter lassen sich nur für Entnahmen ab dem Referenzzeitpunkt berechnen (der "
                            "Anfangszustand gilt zum Referenzzeitpunkt)."))
    initial = build_initial(chain, Quantity("activity", stock.activity), state)
    full = chain.solve(initial)
    names = chain.radioactive
    portions = []
    for _, w in served:
        activities = full.activities(w.time)
        portions.append({n: w.fraction * activities[n] for n in names})
    rest_time = served[-1][1].time if served else 0.0
    # Unverbrauchter Anteil wie im Plan (dort sind Rundungsreste schon entfernt).
    left = max(0.0, result.remaining_ref / stock.activity)
    rest = {n: left * a for n, a in full.activities(rest_time).items()}
    scale = max([p[chain.head] for p in portions] + [rest[chain.head]]) or 1.0
    shown = tuple(n for n in names if n == chain.head
                  or max([p[n] for p in portions] + [rest[n]]) >= threshold * scale)
    hidden = tuple(n for n in names if n not in shown)
    return PortionDaughters(
        chain, state, shown, hidden, tuple(w.time for _, w in served),
        tuple(i for i, _ in served), tuple(portions), rest_time, rest,
        (closed_system_text(reference=True), initial_state_text(state, reference=True),
         tr(ASSUMPTION_HOMOGENEOUS)),
    )
