"""Grafische Oberfläche des Aktivitäts-Planers (tkinter + matplotlib).

Aufbau des Fensters:

* **links** die Eingaben – oben die Stammlösung, darunter je ein Reiter für
  die drei Aufgaben *Entnahmeplan*, *Reichweite* und *Zerfall*;
* **rechts** die Ergebnisse – Zusammenfassung, Diagramm und Tabelle.

Die Oberfläche rechnet nichts selbst: Sie liest die Eingabefelder, ruft den
Rechenkern (:mod:`activity_partitioning.core`) auf und zeigt das Ergebnis mit
denselben Funktionen an, die auch die Kommandozeile benutzt
(:mod:`~activity_partitioning.report`, :mod:`~activity_partitioning.plotting`).

Zeitangaben werden als Text gespeichert und erst beim Berechnen ausgewertet.
So bleibt ein Plan gültig, wenn nachträglich das Referenzdatum geändert wird.
"""

from __future__ import annotations

from .i18n import LANGUAGES, N_, get_language, save_language, set_language, tr

import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from . import __version__, theme
from .core import (
    PlanError, PlanResult, Request, Stock, max_runs, required_activity, solve_plan,
    time_to_activity,
)
from .chain_report import portion_daughter_table
from .chains import ChainError, DecayChain, portion_daughters
from .gui_chains import ChainPanel
from .gui_nuclides import NuclideDialog
from .gui_widgets import NuclidePicker
from .migration import migration_message
from .nuclides import (
    NuclideDB, NuclideDBError, configured_database_path, open_nucdb, set_database_path,
)
from .plotting import light_colors, plot_plan
from .report import stock_lines, table_headers, summary_lines, table_rows, write_csv
from .schedule import display_format, format_timepoint, parse_datetime, parse_timepoint, regular_times
from .units import (
    ACTIVITY_UNITS, UnitError, fmt_number, format_activity, format_duration, format_mass,
    format_molar_mass, parse_activity, parse_duration, parse_molar_mass, parse_number,
    parse_quantity, parse_specific_activity, parse_volume, unit_label,
)

#: Online-Fassung der ausführlichen Dokumentation (wenn die HTML-Doku nicht mitinstalliert ist).
DOCS_URL = "https://github.com/symbio-n0mad/ActivityPartitioner/blob/main/docs/Dokumentation.md"
PROJECT_URL = "https://github.com/symbio-n0mad/ActivityPartitioner"

# Auswahllisten der Einheiten-Comboboxen.
ACT_UNITS = ["Bq", "kBq", "MBq", "GBq", "µCi", "mCi", "Ci", "dpm"]
AMOUNT_UNITS = ACT_UNITS + ["Teilchen", "fmol", "pmol", "nmol", "µmol", "mmol", "mol",
                            "pg", "ng", "µg", "mg", "g"]
#: Bezug der Mengenangabe; der zweite Teil ("µL" ...) ist die Volumeneinheit.
PER_CHOICES = [N_("gesamt"), N_("pro µL"), N_("pro mL"), N_("pro L")]
VOLUME_CHOICES = ["µL", "mL", "L"]
SPEC_CHOICES = ["GBq/mmol", "TBq/mmol", "MBq/mmol", "Ci/mmol", "mCi/mmol", "Bq/mol",
                "GBq/mg", "MBq/mg", "MBq/µg", "Ci/g", "mCi/mg"]
DISPLAY_UNITS = ["Bq*", "Ci*", "Bq", "kBq", "MBq", "GBq", "µCi", "mCi", "Ci"]

#: Auswahl "Töchter je Portion" -> Anfangszustand (None = nicht ausweisen).
DAUGHTER_STATES = {
    N_("nicht ausweisen"): None,
    N_("ausweisen – Referenz: nur Mutter"): "nur-mutter",
    N_("ausweisen – Referenz: Gleichgewicht"): "gleichgewicht",
}

# Art einer Entnahme: intern diese (deutschen) Schlüssel, angezeigt übersetzt.
KIND_FIXED = N_("Feste Aktivität")
KIND_SHARE = N_("Anteil (Gewicht)")


def amount_choices() -> list[str]:
    """Einheiten der Mengenangabe in der aktuellen Sprache."""
    return [unit_label(u) for u in AMOUNT_UNITS]


def daughter_choices() -> list[str]:
    """Auswahl "Töchter je Portion" in der aktuellen Sprache."""
    return [tr(label) for label in DAUGHTER_STATES]


def daughter_state(label: str) -> str | None:
    """Anfangszustand zur angezeigten Auswahl "Töchter je Portion"."""
    return {tr(k): v for k, v in DAUGHTER_STATES.items()}.get(label)


def kind_key(label: str) -> str:
    """Interner Schlüssel (:data:`KIND_FIXED`/:data:`KIND_SHARE`) zur angezeigten Art."""
    return KIND_FIXED if label in (KIND_FIXED, tr(KIND_FIXED)) else KIND_SHARE

HELP_TEXT_DE = """\
KURZANLEITUNG                                      (F1 öffnet dieses Fenster)

1 · Nuklid wählen
  Drei gleichwertige Wege – bei der Stammlösung wie beim Mutternuklid
  einer Kette:
    • Namen eintippen, z. B.  P-32   32p   Tc-99m   U-238.  Ein grünes ✓
      neben dem Feld zeigt, dass das Nuklid erkannt und übernommen ist;
      ein rotes ✗ heißt „unbekannt“.
    • Mit ↓ die Liste öffnen; sie ist beim Tippen schon gefiltert
      („Tc“ → alle Tc-Isotope).  Ohne Text: gebräuchliche Labornuklide.
    • „Auswählen …“ öffnet die durchsuchbare Nuklidliste mit Halbwertszeit,
      Zerfallsart und Molmasse.  Anklicken und „Übernehmen“ – oder
      doppelklicken.
  Gerechnet wird immer mit dem Nuklid, das im Feld steht.

2 · Stammlösung
  Die vorhandene Menge zum Referenzzeitpunkt angeben – als Aktivität,
  Teilchenzahl, Stoffmenge oder Masse (g, mg, µg …), jeweils gesamt oder
  als Konzentration (dann wird das Volumen benötigt).  Mit Volumen
  berechnet das Programm zu jeder Entnahme das Pipettiervolumen.
  „Trägerfrei“ abwählen und die spezifische Aktivität eintragen
  (je mmol oder je mg), wenn das Material geträgert ist.

3 · Massen und Molmasse
  Für Massenangaben braucht das Programm die Molmasse.  Feld „Molmasse“
  leer lassen: Dann gilt der Wert aus NucDB – trägerfrei die Atommasse des
  Nuklids, geträgert das Standardatomgewicht des Elements (CIAAW).  Für
  eine Verbindung als Träger (z. B. Na₂HPO₄) deren Molmasse eintragen.
  Auf der Ketten-Seite gelten die Atommassen der Glieder; eigene Werte
  im Feld „Molmassen“, z. B.  U-238=238,05.

4 · Zeitangaben
  Überall sind erlaubt:
    • Zeitspannen nach dem Referenzzeitpunkt:  0   14 d   6 h   1 d 12 h   2 w
    • Datumsangaben:  24.11.2026   24.11.2026 09:30   2026-11-24 09:30
  Datumsangaben benötigen einen Referenzzeitpunkt.

5 · Entnahmeplan
  Jede Zeile ist eine Entnahme, entweder mit fester Aktivität oder als
  „Anteil“.  Feste Entnahmen werden zuerst bedient; der Rest wird auf die
  Anteile verteilt (Gewicht 1 = alle gleich, Gewicht 2 = doppelt so viel).
  Nur Anteile mit Gewicht 1  =>  gleichmäßige Aufteilung.
  „Serie hinzufügen“ erzeugt regelmäßige Zeitpunkte.
  „Benötigte Ausgangsaktivität“ rechnet rückwärts (z. B. für Bestellungen).

6 · Reichweite
  Bedarf je Durchlauf und Intervall angeben: Das Programm zählt, für wie
  viele Durchläufe der Vorrat reicht, und zeigt den Rest.  Mehrere Werte
  (durch Semikolon getrennt) werden zyklisch wiederholt.

7 · Zerfall
  Aktivität zu einem Zeitpunkt bzw. Zeitpunkt, zu dem eine Aktivität
  erreicht wird.

Alle Aktivitäten einer Entnahme gelten zum jeweiligen Entnahmezeitpunkt.

8 · Seite „Zerfallsketten / Gleichgewicht“
  Eigenständiger Bereich.  Mutternuklid wählen (wie unter 1); die Kette mit
  Verzweigungen und Gleichgewichtsverhältnissen erscheint darunter.
    • Vorwärts: Menge der Mutter zum Zeitpunkt 0 (auch als Masse) und
      Anfangszustand der Töchter angeben -> alle Glieder zu beliebigen
      Zeitpunkten, als Aktivität, Stoffmenge und Masse.
    • Rückwärts: aus einem Messwert alle Glieder (bei Gleichgewicht) oder
      die vergangene Zeit (Mutter mitgemessen bzw. Anfangsmenge bekannt).
  Die Rechnungen gelten nur unter den angezeigten Annahmen; sie müssen per
  Häkchen bestätigt werden.  Warnungen im Ergebnis bitte ernst nehmen
  (mehrdeutig, schlecht bestimmt, Annahme verletzt).

9 · Nukliddatenbank
  Die Nukliddaten kommen aus NucDB.  Eigene Nuklide und eigene Werte
  (Halbwertszeit, Zerfallswege, Molmasse) legt man unter „Datei →
  Nukliddatenbank …“ an; sie gelten für alle Programme, die NucDB benutzen.

10 · Ansicht
  Menü „Ansicht“: Farbschema Hell, Dunkel oder wie das System; Sprache.
  Gespeicherte Diagramme sind immer hell (druckfreundlich).
  Die ausführliche Dokumentation mit allen Formeln: „Hilfe → Dokumentation“.
"""

