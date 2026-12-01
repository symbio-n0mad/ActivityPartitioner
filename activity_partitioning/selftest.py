"""Selbsttest der gebauten Fassung (ohne Fenster).

``build.py`` startet das fertige AppImage bzw. ``actpart-cli.exe`` mit
``--selftest``.  Geprüft wird, ob alles mitgepackt wurde, was zur Laufzeit
gebraucht wird: Nukliddatenbank (mit Molmassen), Übersetzungen, Icon,
HTML-Dokumentation, Rechenkern, Zerfallsketten, Diagramme (hell und dunkel),
die Tk-Anbindung von matplotlib und die Kommandozeile in beiden Sprachen.  Ein Fenster wird dabei nicht geöffnet, der Test läuft also auch
ohne Bildschirm.
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path


def _check(name: str, func) -> bool:
    try:
        detail = func()
    except Exception as exc:                         # noqa: BLE001 – alles melden
        print(f"  FEHLER  {name}: {type(exc).__name__}: {exc}")
        return False
    print(f"  ok      {name}" + (f" ({detail})" if detail else ""))
    return True


def main() -> int:
    """Führt alle Prüfungen aus; Rückgabewert 0 = alles in Ordnung."""
    from . import __version__
    print(f"Selbsttest Aktivitäts-Planer {__version__} (Python {sys.version.split()[0]})")

    def database():
        # NUCDB-INTEGRATION 1.2: im gebauten Programm muss die mitgepackte
        # Datenbank vollständig sein (4454 Nuklide in Datenstand 2026.11).
        from .nuclides import NuclideDB
        db = NuclideDB(overlay=False)
        total = len(db.db.nuclides())
        assert total >= 4454, f"nur {total} Nuklide"
        assert "U-238" in db and db.get("Mo-99").decays
        assert db.get("U-238").molar_mass and db.molar_mass_for("P-32", False)[0]
        return f"{total} Nuklide, Stand {db.data_version}, aus {db.path}"

    def catalog():
        from .i18n import catalog as load
        entries = load("en")
        assert len(entries) > 400
        return f"{len(entries)} englische Texte"

    def icon():
        path = Path(__file__).with_name("resources") / "icon.png"
        assert path.stat().st_size > 1000
        return path.name

    def documentation():
        from .docs import local_documentation
        from .nuclides import is_frozen
        index = local_documentation()
        if index is None:
            # im Quellcode ohne Doku-Bau erlaubt (dann öffnet sich die Online-Fassung)
            assert not is_frozen(), "HTML-Dokumentation fehlt im Programmpaket"
            return "nicht gebaut – Hilfe öffnet die Online-Fassung"
        assert (index.parent / "Dokumentation.html").stat().st_size > 50_000
        assert (index.parent / "_static" / "mathjax" / "tex-mml-chtml.js").is_file()
        return "HTML mit MathJax"

    def core():
        from .core import Stock, split_equally
        from .nuclides import NuclideDB
        plan = split_equally(Stock(NuclideDB().get("P-32"), 37e6), [0, 7 * 86400])
        first, second = plan.withdrawals
        # gleiche Portionen, Vorrat restlos aufgeteilt
        assert plan.feasible and abs(first.activity - second.activity) < 1e-6 * first.activity
        assert abs(first.fraction + second.fraction - 1) < 1e-9
        return f"Aufteilen, {first.activity / 1e6:.2f} MBq je Portion"

    def chains():
        from .chains import DecayChain
        from .nuclides import NuclideDB
        chain = DecayChain(NuclideDB(), "U-238")
        assert chain.equilibrium_time() > 1e13
        return "U-238-Reihe"

    def plot():
        import matplotlib
        matplotlib.use("Agg")
        from .core import PlanResult, Stock
        from .nuclides import NuclideDB
        from .plotting import plot_plan
        buffer = io.BytesIO()
        from . import plotting
        result = PlanResult(Stock(NuclideDB().get("P-32"), 1e6), ())
        try:
            for dark in (True, False):
                plotting.use_dark(dark)
                plot_plan(result).savefig(buffer)
        finally:
            plotting.use_dark(False)
        assert buffer.tell() > 10000
        return "PNG, hell und dunkel"

    def tk_backend():
        import tkinter                                # noqa: F401 – nur das Laden zählt
        from matplotlib.backends import backend_tkagg  # noqa: F401
        from PIL import ImageTk, _tkinter_finder      # noqa: F401 – Werkzeugleiste
        return f"Tk {tkinter.TkVersion}"

    def window():
        """Baut das Hauptfenster unsichtbar auf (nur mit Bildschirm möglich)."""
        import os
        import tkinter
        if sys.platform != "win32" and not os.environ.get("DISPLAY") \
                and not os.environ.get("WAYLAND_DISPLAY"):
            return "übersprungen – kein Bildschirm"
        from .gui import App
        try:
            app = App(quiet=True)
        except tkinter.TclError as exc:
            return f"übersprungen – {exc}"
        try:
            app.withdraw()
            app.update()
            app.compute_plan()
            assert app.result is not None and app.result.feasible
            app.pages.select(1)
            app.update()
        finally:
            app.destroy()
        return "Hauptfenster und beide Seiten"

    def command_line():
        from .cli import main as cli
        from .i18n import set_language
        for lang, expected in (("de", "Gedeckte Entnahmen"), ("en", "Covered withdrawals")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli(["--lang", lang, "aufteilen", "-n", "P-32", "-m", "1 MBq",
                            "--zeiten", "0", "7 d"])
            assert code == 0 and expected in out.getvalue(), out.getvalue()
        set_language(None)
        return "de + en"

    results = [_check(name, func) for name, func in (
        ("Nukliddatenbank", database), ("Übersetzungen", catalog), ("Icon", icon),
        ("Dokumentation", documentation),
        ("Rechenkern", core), ("Zerfallsketten", chains), ("Diagramm", plot),
        ("Tk/matplotlib", tk_backend), ("Fenster", window), ("Kommandozeile", command_line))]
    ok = all(results)
    print("Selbsttest bestanden." if ok else "Selbsttest FEHLGESCHLAGEN.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
