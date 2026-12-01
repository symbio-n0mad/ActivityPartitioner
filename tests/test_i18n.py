"""Tests der Zweisprachigkeit (Deutsch/Englisch)."""

import json
import os
import re

import pytest

from activity_partitioning import i18n
from activity_partitioning.cli import main as cli
from activity_partitioning.cli_names import normalize_argv
from activity_partitioning.i18n_keys import collect_keys, placeholders
from activity_partitioning.units import UnitError, fmt_number, parse_number

#: Wörter, die in englischer Ausgabe nicht vorkommen dürfen (deutsche Reste).
GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|oder|der|die|das|nicht|mit|für|bei|von|zum|zur|ist|"
                    r"Aktivität|Zeitpunkt|Entnahme|Vorrat|Mutter|Tochter|Töchter|Glied|Glieder|"
                    r"Gleichgewicht|Anteil|Durchlauf|Durchläufe|Fehler|Lösung|ACHTUNG|Hinweis|"
                    r"Annahme|ANNAHMEN|Zerfall|Kette|Menge|Stoffmenge|gesamt|trägerfrei|stabil)\b")


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("de")


def catalog():
    with open(os.path.join(os.path.dirname(i18n.__file__), "locales", "en.json"),
              encoding="utf-8") as fh:
        return {k: v for k, v in json.load(fh).items() if not k.startswith("_")}


def test_catalog_complete_and_consistent():
    keys = collect_keys()
    cat = catalog()
    assert len(keys) > 400
    assert not [k for k in keys if k not in cat], "fehlende Übersetzungen"
    assert not [k for k in cat if k not in keys], "verwaiste Übersetzungen"
    for key, value in cat.items():
        assert placeholders(key) == placeholders(value), key
        assert value.strip(), key
        assert not GERMAN.search(value), f"deutsch in Übersetzung: {value!r}"
        # gleiche Leerzeichen/Zeilenumbrüche am Rand (Tabellen- und Satzbau)
        assert (key[:1].isspace(), key[-1:].isspace()) == (value[:1].isspace(),
                                                           value[-1:].isspace()), key
    # Warnzeilen werden in der GUI an ihrem Anfang erkannt
    assert all(v.startswith("WARNING") for k, v in cat.items() if k.startswith("ACHTUNG"))


def test_language_selection(monkeypatch, tmp_path):
    assert i18n.normalize("de_DE.UTF-8") == "de"
    assert i18n.normalize("English") == "en"
    with pytest.raises(ValueError):
        i18n.normalize("fr")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("ACTPART_LANG")
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert i18n.detect_language() == "en"        # Standard Englisch, unabhängig vom System
    i18n.save_language("de")                     # gespeicherte Einstellung schlägt Standard
    assert i18n.detect_language() == "de"
    monkeypatch.setenv("ACTPART_LANG", "en")     # Umgebungsvariable schlägt Einstellung
    assert i18n.detect_language() == "en"


def test_numbers_and_dates(english):
    assert fmt_number(1234.5) == "1234" and fmt_number(2.5) == "2.5"
    assert parse_number("1.500") == 1.5 and parse_number("2,5") == 2.5
    with pytest.raises(UnitError, match="ambiguous"):
        parse_number("1,500")
    with pytest.raises(UnitError, match="thousands"):
        parse_number("12,500,000")
    assert i18n.date_format() == "%Y-%m-%d %H:%M"
    i18n.set_language("de")
    assert fmt_number(2.5) == "2,5"
    with pytest.raises(UnitError, match="mehrdeutig"):
        parse_number("1.500")
    assert parse_number("1,500") == 1.5


def test_argv_normalization():
    i18n.set_language("en")
    assert normalize_argv(["aufteilen", "--nuklid", "P-32", "--zeiten", "0", "--anteil=7 d"]) == \
        ["split", "--nuclide", "P-32", "--times", "0", "--share=7 d"]
    # Werte bleiben unangetastet, auch wenn sie wie Befehle aussehen
    assert normalize_argv(["plan", "--nuklid", "plan"]) == ["plan", "--nuclide", "plan"]
    i18n.set_language("de")
    assert normalize_argv(["--lang", "de", "back-calc", "--measured", "Y-90=1 Bq"]) == \
        ["--sprache", "de", "rueckrechnung", "--gemessen", "Y-90=1 Bq"]