HELP_TEXT_EN = """\
QUICK GUIDE                                        (F1 opens this window)

1 · Choosing a nuclide
  Three equivalent ways – for the stock solution as well as for the parent
  nuclide of a chain:
    • Type the name, e.g.  P-32   32p   Tc-99m   U-238.  A green ✓ next to
      the field shows that the nuclide is recognised and taken over; a red
      ✗ means “unknown”.
    • Open the list with ↓; it is already filtered while you type
      (“Tc” → all Tc isotopes).  Without text: common lab nuclides.
    • “Choose …” opens the searchable list of nuclides with half-life, decay
      mode and molar mass.  Click a row and “Use” – or double-click.
  Calculations always use the nuclide shown in the field.

2 · Stock solution
  Enter the amount available at the reference time – as activity, number
  of particles, amount of substance or mass (g, mg, µg …), either in total
  or as a concentration (then the volume is required).  With a volume, the
  program also gives the pipetting volume for each withdrawal.
  Untick “carrier-free” and enter the specific activity (per mmol or per
  mg) if the material is carrier-added.

3 · Masses and molar mass
  Masses need the molar mass.  Leave the field “Molar mass” empty to use
  the value from NucDB – carrier-free the atomic mass of the nuclide,
  carrier-added the standard atomic weight of the element (CIAAW).  For a
  compound as carrier (e.g. Na₂HPO₄) enter its molar mass.
  On the chain page the atomic masses of the members are used; enter your
  own values in the field “Molar masses”, e.g.  U-238=238.05.

4 · Times
  Accepted everywhere:
    • time spans after the reference time:  0   14 d   6 h   1 d 12 h   2 w
    • dates:  2026-11-24   2026-11-24 09:30   24.11.2026 09:30
  Dates require a reference time.
  Numbers: decimal point or comma; do not use thousands separators.

5 · Withdrawal plan
  Each row is one withdrawal, either with a fixed activity or as a
  “share”.  Fixed withdrawals are served first; the rest is divided among
  the shares (weight 1 = all equal, weight 2 = twice as much).
  Only shares with weight 1  =>  equal split.
  “Add series” creates regular time points.
  “Required initial activity” calculates backwards (e.g. for ordering).

6 · Runs
  Enter the demand per run and the interval: the program counts how many
  runs the stock lasts for and shows the remainder.  Several values
  (separated by semicolons) are repeated cyclically.

7 · Decay
  Activity at a given time, or the time at which an activity is reached.

All activities of a withdrawal refer to its own withdrawal time.

8 · Page “Decay chains / equilibrium”
  A separate area.  Choose the parent nuclide (as in 1); the chain with its
  branches and equilibrium ratios is shown below.
    • Forward: enter the amount of the parent at time 0 (also as a mass)
      and the initial state of the daughters -> all members at any time,
      as activity, amount of substance and mass.
    • Backward: from one measured value, all members (in equilibrium) or
      the elapsed time (parent measured too, or initial amount known).
  The calculations are only valid under the assumptions shown; they must
  be confirmed by ticking them.  Please take warnings in the result
  seriously (ambiguous, poorly determined, assumption violated).

9 · Nuclide database
  Nuclear data come from NucDB.  Own nuclides and own values (half-life,
  decay paths, molar mass) are added under “File → Nuclide database …”;
  they apply to all programs that use NucDB.

10 · View
  Menu “View”: colour scheme light, dark or as the system; language.
  Saved plots are always light (printer-friendly).
  The detailed documentation with all formulas: “Help → Documentation”.
"""

HELP_TEXTS = {"de": HELP_TEXT_DE, "en": HELP_TEXT_EN}


