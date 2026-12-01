"""Tests für Einheiten, Zeitangaben, Kommandozeile, Diagramm und (falls möglich) die GUI."""

import os
from datetime import datetime

import pytest

from activity_partitioning import Nuclide, Stock, split_equally
from activity_partitioning.cli import main as cli
from activity_partitioning.schedule import parse_timepoint, regular_times
from activity_partitioning.units import (
    N_A, UnitError, format_activity, format_duration, parse_activity, parse_duration,
    parse_quantity, parse_specific_activity, parse_volume,
)

DAY = 86400.0


@pytest.mark.parametrize("text, kind, value, per", [
    ("100 kBq", "activity", 1e5, None),
    ("2,5 mCi", "activity", 2.5 * 3.7e7, None),
    ("1 uCi", "activity", 3.7e4, None),
    ("6000 dpm", "activity", 100.0, None),
    ("37 MBq/mL", "activity", 3.7e10, "volume"),
    ("3 pmol", "amount", 3e-12, None),
    ("1e12 Teilchen", "amount", 1e12 / N_A, None),
    ("2 nM", "amount", 2e-9, "volume"),
    ("5 pmol/µL", "amount", 5e-6, "volume"),
    ("50 Ci/mmol", "activity", 50 * 3.7e10 / 1e-3, "amount"),
    ("10 mbq", "activity", 1e7, None),          # Großschreibung wird toleriert, wenn eindeutig
])
def test_parse_quantity(text, kind, value, per):
    q = parse_quantity(text)
    assert (q.kind, q.per) == (kind, per)
    assert q.value == pytest.approx(value)


def test_parse_errors():
    for bad in ("100", "abc", "5 Foo", "5 kBq/Foo"):
        with pytest.raises(UnitError):
            parse_quantity(bad)
    with pytest.raises(UnitError):
        parse_activity("5 pmol")
    with pytest.raises(UnitError):
        parse_activity("5 kBq/mL")
    assert parse_specific_activity("1,85 TBq/mmol") == pytest.approx(1.85e15)
    assert parse_volume("250 µl") == pytest.approx(2.5e-4)


def test_durations_and_formatting():
    assert parse_duration("14 d") == 14 * DAY
    assert parse_duration("1 d 12 h") == 1.5 * DAY
    assert parse_duration("2 Wochen") == 14 * DAY
    assert parse_duration("90min") == 5400
    with pytest.raises(UnitError):
        parse_duration("14")
    assert format_activity(3.7e7) == "37 MBq"
    assert format_activity(3.7e7, "Ci*") == "1 mCi"
    assert format_activity(1234.5, "kBq") == "1,234 kBq"
    assert format_duration(14.268 * DAY) == "14,27 d"


def test_timepoints():
    ref = datetime(2026, 11, 10, 12, 0)
    assert parse_timepoint("0") == 0
    assert parse_timepoint("7 d") == 7 * DAY
    assert parse_timepoint("11.11.2026 12:00", ref) == DAY
    assert parse_timepoint("2026-11-10 18:00", ref) == 6 * 3600
    assert parse_timepoint("09.11.2026", ref) == -1.5 * DAY
    with pytest.raises(UnitError):
        parse_timepoint("11.11.2026")              # Datum ohne Referenz
    with pytest.raises(UnitError):
        parse_timepoint("irgendwann", ref)
    assert regular_times(DAY, 7 * DAY, 3) == [DAY, 8 * DAY, 15 * DAY]


def test_cli_commands(capsys, tmp_path):
    assert cli(["nuklide"]) == 0
    assert "P-32" in capsys.readouterr().out

    # P-32: T½ = 14,273 d (DDEP, NucDB)
    assert cli(["zerfall", "-n", "P-32", "-m", "37 MBq", "--nach", "14,273 d", "--bis", "1 MBq"]) == 0
    assert "18,5 MBq" in capsys.readouterr().out

    png, csv = tmp_path / "plan.png", tmp_path / "plan.csv"
    assert cli(["aufteilen", "-n", "P-32", "-m", "37 MBq", "-V", "100 µL", "--intervall", "7 d",
                "--anzahl", "4", "--plot", str(png), "--csv", str(csv)]) == 0
    out = capsys.readouterr().out
    assert "5,174 MBq" in out and "38,77 µL" in out
    assert png.stat().st_size > 10_000
    assert csv.read_text(encoding="utf-8-sig").count("\n") == 5

    assert cli(["reichweite", "-n", "S-35", "-m", "5 MBq", "--je", "100 kBq", "--intervall", "7 d",
                "-r", "01.11.2026", "--start", "10.11.2026"]) == 0
    assert "reicht für 23" in capsys.readouterr().out

    assert cli(["plan", "-n", "P-32", "-m", "10 MBq", "--entnahme", "0=5 MBq", "7 d=5 MBq"]) == 1
    assert "NICHT GEDECKT" in capsys.readouterr().out

    assert cli(["bedarf", "-n", "P-32", "--intervall", "7 d", "--anzahl", "3", "--je", "1 MBq"]) == 0
    assert "4,379 MBq" in capsys.readouterr().out

    assert cli(["plan", "-n", "Xx-1", "-m", "10 MBq", "--entnahme", "0=5 MBq"]) == 2
    assert "nicht in der Nukliddatenbank" in capsys.readouterr().err


@pytest.mark.parametrize("reference", [None, datetime(2026, 11, 10, 12, 0)])
@pytest.mark.parametrize("log", [False, True])
def test_plot_variants(tmp_path, reference, log):
    from activity_partitioning.plotting import plot_plan
    stock = Stock(Nuclide("P-32", 14.268, "d"), 37e6, reference=reference)
    for plan in (split_equally(stock, [0, 7 * DAY, 14 * DAY]), split_equally(stock, [])):
        fig = plot_plan(plan, unit="Ci*", log=log)
        target = tmp_path / "p.png"
        fig.savefig(target)
        assert target.stat().st_size > 5000


def test_gui_smoke():
    """Startet die Oberfläche unsichtbar, rechnet alle Aufgaben einmal durch."""
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        app.compute_plan()
        assert app.result.feasible and len(app.result.withdrawals) == 4
        assert app.result.share_unit == pytest.approx(5.173e6, rel=1e-3)

        app.v_run_value.set("2; 1")
        app.v_run_unit.set("MBq")
        app.compute_runs()
        assert app.result.n_served >= 5
        app.runs_to_plan()
        app.compute_plan()
        assert app.result.feasible
        app.compute_required()
        assert app.result.remaining_ref == pytest.approx(0, abs=1)

        app.v_row_time.set("3 d")
        app.v_row_kind.set("Feste Aktivität")
        app.v_row_value.set("999")
        app.v_row_unit.set("GBq")
        app.plan_add()
        app.compute_plan()
        assert not app.result.feasible

        app.v_log.set(True)
        app.refresh_output()
        app.compute_decay_at()
        app.compute_decay_until()
        assert "MBq" in app.v_dec_result.get()
        app.plot_decay_only()

        app.v_amount.set("abc")                    # Fehler landen in der Statuszeile
        app.compute_plan()
        assert "abc" in app.status.get()
        app.update()
    finally:
        app.destroy()
