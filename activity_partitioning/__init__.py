"""Aktivitäts-Planer: radioaktive Aktivität auf Portionen und Zeitpunkte aufteilen.

Das Paket besteht aus

* :mod:`~activity_partitioning.units` – Einheiten, Parsen und Formatieren
* :mod:`~activity_partitioning.nuclides` – Nuklide und JSON-Datenbank
* :mod:`~activity_partitioning.core` – Rechenkern (Zerfall, Pläne, Reichweite)
* :mod:`~activity_partitioning.chains` – Zerfallsketten, Gleichgewicht, Rückrechnung
* :mod:`~activity_partitioning.schedule` – Zeitpunkte und Serien
* :mod:`~activity_partitioning.report` – Tabellen, Zusammenfassung, CSV
* :mod:`~activity_partitioning.plotting` – Diagramme (matplotlib)
* :mod:`~activity_partitioning.cli` – Kommandozeile
* :mod:`~activity_partitioning.gui` – grafische Oberfläche (tkinter)

Kurzbeispiel::

    from activity_partitioning import NuclideDB, Stock, split_equally
    from activity_partitioning.units import TIME_UNITS, format_activity

    p32 = NuclideDB().get("P-32")
    stock = Stock.from_quantity(p32, "37 MBq")
    week = TIME_UNITS["w"]
    plan = split_equally(stock, [0, week, 2 * week, 3 * week])
    print(format_activity(plan.share_unit))   # Aktivität je Portion
"""

from .core import (
    PlanError, PlanResult, Request, Stock, Withdrawal,
    decay, max_runs, required_activity, solve_plan, split_equally, time_to_activity,
)
from .nuclides import Nuclide, NuclideDB
from .units import UnitError

__version__ = "2.1.0"

__all__ = [
    "Nuclide", "NuclideDB", "Stock", "Request", "Withdrawal", "PlanResult",
    "PlanError", "UnitError",
    "decay", "time_to_activity", "solve_plan", "split_equally", "max_runs",
    "required_activity", "__version__",
]