class App(tk.Tk):
    """Hauptfenster der Anwendung.

    Args:
        quiet: Fehler nicht als Dialog, sondern nur in der Statuszeile zeigen
            (für automatisierte Tests).
        database: Bereits geöffnete Nukliddatenbank (Tests: mit eigener
            Ergänzungsdatenbank); sonst wird NucDB nach der Einstellung
            „Nukliddatenbank“ bzw. automatisch geöffnet.
    """

    def __init__(self, quiet: bool = False, database: NuclideDB | None = None) -> None:
        super().__init__()
        self.title(tr("Aktivitäts-Planer {version}", version=__version__))
        self._set_window_icon()
        self.restart_language: str | None = None   # gesetzt, wenn die Sprache wechselt
        self.restart_requested = False               # Neuaufbau (Sprache, Datenbank)
        self.geometry("1340x840")
        self.minsize(1100, 700)
        self.quiet = quiet
        self.db = database if database is not None else self._open_database()
        migrated = migration_message(self.db) if database is None else None
        self.result: PlanResult | None = None
        self.plan_rows: list[dict] = []      # Zeilen des Entnahmeplans (als Text)

        self.theme_mode = theme.saved_mode()
        theme.apply(self, self.theme_mode)
        self._build_menu()
        self._build_layout()
        self._load_example()
        self.apply_theme(self.theme_mode, save=False)
        self.bind_all("<F1>", lambda _e: self.show_help())
        self.after(50, self.compute_plan)
        # Einträge, die andere Programme in die gemeinsame Ergänzungsdatenbank
        # schreiben, beim Aktivieren des Fensters übernehmen.
        self.bind("<FocusIn>", self._on_focus, add="+")
        if migrated:
            self.set_status(migrated.splitlines()[0])
            if not self.quiet:
                self.after(300, lambda: messagebox.showinfo(tr("Nukliddatenbank"), migrated,
                                                            parent=self))

    def _open_database(self) -> NuclideDB:
        """Öffnet NucDB; scheitert der eingestellte Ordner, wird automatisch gewählt."""
        try:
            return NuclideDB()
        except NuclideDBError as exc:
            if configured_database_path() is None:
                raise
            if not self.quiet:
                messagebox.showerror(
                    tr("Nukliddatenbank"),
                    tr("{error}\n\nEs wird die automatisch gefundene Datenbank verwendet.",
                       error=exc))
            return NuclideDB(nucdb=open_nucdb(use_setting=False))

    def _on_focus(self, event) -> None:
        if event.widget is self and self.db.reload_if_changed():
            self.nuclides_changed()
    # ------------------------------------------------------------------
    # Aufbau der Oberfläche
    # ------------------------------------------------------------------

    def _build_menu(self) -> None:
        menu = tk.Menu(self)
        m_file = tk.Menu(menu, tearoff=False)
        m_file.add_command(label=tr("Tabelle als CSV exportieren …"), command=self.export_csv)
        m_file.add_command(label=tr("Diagramm speichern …"), command=self.save_plot)
        m_file.add_separator()
        m_file.add_command(label=tr("Nukliddatenbank …"), command=self.open_db_dialog)
        m_file.add_command(label=tr("Nukliddatenbank wählen …"), command=self.choose_database)
        m_file.add_command(label=tr("Nukliddatenbank automatisch finden"),
                           command=lambda: self.choose_database(automatic=True))
        m_file.add_separator()
        m_file.add_command(label=tr("Beenden"), command=self.destroy)
        menu.add_cascade(label=tr("Datei"), menu=m_file)

        m_view = tk.Menu(menu, tearoff=False)
        m_theme = tk.Menu(m_view, tearoff=False)
        self.v_theme = tk.StringVar(value=self.theme_mode)
        for mode, label in theme.MODES.items():
            m_theme.add_radiobutton(label=tr(label), value=mode, variable=self.v_theme,
                                    command=lambda m=mode: self.apply_theme(m))
        m_view.add_cascade(label=tr("Farbschema"), menu=m_theme)
        # Sprache: immer zweisprachig beschriftet, damit man sie auch findet,
        # wenn man die eingestellte Sprache nicht liest.
        m_lang = tk.Menu(m_view, tearoff=False)
        self.v_language = tk.StringVar(value=get_language())
        for code, name in LANGUAGES.items():
            m_lang.add_radiobutton(label=name, value=code, variable=self.v_language,
                                   command=lambda c=code: self.switch_language(c))
        m_view.add_cascade(label="Sprache / Language", menu=m_lang)
        menu.add_cascade(label=tr("Ansicht"), menu=m_view)

        m_help = tk.Menu(menu, tearoff=False)
        m_help.add_command(label=tr("Kurzanleitung"), accelerator="F1", command=self.show_help)
        m_help.add_command(label=tr("Dokumentation"), command=self.open_documentation)
        m_help.add_separator()
        m_help.add_command(label=tr("Über"), command=self.show_about)
        menu.add_cascade(label=tr("Hilfe"), menu=m_help)
        self.config(menu=menu)

    def _build_layout(self) -> None:
        # Zwei eigenständige Bereiche als Seiten: Aufteilen und Zerfallsketten.
        self.pages = ttk.Notebook(self)
        self.pages.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        page = ttk.Frame(self.pages)
        self.pages.add(page, text=tr("  Aktivität aufteilen  "))
        paned = ttk.Panedwindow(page, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=(6, 0))
        left = ttk.Frame(paned)
        right = ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self._build_stock(left)
        self.tabs = ttk.Notebook(left)
        self.tabs.pack(fill="both", expand=True, pady=(8, 0))
        self._build_plan_tab()
        self._build_runs_tab()
        self._build_decay_tab()
        self._build_results(right)

        self.chain_panel = ChainPanel(self.pages, self)
        self.pages.add(self.chain_panel, text=tr("  Zerfallsketten / Gleichgewicht  "))

        self.status = tk.StringVar(value=tr("Bereit."))
        self.status_label = ttk.Label(self, textvariable=self.status, anchor="w", padding=(8, 3),
                                      style="Status.TLabel")
        self.status_label.pack(fill="x")

    # --- Stammlösung ----------------------------------------------------

    def _build_stock(self, parent) -> None:
        box = ttk.LabelFrame(parent, text=tr("1 · Stammlösung (Menge zum Referenzzeitpunkt)"), padding=8)
        box.pack(fill="x")
        box.columnconfigure(1, weight=1)

        ttk.Label(box, text=tr("Nuklid")).grid(row=0, column=0, sticky="w")
        self.v_nuclide = tk.StringVar()
        self.nuclide_picker = NuclidePicker(box, self, self.v_nuclide,
                                            on_change=self._update_stock_info,
                                            purpose=tr("Stammlösung"))
        self.nuclide_picker.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
        self.cb_nuclide = self.nuclide_picker         # alter Name (refresh/commit)
        self.v_nuclide_info = tk.StringVar()
        ttk.Label(box, textvariable=self.v_nuclide_info, style="Muted.TLabel", wraplength=440,
                  justify="left").grid(
            row=1, column=1, columnspan=3, sticky="w", padx=4)

        ttk.Label(box, text=tr("Menge")).grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.v_amount = tk.StringVar()
        self.v_amount_unit = tk.StringVar(value="MBq")
        self.v_amount_per = tk.StringVar(value=tr(PER_CHOICES[0]))
        ttk.Entry(box, textvariable=self.v_amount, width=12).grid(
            row=2, column=1, sticky="we", padx=4, pady=(6, 0))
        ttk.Combobox(box, textvariable=self.v_amount_unit, values=amount_choices(), width=9,
                     state="readonly").grid(row=2, column=2, pady=(6, 0))
        ttk.Combobox(box, textvariable=self.v_amount_per, values=[tr(c) for c in PER_CHOICES],
                     width=8,
                     state="readonly").grid(row=2, column=3, padx=(4, 0), pady=(6, 0))

        ttk.Label(box, text=tr("Volumen")).grid(row=3, column=0, sticky="w", pady=(4, 0))
        self.v_volume = tk.StringVar()
        self.v_volume_unit = tk.StringVar(value="µL")
        ttk.Entry(box, textvariable=self.v_volume, width=12).grid(
            row=3, column=1, sticky="we", padx=4, pady=(4, 0))
        ttk.Combobox(box, textvariable=self.v_volume_unit, values=VOLUME_CHOICES, width=9,
                     state="readonly").grid(row=3, column=2, pady=(4, 0))
        ttk.Label(box, text=tr("(optional)"), style="Muted.TLabel").grid(
            row=3, column=3, sticky="w", padx=(4, 0), pady=(4, 0))

        self.v_carrier_free = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text=tr("trägerfrei"), variable=self.v_carrier_free,
                        command=self._toggle_carrier).grid(row=4, column=0, sticky="w", pady=(4, 0))
        self.v_spec = tk.StringVar()
        self.v_spec_unit = tk.StringVar(value=SPEC_CHOICES[0])
        self.e_spec = ttk.Entry(box, textvariable=self.v_spec, width=12)
        self.e_spec.grid(row=4, column=1, sticky="we", padx=4, pady=(4, 0))
        self.cb_spec = ttk.Combobox(box, textvariable=self.v_spec_unit, values=SPEC_CHOICES,
                                    width=9, state="readonly")
        self.cb_spec.grid(row=4, column=2, pady=(4, 0))
        ttk.Label(box, text=tr("spez. Akt."), style="Muted.TLabel").grid(
            row=4, column=3, sticky="w", padx=(4, 0), pady=(4, 0))

        ttk.Label(box, text=tr("Molmasse")).grid(row=5, column=0, sticky="w", pady=(4, 0))
        self.v_molar = tk.StringVar()
        ttk.Entry(box, textvariable=self.v_molar, width=12).grid(
            row=5, column=1, sticky="we", padx=4, pady=(4, 0))
        self.v_molar_hint = tk.StringVar()
        ttk.Label(box, textvariable=self.v_molar_hint, style="Muted.TLabel", wraplength=260,
                  justify="left").grid(
            row=5, column=2, columnspan=2, sticky="w", padx=(4, 0), pady=(4, 0))

        ttk.Label(box, text=tr("Referenz")).grid(row=6, column=0, sticky="w", pady=(4, 0))
        self.v_reference = tk.StringVar()
        ttk.Entry(box, textvariable=self.v_reference, width=18).grid(
            row=6, column=1, columnspan=2, sticky="we", padx=4, pady=(4, 0))
        ttk.Button(box, text=tr("Jetzt"), width=6, command=lambda: self.v_reference.set(
            datetime.now().strftime(display_format()))).grid(row=6, column=3, sticky="w", pady=(4, 0))
        ttk.Label(box, text=tr("Datum/Uhrzeit, z. B. 10.11.2026 12:00 – leer: nur relative Zeiten"),
                  style="Muted.TLabel").grid(row=7, column=0, columnspan=4, sticky="w")

        # Töchter je Portion – nur für Nuklide mit hinterlegter Zerfallskette.
        ttk.Label(box, text=tr("Töchter")).grid(row=8, column=0, sticky="w", pady=(4, 0))
        self.v_daughters = tk.StringVar(value=daughter_choices()[0])
        self.cb_daughters = ttk.Combobox(box, textvariable=self.v_daughters,
                                         values=daughter_choices(), state="disabled", width=34)
        self.cb_daughters.grid(row=8, column=1, columnspan=3, sticky="we", padx=4, pady=(4, 0))
        self.cb_daughters.bind("<<ComboboxSelected>>", lambda _e: self.refresh_output())

        self.v_stock_info = tk.StringVar()
        self.l_stock_info = ttk.Label(box, textvariable=self.v_stock_info, wraplength=400,
                                      justify="left")
        self.l_stock_info.grid(row=9, column=0, columnspan=4, sticky="w", pady=(6, 0))

        # Jede Änderung aktualisiert die Vorschauzeile der Stammlösung.
        for var in (self.v_nuclide, self.v_amount, self.v_amount_unit, self.v_amount_per,
                    self.v_volume, self.v_volume_unit, self.v_carrier_free, self.v_spec,
                    self.v_spec_unit, self.v_reference, self.v_molar):
            var.trace_add("write", lambda *_: self._update_stock_info())
        self._toggle_carrier()

    def _toggle_carrier(self) -> None:
        """Aktiviert die Felder der spezifischen Aktivität nur bei geträgertem Material."""
        state = "disabled" if self.v_carrier_free.get() else "normal"
        self.e_spec.configure(state=state)
        self.cb_spec.configure(state="disabled" if self.v_carrier_free.get() else "readonly")

    def default_molar_mass(self) -> tuple[float | None, str]:
        """Molmasse aus NucDB für das gewählte Nuklid (trägerfrei bzw. geträgert)."""
        return self.db.molar_mass_for(self.v_nuclide.get(), self.v_carrier_free.get())

    def read_molar_mass(self) -> tuple[float | None, str]:
        """Molmasse für Massenangaben: eigene Eingabe oder Wert aus NucDB, mit Herkunft."""
        if self.v_molar.get().strip():
            return parse_molar_mass(self.v_molar.get()), tr("eigene Angabe")
        return self.default_molar_mass()

    def _update_stock_info(self) -> None:
        """Zeigt unter den Eingaben, wie die Stammlösung verstanden wurde."""
        if not hasattr(self, "v_molar_hint"):
            return                                   # Aufbau noch nicht fertig
        try:
            nuclide = self.db.get(self.v_nuclide.get())
            source = f" ({nuclide.source})" if nuclide.source else ""
            own = tr("  · eigener Eintrag") if nuclide.user else ""
            self.v_nuclide_info.set(
                f"T½ = {format_duration(nuclide.half_life_s, nuclide.unit, 6)}{source}   "
                f"λ = {nuclide.decay_constant:.4e} s⁻¹   {nuclide.note}{own}")
            has_chain = bool(nuclide.decays)
        except KeyError:
            self.v_nuclide_info.set(tr("Nuklid eintippen (z. B. P-32, 32p, Tc-99m), aus der Liste "
                                       "(↓) oder über „Auswählen …“ wählen."))
            has_chain = False
        value, origin = self.default_molar_mass()
        self.v_molar_hint.set(
            tr("leer = {value} ({origin})", value=format_molar_mass(value), origin=origin)
            if value else tr("g/mol, nur für Massenangaben"))
        self.cb_daughters.configure(state="readonly" if has_chain else "disabled")
        if not has_chain:
            self.v_daughters.set(daughter_choices()[0])
        try:
            stock = self.read_stock()
        except (UnitError, PlanError, KeyError) as exc:
            self.v_stock_info.set(f"⚠ {_message(exc)}")
            self.l_stock_info.configure(style="Warn.TLabel")
            return
        text = (tr("A₀ = {activity} = {activity2}   ·   n = {value} pmol{v}", activity=format_activity(stock.activity), activity2=format_activity(stock.activity, 'Ci*'), value=fmt_number(stock.amount_at(0) * 1e12), v='' if stock.carrier_free else tr(' (gesamt)')))
        if stock.molar_mass is not None:
            text += f"   ·   m = {format_mass(stock.mass_at(0))}"
        if stock.volume:
            text += f"\nc = {format_activity(stock.activity / (stock.volume * 1e3))}/mL"
        self.v_stock_info.set(text)
        self.l_stock_info.configure(style="TLabel")

    # --- Reiter "Entnahmeplan" -----------------------------------------

    def _build_plan_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text=tr("Entnahmeplan / Aufteilen"))
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)

        frame = ttk.Frame(tab)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        cols = ("zeit", "art", "wert", "label")
        self.tv_plan = ttk.Treeview(frame, columns=cols, show="headings", height=7,
                                    selectmode="extended")
        for col, text, width in (("zeit", tr("Zeitpunkt"), 130), ("art", tr("Art"), 110),
                                 ("wert", tr("Wert"), 90), ("label", tr("Bezeichnung"), 90)):
            self.tv_plan.heading(col, text=text)
            self.tv_plan.column(col, width=width, anchor="w")
        self.tv_plan.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tv_plan.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tv_plan.configure(yscrollcommand=sb.set)
        self.tv_plan.bind("<<TreeviewSelect>>", self._plan_row_selected)
        self.tv_plan.bind("<Delete>", lambda _e: self.plan_delete())

        # Eingabezeile für eine Entnahme
        edit = ttk.LabelFrame(tab, text=tr("Entnahme"), padding=6)
        edit.grid(row=1, column=0, sticky="we", pady=(6, 0))
        edit.columnconfigure(1, weight=1)
        self.v_row_time = tk.StringVar(value="0")
        self.v_row_kind = tk.StringVar(value=tr(KIND_SHARE))
        self.v_row_value = tk.StringVar(value="1")
        self.v_row_unit = tk.StringVar(value="kBq")
        self.v_row_label = tk.StringVar()
        ttk.Label(edit, text=tr("Zeitpunkt")).grid(row=0, column=0, sticky="w")
        ttk.Entry(edit, textvariable=self.v_row_time).grid(
            row=0, column=1, columnspan=3, sticky="we", padx=4)
        ttk.Label(edit, text=tr("Art")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        cb = ttk.Combobox(edit, textvariable=self.v_row_kind,
                          values=[tr(KIND_SHARE), tr(KIND_FIXED)],
                          state="readonly", width=16)
        cb.grid(row=1, column=1, sticky="w", padx=4, pady=(4, 0))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._toggle_row_kind())
        ttk.Entry(edit, textvariable=self.v_row_value, width=9).grid(row=1, column=2, pady=(4, 0))
        self.cb_row_unit = ttk.Combobox(edit, textvariable=self.v_row_unit, values=ACT_UNITS,
                                        state="readonly", width=6)
        self.cb_row_unit.grid(row=1, column=3, padx=(4, 0), pady=(4, 0))
        ttk.Label(edit, text=tr("Bezeichnung")).grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(edit, textvariable=self.v_row_label).grid(
            row=2, column=1, columnspan=3, sticky="we", padx=4, pady=(4, 0))
        btns = ttk.Frame(edit)
        btns.grid(row=3, column=0, columnspan=4, sticky="we", pady=(6, 0))
        ttk.Button(btns, text=tr("Hinzufügen"), command=self.plan_add).pack(side="left")
        ttk.Button(btns, text=tr("Auswahl ändern"), command=self.plan_update).pack(side="left", padx=4)
        ttk.Button(btns, text=tr("Auswahl löschen"), command=self.plan_delete).pack(side="left")
        ttk.Button(btns, text=tr("Alle löschen"), command=self.plan_clear).pack(side="right")

        # Serie
        series = ttk.LabelFrame(tab, text=tr("Serie hinzufügen (Art und Wert wie oben)"), padding=6)
        series.grid(row=2, column=0, sticky="we", pady=(6, 0))
        self.v_ser_start = tk.StringVar(value="0")
        self.v_ser_interval = tk.StringVar(value="7 d")
        self.v_ser_count = tk.StringVar(value="4")
        ttk.Label(series, text=tr("Start")).grid(row=0, column=0, sticky="w")
        ttk.Entry(series, textvariable=self.v_ser_start, width=16).grid(row=0, column=1, padx=4)
        ttk.Label(series, text=tr("Intervall")).grid(row=0, column=2, sticky="w")
        ttk.Entry(series, textvariable=self.v_ser_interval, width=7).grid(row=0, column=3, padx=4)
        ttk.Label(series, text=tr("Anzahl")).grid(row=0, column=4, sticky="w")
        ttk.Spinbox(series, textvariable=self.v_ser_count, from_=1, to=500, width=4).grid(
            row=0, column=5, padx=4)
        ttk.Button(series, text=tr("Hinzufügen"), command=self.plan_add_series).grid(row=0, column=6)

        # Reserve und Aktionen
        bottom = ttk.Frame(tab)
        bottom.grid(row=3, column=0, sticky="we", pady=(8, 0))
        self.v_reserve = tk.StringVar()
        self.v_reserve_unit = tk.StringVar(value="kBq")
        ttk.Label(bottom, text=tr("Reserve am Ende")).pack(side="left")
        ttk.Entry(bottom, textvariable=self.v_reserve, width=8).pack(side="left", padx=4)
        ttk.Combobox(bottom, textvariable=self.v_reserve_unit, values=ACT_UNITS, width=5,
                     state="readonly").pack(side="left")
        actions = ttk.Frame(tab)
        actions.grid(row=4, column=0, sticky="we", pady=(8, 0))
        ttk.Button(actions, text=tr("▶  Plan berechnen"), command=self.compute_plan).pack(
            side="left", ipadx=6, ipady=2)
        ttk.Button(actions, text=tr("Benötigte Ausgangsaktivität"), command=self.compute_required).pack(
            side="left", padx=6, ipady=2)
        self._toggle_row_kind()

    def _toggle_row_kind(self) -> None:
        """Bei Anteilen ist der Wert ein Gewicht – die Einheit wird dann ausgegraut."""
        share = kind_key(self.v_row_kind.get()) == KIND_SHARE
        self.cb_row_unit.configure(state="disabled" if share else "readonly")

    # --- Reiter "Reichweite" -------------------------------------------

    def _build_runs_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text=tr("Reichweite"))
        tab.columnconfigure(1, weight=1)
        ttk.Label(tab, text=tr("Für wie viele regelmäßige Durchläufe (z. B. Praktikumstermine)\nreicht der "
                               "Vorrat?"), justify="left").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))

        self.v_run_value = tk.StringVar(value="100")
        self.v_run_unit = tk.StringVar(value="kBq")
        self.v_run_start = tk.StringVar(value="0")
        self.v_run_interval = tk.StringVar(value="7 d")
        self.v_run_max = tk.StringVar()
        self.v_run_reserve = tk.StringVar()
        self.v_run_reserve_unit = tk.StringVar(value="kBq")

        def row(r, label, var, hint=None, unit_var=None):
            ttk.Label(tab, text=label).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(tab, textvariable=var, width=18).grid(row=r, column=1, sticky="we", padx=4)
            if unit_var is not None:
                ttk.Combobox(tab, textvariable=unit_var, values=ACT_UNITS, width=6,
                             state="readonly").grid(row=r, column=2, sticky="w")
            elif hint:
                ttk.Label(tab, text=hint, style="Muted.TLabel").grid(row=r, column=2, sticky="w")

        row(1, tr("Bedarf je Durchlauf"), self.v_run_value, unit_var=self.v_run_unit)
        ttk.Label(tab, text=tr("mehrere Werte mit Semikolon: 100; 50 → abwechselnd"),
                  style="Muted.TLabel").grid(row=2, column=1, columnspan=2, sticky="w", padx=4)
        row(3, tr("Erster Durchlauf"), self.v_run_start, hint=tr("Zeitspanne oder Datum"))
        row(4, "Intervall", self.v_run_interval, hint="z. B. 7 d, 12 h")
        row(5, tr("Höchstens"), self.v_run_max, hint=tr("Durchläufe (optional)"))
        row(6, tr("Reserve am Ende"), self.v_run_reserve, unit_var=self.v_run_reserve_unit)
        ttk.Button(tab, text=tr("▶  Reichweite berechnen"), command=self.compute_runs).grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(12, 0), ipadx=6, ipady=2)
        ttk.Button(tab, text=tr("Ergebnis in Entnahmeplan übernehmen"),
                   command=self.runs_to_plan).grid(row=8, column=0, columnspan=3, sticky="w",
                                                   pady=(6, 0))

    # --- Reiter "Zerfall" ----------------------------------------------

    def _build_decay_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text=tr("Zerfall"))
        tab.columnconfigure(1, weight=1)
        self.v_dec_time = tk.StringVar(value="14 d")
        self.v_dec_target = tk.StringVar(value="1")
        self.v_dec_target_unit = tk.StringVar(value="MBq")
        self.v_dec_result = tk.StringVar()

        ttk.Label(tab, text=tr("Aktivität am Zeitpunkt")).grid(row=0, column=0, sticky="w")
        ttk.Entry(tab, textvariable=self.v_dec_time, width=18).grid(row=0, column=1, sticky="we", padx=4)
        ttk.Button(tab, text=tr("Berechnen"), command=self.compute_decay_at).grid(row=0, column=2, columnspan=2)
        ttk.Label(tab, text=tr("Zeitspanne (14 d) oder Datum"), style="Muted.TLabel").grid(
            row=1, column=1, columnspan=3, sticky="w", padx=4)

        ttk.Label(tab, text=tr("Zeitpunkt, an dem noch")).grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(tab, textvariable=self.v_dec_target, width=10).grid(
            row=2, column=1, sticky="we", padx=4, pady=(10, 0))
        ttk.Combobox(tab, textvariable=self.v_dec_target_unit, values=ACT_UNITS, width=6,
                     state="readonly").grid(row=2, column=2, pady=(10, 0))
        ttk.Button(tab, text=tr("Berechnen"), command=self.compute_decay_until).grid(
            row=2, column=3, padx=(4, 0), pady=(10, 0))
        ttk.Label(tab, text=tr("vorhanden sind"), style="Muted.TLabel").grid(
            row=3, column=1, columnspan=3, sticky="w", padx=4)

        ttk.Label(tab, textvariable=self.v_dec_result, wraplength=400, justify="left",
                  font=("TkDefaultFont", 10, "bold")).grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(14, 0))
        ttk.Button(tab, text=tr("Zerfallskurve zeichnen"), command=self.plot_decay_only).grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(14, 0))

    # --- Ergebnisbereich -------------------------------------------------

    def _build_results(self, parent) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        self.txt_summary = tk.Text(parent, height=12, wrap="word", relief="flat",
                                   padx=8, pady=6, font=("TkFixedFont", 9))
        self.txt_summary.grid(row=0, column=0, sticky="we", padx=(8, 0))
        self.txt_summary.configure(state="disabled")

        bar = ttk.Frame(parent)
        bar.grid(row=1, column=0, sticky="we", padx=(8, 0), pady=6)
        self.v_unit = tk.StringVar(value="Bq*")
        self.v_log = tk.BooleanVar(value=False)
        self.v_annotate = tk.BooleanVar(value=True)
        ttk.Label(bar, text=tr("Einheit")).pack(side="left")
        cb = ttk.Combobox(bar, textvariable=self.v_unit, values=DISPLAY_UNITS, width=6,
                          state="readonly")
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_output())
        ttk.Label(bar, text=tr("(* = automatisch)"), style="Muted.TLabel").pack(side="left")
        ttk.Checkbutton(bar, text=tr("log. Achse"), variable=self.v_log,
                        command=self.refresh_output).pack(side="left", padx=(14, 0))
        ttk.Checkbutton(bar, text=tr("Werte beschriften"), variable=self.v_annotate,
                        command=self.refresh_output).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text=tr("CSV exportieren …"), command=self.export_csv).pack(side="right")
        ttk.Button(bar, text=tr("Diagramm speichern …"), command=self.save_plot).pack(
            side="right", padx=4)

        self.out_tabs = ttk.Notebook(parent)
        self.out_tabs.grid(row=2, column=0, sticky="nsew", padx=(8, 0))

        plot_tab = ttk.Frame(self.out_tabs)
        self.out_tabs.add(plot_tab, text=tr("Diagramm"))
        self.figure = Figure(figsize=(8, 5), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_tab)
        toolbar = NavigationToolbar2Tk(self.canvas, plot_tab, pack_toolbar=False)
        toolbar.update()
        toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        table_tab = ttk.Frame(self.out_tabs)
        self.out_tabs.add(table_tab, text=tr("Tabelle"))
        table_tab.columnconfigure(0, weight=1)
        table_tab.rowconfigure(0, weight=1)
        headers = table_headers()
        self.tv_result = ttk.Treeview(table_tab, columns=headers, show="headings")
        widths = (40, 130, 80, 95, 105, 105, 70, 85, 95, 90, 110, 110)
        label_column = headers[-1]
        for head, width in zip(headers, widths):
            self.tv_result.heading(head, text=head)
            self.tv_result.column(head, width=width, anchor="e" if head != label_column else "w",
                                  stretch=head == label_column)
        self.tv_result.grid(row=0, column=0, sticky="nsew")
        sby = ttk.Scrollbar(table_tab, orient="vertical", command=self.tv_result.yview)
        sby.grid(row=0, column=1, sticky="ns")
        sbx = ttk.Scrollbar(table_tab, orient="horizontal", command=self.tv_result.xview)
        sbx.grid(row=1, column=0, sticky="we")
        self.tv_result.configure(yscrollcommand=sby.set, xscrollcommand=sbx.set)

        # Reiter "Töchter": Spalten hängen von der Kette ab und werden je
        # Ergebnis neu angelegt.
        self.daughter_tab = ttk.Frame(self.out_tabs)
        self.out_tabs.add(self.daughter_tab, text=tr("Töchter"))
        self.daughter_tab.columnconfigure(0, weight=1)
        self.daughter_tab.rowconfigure(1, weight=1)
        self.v_daughter_info = tk.StringVar(
            value=tr("Für Nuklide mit Zerfallskette unter „Stammlösung → Töchter“ einschalten."))
        ttk.Label(self.daughter_tab, textvariable=self.v_daughter_info, justify="left",
                  wraplength=760, padding=(6, 6)).grid(row=0, column=0, columnspan=2, sticky="we")
        self.tv_daughters = ttk.Treeview(self.daughter_tab, show="headings")
        self.tv_daughters.grid(row=1, column=0, sticky="nsew")
        dy = ttk.Scrollbar(self.daughter_tab, orient="vertical", command=self.tv_daughters.yview)
        dy.grid(row=1, column=1, sticky="ns")
        dx = ttk.Scrollbar(self.daughter_tab, orient="horizontal", command=self.tv_daughters.xview)
        dx.grid(row=2, column=0, sticky="we")
        self.tv_daughters.configure(yscrollcommand=dy.set, xscrollcommand=dx.set)

    def _load_example(self) -> None:
        """Füllt die Felder beim Start mit einem kleinen Beispiel (P-32, 4 Wochen)."""
        self.v_nuclide.set("P-32")
        self.cb_nuclide.commit()
        self.v_amount.set("37")
        self.v_volume.set("100")
        self.v_reference.set(datetime.now().strftime(display_format()))
        for k in range(4):
            self.plan_rows.append({"time": "0" if k == 0 else f"{7 * k} d", "kind": KIND_SHARE,
                                   "value": "1", "unit": "", "label": ""})
        self._refresh_plan_view()

    # ------------------------------------------------------------------
    # Eingaben lesen
    # ------------------------------------------------------------------

    def read_reference(self) -> datetime | None:
        """Liest den Referenzzeitpunkt (``None``, wenn das Feld leer ist)."""
        text = self.v_reference.get().strip()
        return parse_datetime(text) if text else None

    def read_stock(self) -> Stock:
        """Baut die Stammlösung aus den Eingabefeldern.

        Raises:
            UnitError, PlanError, KeyError: bei fehlenden oder ungültigen Eingaben.
        """
        nuclide = self.db.get(self.nuclide_picker.require())
        if not self.v_amount.get().strip():
            raise UnitError(tr("Bitte die Menge der Stammlösung angeben."))
        molar_mass, _origin = self.read_molar_mass()
        unit = self.v_amount_unit.get()
        per = self.v_amount_per.get()
        if per != tr(PER_CHOICES[0]):
            unit += "/" + per.split()[1]
        quantity = parse_quantity(f"{self.v_amount.get()} {unit}")
        volume = None
        if self.v_volume.get().strip():
            volume = parse_volume(f"{self.v_volume.get()} {self.v_volume_unit.get()}")
        spec = None
        if not self.v_carrier_free.get():
            if not self.v_spec.get().strip():
                raise UnitError(tr("Bei geträgertem Material bitte die spezifische Aktivität angeben."))
            spec = parse_specific_activity(f"{self.v_spec.get()} {self.v_spec_unit.get()}",
                                           molar_mass)
        return Stock.from_quantity(nuclide, quantity, volume, spec, self.read_reference(),
                                   molar_mass)

    @staticmethod
    def _read_activity(value: str, unit: str) -> float:
        """Liest ein Aktivitätsfeld samt Einheiten-Auswahl; leer bedeutet 0."""
        return parse_activity(f"{value} {unit}") if value.strip() else 0.0

    def read_requests(self, reference: datetime | None) -> list[Request]:
        """Wandelt die Zeilen des Entnahmeplans in Entnahmewünsche um."""
        if not self.plan_rows:
            raise UnitError(tr("Der Entnahmeplan ist leer – bitte Entnahmen hinzufügen."))
        requests = []
        for row in self.plan_rows:
            t = parse_timepoint(row["time"], reference)
            if row["kind"] == KIND_FIXED:
                requests.append(Request.fixed(
                    t, parse_activity(f"{row['value']} {row['unit']}"), row["label"]))
            else:
                requests.append(Request.share(t, parse_number(row["value"]), row["label"]))
        return requests

    # ------------------------------------------------------------------
    # Entnahmeplan bearbeiten
    # ------------------------------------------------------------------

    def _row_from_inputs(self, time_text: str | None = None) -> dict:
        """Liest die Eingabezeile "Entnahme" und prüft sie sofort auf Lesbarkeit."""
        kind = kind_key(self.v_row_kind.get())
        row = {
            "time": (time_text if time_text is not None else self.v_row_time.get()).strip(),
            "kind": kind,
            "value": self.v_row_value.get().strip() or "1",
            "unit": self.v_row_unit.get() if kind == KIND_FIXED else "",
            "label": self.v_row_label.get().strip(),
        }
        parse_timepoint(row["time"], self.read_reference())
        if kind == KIND_FIXED:
            parse_activity(f"{row['value']} {row['unit']}")
        elif not parse_number(row["value"]) > 0:
            raise UnitError(tr("Das Gewicht muss größer als null sein."))
        return row

    def _refresh_plan_view(self) -> None:
        """Zeigt ``self.plan_rows`` in der Plan-Tabelle an."""
        self.tv_plan.delete(*self.tv_plan.get_children())
        for i, row in enumerate(self.plan_rows):
            value = f"{row['value']} {row['unit']}" if row["kind"] == KIND_FIXED \
                else tr("Gewicht {row}", row=row['value'])
            art = tr("fest") if row["kind"] == KIND_FIXED else tr("Anteil")
            self.tv_plan.insert("", "end", iid=str(i), values=(row["time"], art, value, row["label"]))

    def _plan_row_selected(self, _event=None) -> None:
        """Übernimmt die angeklickte Zeile in die Eingabefelder."""
        selection = self.tv_plan.selection()
        if len(selection) != 1:
            return
        row = self.plan_rows[int(selection[0])]
        self.v_row_time.set(row["time"])
        self.v_row_kind.set(tr(row["kind"]))
        self.v_row_value.set(row["value"])
        if row["unit"]:
            self.v_row_unit.set(row["unit"])
        self.v_row_label.set(row["label"])
        self._toggle_row_kind()

    def plan_add(self) -> None:
        """Fügt die Eingabezeile als neue Entnahme hinzu."""
        try:
            self.plan_rows.append(self._row_from_inputs())
        except (UnitError, PlanError) as exc:
            return self.error(exc)
        self._refresh_plan_view()
        self.set_status(tr("Entnahme hinzugefügt."))

    def plan_update(self) -> None:
        """Ersetzt die ausgewählte(n) Zeile(n) durch die Eingabezeile."""
        selection = self.tv_plan.selection()
        if not selection:
            return self.error(tr("Bitte zuerst eine Zeile im Plan auswählen."))
        try:
            for iid in selection:
                # Bei Mehrfachauswahl behält jede Zeile ihren eigenen Zeitpunkt.
                keep_time = self.plan_rows[int(iid)]["time"] if len(selection) > 1 else None
                self.plan_rows[int(iid)] = self._row_from_inputs(keep_time)
        except (UnitError, PlanError) as exc:
            return self.error(exc)
        self._refresh_plan_view()

    def plan_delete(self) -> None:
        """Löscht die ausgewählten Zeilen."""
        for iid in sorted(self.tv_plan.selection(), key=int, reverse=True):
            del self.plan_rows[int(iid)]
        self._refresh_plan_view()

    def plan_clear(self) -> None:
        """Leert den Entnahmeplan."""
        self.plan_rows.clear()
        self._refresh_plan_view()

    def plan_add_series(self) -> None:
        """Erzeugt regelmäßige Zeitpunkte und hängt sie an den Plan an."""
        try:
            reference = self.read_reference()
            start = parse_timepoint(self.v_ser_start.get(), reference)
            count = int(parse_number(self.v_ser_count.get()))
            interval = parse_duration(self.v_ser_interval.get()) if count > 1 else 0.0
            times = regular_times(start, interval, count)
            rows = []
            for t in times:
                # Mit Referenzdatum als Datum speichern, sonst als Zeitspanne.
                text = format_timepoint(t, reference) if reference else (
                    "0" if t == 0 else f"{fmt_number(t / 86400.0, 8).replace(',', '.')} d")
                rows.append(self._row_from_inputs(text))
        except (UnitError, PlanError, ValueError) as exc:
            return self.error(exc)
        self.plan_rows.extend(rows)
        self._refresh_plan_view()
        self.set_status(tr("{len} Entnahmen hinzugefügt.", len=len(rows)))

    # ------------------------------------------------------------------
    # Berechnungen
    # ------------------------------------------------------------------

    def compute_plan(self) -> None:
        """Berechnet den Entnahmeplan (feste Entnahmen + Anteile)."""
        try:
            stock = self.read_stock()
            requests = self.read_requests(stock.reference)
            reserve = self._read_activity(self.v_reserve.get(), self.v_reserve_unit.get())
            result = solve_plan(stock, requests, reserve)
        except (UnitError, PlanError, KeyError) as exc:
            return self.error(exc)
        self.show_result(result)

    def compute_required(self) -> None:
        """Rechnet rückwärts: Welche Aktivität wird zum Referenzzeitpunkt gebraucht?"""
        try:
            nuclide = self.db.get(self.nuclide_picker.require())
            reference = self.read_reference()
            requests = self.read_requests(reference)
            reserve = self._read_activity(self.v_reserve.get(), self.v_reserve_unit.get())
            need = required_activity(nuclide, requests, reserve)
            molar_mass = self.db.molar_mass_for(nuclide.name, True)[0]
            result = solve_plan(Stock(nuclide, need, reference=reference, molar_mass=molar_mass),
                                requests, reserve)
        except (UnitError, PlanError, KeyError) as exc:
            return self.error(exc)
        when = f" ({format_timepoint(0, reference)})" if reference else ""
        headline = (tr("BENÖTIGTE AUSGANGSAKTIVITÄT zum Referenzzeitpunkt{when}: {activity} = "
                       "{activity2}\n(Die Mengenangabe der Stammlösung wurde für diese Rechnung "
                       "ignoriert.)", when=when, activity=format_activity(need, self.v_unit.get()), activity2=format_activity(need, 'Ci*')))
        self.show_result(result, headline)

    def compute_runs(self) -> None:
        """Berechnet die Reichweite bei regelmäßigem Bedarf."""
        try:
            stock = self.read_stock()
            unit = self.v_run_unit.get()
            demands = [parse_activity(f"{part} {unit}")
                       for part in self.v_run_value.get().split(";") if part.strip()]
            if not demands:
                raise UnitError(tr("Bitte den Bedarf je Durchlauf angeben."))
            limit = int(parse_number(self.v_run_max.get())) if self.v_run_max.get().strip() else None
            result = max_runs(
                stock, demands,
                start=parse_timepoint(self.v_run_start.get(), stock.reference),
                interval=parse_duration(self.v_run_interval.get()),
                reserve=self._read_activity(self.v_run_reserve.get(), self.v_run_reserve_unit.get()),
                limit=limit,
            )
        except (UnitError, PlanError, KeyError) as exc:
            return self.error(exc)
        n = result.n_served
        text = (tr("REICHWEITE: Der Vorrat reicht für 1 Durchlauf.") if n == 1 else
                tr("REICHWEITE: Der Vorrat reicht für {n} Durchläufe.", n=n))
        self.show_result(result, text)

    def runs_to_plan(self) -> None:
        """Übernimmt das letzte Ergebnis als feste Entnahmen in den Entnahmeplan."""
        if self.result is None or not self.result.withdrawals:
            return self.error(tr("Es gibt noch kein Ergebnis zum Übernehmen."))
        reference = self.result.stock.reference
        self.plan_rows = []
        for w in self.result.withdrawals:
            text = format_timepoint(w.time, reference) if reference else (
                "0" if w.time == 0 else f"{fmt_number(w.time / 86400.0, 8).replace(',', '.')} d")
            self.plan_rows.append({
                "time": text, "kind": KIND_FIXED,
                "value": fmt_number(w.activity / 1e3, 6), "unit": "kBq", "label": w.label,
            })
        self._refresh_plan_view()
        self.tabs.select(0)
        self.set_status(tr("Ergebnis in den Entnahmeplan übernommen – dort frei anpassbar."))

    def compute_decay_at(self) -> None:
        """Zerfallsrechner: Aktivität zu einem Zeitpunkt."""
        try:
            stock = self.read_stock()
            t = parse_timepoint(self.v_dec_time.get(), stock.reference)
            a = stock.activity_at(t)
        except (UnitError, PlanError, KeyError, OverflowError) as exc:
            return self.error(exc)
        self.v_dec_result.set(
            tr("Aktivität am {timepoint}:\n{activity} = {activity2}\n({value} % von A₀, "
               "{value2} Halbwertszeiten)", timepoint=format_timepoint(t, stock.reference), activity=format_activity(a, self.v_unit.get()), activity2=format_activity(a, 'Ci*'), value=fmt_number(100 * a / stock.activity), value2=fmt_number(t / stock.nuclide.half_life_s)))

    def compute_decay_until(self) -> None:
        """Zerfallsrechner: Zeitpunkt, zu dem eine Zielaktivität erreicht ist."""
        try:
            stock = self.read_stock()
            target = parse_activity(f"{self.v_dec_target.get()} {self.v_dec_target_unit.get()}")
            t = time_to_activity(stock.activity, target, stock.lam)
        except (UnitError, PlanError, KeyError) as exc:
            return self.error(exc)
        when = tr("\nam {timepoint}", timepoint=format_timepoint(t, stock.reference)) \
            if stock.reference else ""
        values = dict(activity=format_activity(target), duration=format_duration(abs(t)),
                      when=when, value=fmt_number(t / stock.nuclide.half_life_s))
        if t >= 0:
            text = tr("{activity} sind {duration} nach dem Referenzzeitpunkt vorhanden{when}\n"
                      "({value} Halbwertszeiten)", **values)
        else:
            text = tr("{activity} waren {duration} vor dem Referenzzeitpunkt vorhanden{when}\n"
                      "({value} Halbwertszeiten)", **values)
        self.v_dec_result.set(text)

    def plot_decay_only(self) -> None:
        """Zeichnet die reine Zerfallskurve der Stammlösung."""
        try:
            stock = self.read_stock()
        except (UnitError, PlanError, KeyError) as exc:
            return self.error(exc)
        self.show_result(PlanResult(stock, ()), tr("ZERFALLSKURVE ohne Entnahmen"))

    # ------------------------------------------------------------------
    # Ausgabe
    # ------------------------------------------------------------------

    def show_result(self, result: PlanResult, headline: str | None = None) -> None:
        """Merkt sich ein Ergebnis und stellt es dar."""
        self.result = result
        self.headline = headline
        self.refresh_output()
        if result.feasible:
            self.set_status(tr("Berechnung abgeschlossen."))
        else:
            self.set_status(tr("Achtung: Der Vorrat reicht nicht für alle Entnahmen."), warn=True)

    def refresh_output(self) -> None:
        """Zeichnet Zusammenfassung, Tabelle und Diagramm für das aktuelle Ergebnis neu."""
        result = self.result
        if result is None:
            return
        unit = self.v_unit.get()

        self.txt_summary.configure(state="normal")
        self.txt_summary.delete("1.0", "end")
        if getattr(self, "headline", None):
            self.txt_summary.insert("end", self.headline + "\n\n")
        note = ""
        if result.stock.molar_mass is not None:
            try:
                note = self.read_molar_mass()[1]
            except UnitError:
                note = ""
        self.txt_summary.insert("end", "\n".join(stock_lines(result.stock, unit, note)) + "\n")
        if result.withdrawals:
            self.txt_summary.insert("end", "\n")
            for line in summary_lines(result, unit):
                warn = tr("ACHTUNG") in line
                self.txt_summary.insert("end", line + "\n", "warn" if warn else "")
        self.txt_summary.configure(state="disabled")

        self.tv_result.delete(*self.tv_result.get_children())
        for row, w in zip(table_rows(result, unit), result.withdrawals):
            self.tv_result.insert("", "end", values=row, tags=() if w.ok else ("failed",))

        self._refresh_daughters(result, unit)

        try:
            self.draw(self.figure)
        except (PlanError, ValueError) as exc:
            return self.error(exc)
        self.canvas.draw_idle()

    def draw(self, figure) -> None:
        """Zeichnet das Diagramm des aktuellen Ergebnisses in ``figure``."""
        plot_plan(self.result, fig=figure, unit=self.v_unit.get(), log=self.v_log.get(),
                  annotate=self.v_annotate.get())

    def _refresh_daughters(self, result: PlanResult, unit: str) -> None:
        """Füllt den Reiter „Töchter“ (Aktivitäten aller Glieder je Portion)."""
        self.tv_daughters.delete(*self.tv_daughters.get_children())
        self.tv_daughters.configure(columns=())
        state = daughter_state(self.v_daughters.get())
        if state is None or not result.withdrawals:
            self.v_daughter_info.set(tr("Für Nuklide mit Zerfallskette unter „Stammlösung → Töchter“ einschalten."))
            return
        try:
            chain = DecayChain(self.db, result.stock.nuclide.name)
            data = portion_daughters(result, chain, state)
        except ChainError as exc:
            self.v_daughter_info.set(f"⚠ {exc}")
            return
        headers, rows = portion_daughter_table(data, result.stock.reference, unit)
        self.tv_daughters.configure(columns=headers)
        for head in headers:
            self.tv_daughters.heading(head, text=head)
            self.tv_daughters.column(head, width=130 if head == tr("Zeitpunkt") else 92,
                                     anchor="e", stretch=False)
        for row in rows:
            self.tv_daughters.insert("", "end", values=row,
                                     tags=("rest",) if row[0] == tr("Rest") else ())
        info = (tr("Aktivitäten in jeder Portion zum Entnahmezeitpunkt; „Rest“ = Vorrat nach der "
                   "letzten Entnahme.\nAnnahmen: ") + " ".join(data.assumptions))
        if data.hidden:
            info += tr("\nNicht gezeigt (Aktivität < 10⁻⁶ der Mutter): {v}", v=', '.join(data.hidden))
        if chain.notes:
            info += "\n" + " ".join(chain.notes)
        self.v_daughter_info.set(info)

    def export_csv(self) -> None:
        """Speichert die Ergebnistabelle als CSV-Datei."""
        if self.result is None or not self.result.withdrawals:
            return self.error(tr("Es gibt noch keine Ergebnistabelle zum Exportieren."))
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV-Datei", "*.csv")],
            initialfile=f"plan_{self.result.stock.nuclide.name}.csv")
        if not path:
            return
        unit = self.v_unit.get()
        try:
            write_csv(self.result, path, unit if unit in ACTIVITY_UNITS else "Bq")
        except OSError as exc:
            return self.error(exc)
        self.set_status(tr("CSV gespeichert: {path}", path=path))

    def save_plot(self) -> None:
        """Speichert das Diagramm als PNG, PDF oder SVG."""
        if self.result is None:
            return self.error(tr("Es gibt noch kein Diagramm zum Speichern."))
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG-Bild", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")],
            initialfile=f"plan_{self.result.stock.nuclide.name}.png")
        if not path:
            return
        try:
            # Gespeichert wird immer hell (druckfreundlich), auch im Dunkelmodus.
            with light_colors():
                figure = Figure(figsize=self.figure.get_size_inches(), dpi=100)
                self.draw(figure)
            figure.savefig(path, dpi=200)
        except (OSError, ValueError, PlanError) as exc:
            return self.error(exc)
        self.set_status(tr("Diagramm gespeichert: {path}", path=path))

    def set_status(self, text: str, warn: bool = False) -> None:
        """Schreibt in die Statuszeile am unteren Fensterrand."""
        self.status.set(text)
        self.status_label.configure(style="StatusWarn.TLabel" if warn else "Status.TLabel")

    def apply_theme(self, mode: str, save: bool = True) -> None:
        """Wechselt das Farbschema (Hell/Dunkel/System) ohne Neustart.

        Args:
            mode: ``light``, ``dark`` oder ``system``.
            save: Wahl in den Einstellungen speichern.
        """
        self.theme_mode = mode
        palette = theme.apply(self, mode)
        self.txt_summary.tag_configure("warn", foreground=palette.warn)
        self.tv_result.tag_configure("failed", foreground=palette.warn)
        self.tv_daughters.tag_configure("rest", foreground=palette.muted)
        self.chain_panel.apply_theme()
        if self.result is not None:
            self.refresh_output()
        else:
            self.canvas.draw_idle()
        if save:
            try:
                theme.save_mode(mode)
            except OSError:
                pass                  # nicht speicherbar: gilt dann nur für diese Sitzung

    def error(self, exc) -> None:
        """Meldet einen Eingabe- oder Rechenfehler an den Benutzer."""
        text = _message(exc)
        self.set_status(text, warn=True)
        if not self.quiet:
            messagebox.showerror(tr("Eingabe prüfen"), text, parent=self)

    def _set_window_icon(self) -> None:
        """Setzt das Programm-Icon für Fenster und Taskleiste (fehlt es, egal)."""
        from pathlib import Path
        icon = Path(__file__).with_name("resources") / "icon.png"
        try:
            self._icon = tk.PhotoImage(file=str(icon))     # Referenz halten
            self.iconphoto(True, self._icon)
        except (tk.TclError, OSError):
            pass

    def switch_language(self, lang: str) -> None:
        """Wechselt die Sprache: speichert sie und baut das Fenster neu auf.

        Eingaben und Ergebnisse gehen dabei verloren; deshalb wird vorher
        gefragt, falls schon etwas berechnet wurde.
        """
        old = get_language()
        if lang == old:
            return
        set_language(lang)            # Rückfrage schon in der neuen Sprache
        if self.result is not None and not self.quiet and not messagebox.askokcancel(
                "Sprache / Language",
                tr("Das Fenster wird in der neuen Sprache neu aufgebaut; Eingaben und Ergebnisse "
                   "gehen dabei verloren. Fortfahren?"), parent=self):
            set_language(old)
            self.v_language.set(old)
            return
        try:
            save_language(lang)
        except OSError:
            pass                      # nicht speicherbar: gilt dann nur für diese Sitzung
        self.restart_language = lang
        self.destroy()

    def show_help(self) -> None:
        """Zeigt die Kurzanleitung in einem eigenen Fenster (F1)."""
        existing = getattr(self, "_help_window", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return
        win = self._help_window = tk.Toplevel(self)
        win.title(tr("Kurzanleitung"))
        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, width=80, height=40, wrap="word", padx=12, pady=10,
                       relief="flat")
        sb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.insert("1.0", HELP_TEXTS.get(get_language(), HELP_TEXT_EN))
        text.configure(state="disabled")
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(win, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text=tr("Dokumentation"), command=self.open_documentation).pack(
            side="left")
        ttk.Button(bar, text=tr("Schließen"), command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())
        theme.recolor(win)

    def open_documentation(self) -> None:
        """Öffnet die ausführliche HTML-Dokumentation im Browser (sonst die Online-Fassung)."""
        import webbrowser
        from .docs import local_documentation
        index = local_documentation()
        target = index.as_uri() if index is not None else DOCS_URL
        try:
            webbrowser.open(target)
        except webbrowser.Error as exc:
            return self.error(exc)
        self.set_status(tr("Dokumentation geöffnet: {target}", target=target))

    # ------------------------------------------------------------------
    # Nukliddatenbank
    # ------------------------------------------------------------------

    def open_db_dialog(self) -> None:
        """Öffnet den Dialog zum Pflegen der Nukliddatenbank."""
        NuclideDialog(self)

    def nuclides_changed(self) -> None:
        """Nach Änderungen an der Datenbank: Listen und Anzeigen auffrischen."""
        self.cb_nuclide.refresh()
        self._update_stock_info()
        self.chain_panel.reload_nuclides()

    def choose_database(self, automatic: bool = False) -> None:
        """Einstellung „Nukliddatenbank“: Ordner wählen bzw. automatisch finden.

        Das Fenster wird danach mit der neuen Datenbank neu aufgebaut.
        """
        if automatic:
            path = None
        else:
            path = filedialog.askdirectory(
                parent=self, title=tr("Ordner der Nukliddatenbank (mit manifest.json)"),
                initialdir=str(self.db.path))
            if not path:
                return
            try:
                open_nucdb(path, overlay=False)
            except NuclideDBError as exc:
                return self.error(exc)
        try:
            set_database_path(path)
        except OSError as exc:
            return self.error(exc)
        self.restart_requested = True
        self.destroy()

    def show_about(self) -> None:
        """„Über …“: Version, geladene Nukliddatenbank und Quellennennung."""
        text = (tr("Aktivitäts-Planer {version}\n\nAufteilen radioaktiver Aktivität auf "
                   "Portionen und Zeitpunkte.\nRechenergebnisse ersetzen keine Messung!",
                   version=__version__)
                + "\n\n" + "\n".join(self.db.describe())
                + "\n" + tr("Atomgewichte: CIAAW (IUPAC).")
                + "\n\n" + tr("Lizenz: GPL-3.0-or-later") + "\n" + PROJECT_URL)
        messagebox.showinfo(tr("Über"), text, parent=self)


def _message(exc) -> str:
    """Lesbarer Text einer Ausnahme (``KeyError`` setzt sonst Anführungszeichen)."""
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc)


def main(lang: str | None = None) -> None:
    """Startet die grafische Oberfläche.

    Args:
        lang: Sprache (``"de"``/``"en"``); ohne Angabe die gespeicherte
            Einstellung bzw. die Systemsprache.

    Ein Sprachwechsel oder die Wahl einer anderen Nukliddatenbank im Menü
    baut das Fenster neu auf.
    """
    if lang is not None or not hasattr(main, "_started"):
        set_language(lang)
    main._started = True
    while True:
        try:
            app = App()
        except NuclideDBError as exc:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(tr("Nukliddatenbank"), str(exc))
            root.destroy()
            return
        app.mainloop()
        if app.restart_language:
            set_language(app.restart_language)
        elif not app.restart_requested:
            break


if __name__ == "__main__":
    main()