ENGLISH_RUNS = [
    ["--help"],
    ["split", "--help"], ["runs", "--help"], ["plan", "--help"], ["required", "--help"],
    ["decay", "--help"], ["chain", "--help"], ["daughters", "--help"], ["back-calc", "--help"],
    ["nuclides"],
    ["decay", "-n", "P-32", "-m", "37 MBq", "-r", "2026-11-10", "--at", "14 d", "2026-12-24",
     "--until", "1 MBq"],
    ["decay", "-n", "P-32", "-m", "37 MBq"],
    ["split", "-n", "P-32", "-m", "37 MBq", "-V", "100 µL", "--interval", "7 d", "--count", "4"],
    ["runs", "-n", "S-35", "-m", "5 MBq", "--each", "100 kBq", "--interval", "7 d", "--max", "3"],
    ["plan", "-n", "P-32", "-m", "10 MBq", "--withdraw", "0=5 MBq", "7 d=5 MBq"],
    ["plan", "-n", "Sr-90", "-m", "37 kBq", "--share", "0", "30 d=2", "--reserve", "1 kBq",
     "--daughters", "equilibrium"],
    ["required", "-n", "P-32", "--interval", "7 d", "--count", "3", "--each", "1 MBq"],
    ["chain", "-n", "U-235"],
    ["daughters", "-n", "Mo-99", "-m", "1 GBq", "--at", "6 h", "24 h"],
    ["daughters", "-n", "U-238", "-m", "1 Bq", "--initial", "equilibrium", "--separated",
     "from Th-230", "--at", "1e4 a"],
    ["back-calc", "-n", "Mo-99", "--measured", "Tc-99m=550 MBq", "--parent", "900 MBq",
     "--uncertainty", "5", "--measured-at", "2026-11-10 12:00"],
    ["back-calc", "-n", "Mo-99", "--measured", "Tc-99m=550 MBq", "--parent-initial", "1 GBq",
     "--uncertainty", "5"],
    ["back-calc", "-n", "Ac-225", "--measured", "Bi-213=1 MBq", "--equilibrium"],
    ["back-calc", "-n", "U-238", "--measured", "Th-230=0.5 Bq", "--parent", "1 Bq",
     "--separated", "Th", "--uncertainty", "2"],
    ["back-calc", "-n", "Mo-99", "--measured", "Tc-99m=2 GBq", "--parent-initial", "1 GBq"],
    ["split", "-n", "P-32", "-m", "50 µg", "--specific-activity", "10 GBq/mg", "--interval",
     "7 d", "--count", "3"],
    ["decay", "-n", "U-238", "-m", "1 g", "--molar-mass", "238.05", "--at", "1 a"],
    ["daughters", "-n", "U-238", "-m", "1 g", "--molar-mass", "U-238=238.05", "--at", "1e4 a"],
    ["chain", "-n", "Np-237"],
    ["split", "-n", "P-32", "-m", "1,500 MBq", "--times", "0"],              # Fehlerfall
    ["plan", "-n", "Xx-1", "-m", "1 MBq", "--withdraw", "0=1 MBq"],          # Fehlerfall
]


@pytest.mark.parametrize("argv", ENGLISH_RUNS, ids=lambda a: " ".join(a)[:40])
def test_english_cli_has_no_german(capsys, argv):
    try:
        cli(["--lang", "en"] + argv)
    except SystemExit:                       # --help
        pass
    out = capsys.readouterr()
    text = out.out + out.err
    assert text.strip()
    leftovers = [line for line in text.splitlines() if GERMAN.search(line)
                 and "nicht in der Kette / not in chain" not in line]
    assert not leftovers, leftovers


def test_english_csv_and_plot(tmp_path, english):
    csv = tmp_path / "plan.csv"
    png = tmp_path / "plan.png"
    assert cli(["--lang", "en", "split", "-n", "P-32", "-m", "37 MBq", "-r", "2026-11-10",
                "--interval", "7 d", "--count", "2", "--csv", str(csv), "--plot", str(png)]) == 0
    head, first = csv.read_text(encoding="utf-8-sig").splitlines()[:2]
    assert head.startswith("No.,Time,t / d,Withdrawal / Bq")
    assert first.startswith("1,2026-11-10 00:00,0,") and ";" not in first
    from activity_partitioning.core import Stock, split_equally
    from activity_partitioning.nuclides import NuclideDB
    from activity_partitioning.plotting import plot_plan
    fig = plot_plan(split_equally(Stock(NuclideDB().get("P-32"), 1e6), [0, 86400]))
    texts = [fig.axes[0].get_ylabel(), fig.axes[0].get_title()] + \
        [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert not any(GERMAN.search(t) for t in texts), texts


def test_german_commands_still_work_in_english(capsys):
    assert cli(["--lang", "en", "aufteilen", "--nuklid", "P-32", "--menge", "37 MBq",
                "--zeiten", "0", "7 d"]) == 0
    assert "Covered withdrawals: 2 of 2" in capsys.readouterr().out
    assert cli(["--lang", "de", "split", "--nuclide", "P-32", "--amount", "37 MBq",
                "--times", "0", "7 d"]) == 0
    assert "Gedeckte Entnahmen: 2 von 2" in capsys.readouterr().out


def test_gui_in_english(monkeypatch):
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    i18n.set_language("en")
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        assert app.pages.tab(0, "text").strip() == "Split activity"
        assert app.v_amount_per.get() == "total" and app.v_row_kind.get() == "Share (weight)"
        app.compute_plan()
        assert app.result.feasible
        summary = app.txt_summary.get("1.0", "end")
        assert "Covered withdrawals: 4 of 4" in summary and not GERMAN.search(summary)
        # Art "fest" in Englisch hinzufügen
        app.v_row_kind.set("Fixed activity")
        app.v_row_value.set("1")
        app.v_row_unit.set("MBq")
        app.v_row_time.set("3 d")
        app.plan_add()
        assert app.plan_rows[-1]["kind"] == "Feste Aktivität"        # interner Schlüssel
        app.compute_plan()
        # Töchter je Portion (englische Auswahl)
        app.v_nuclide.set("Sr-90")
        app.v_daughters.set("show – reference: equilibrium")
        app.compute_plan()
        assert "Y-90" in app.tv_daughters.cget("columns")
        assert "Remainder" in [app.tv_daughters.item(i, "values")[0]
                               for i in app.tv_daughters.get_children()]
        # Mengenangabe in Teilchen ("particles")
        app.v_amount.set("1e12")
        app.v_amount_unit.set("particles")
        assert "⚠" not in app.v_stock_info.get()
        # Sprachwechsel: Fenster wird zum Neuaufbau geschlossen
        monkeypatch.setattr("activity_partitioning.gui.save_language", lambda lang: None)
        app.switch_language("de")
        assert app.restart_language == "de"
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass
        i18n.set_language("de")
