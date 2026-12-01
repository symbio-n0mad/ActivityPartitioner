"""Oberflächen-Seite „Zerfallsketten / Gleichgewicht“.

Die Seite ist ein eigenständiger Bereich des Hauptfensters
(:class:`activity_partitioning.gui.App`) mit zwei Aufgaben:

* **Vorwärts** – aus der Menge der Mutter zum Zeitpunkt 0 alle Töchter zu
  beliebigen Zeitpunkten berechnen;
* **Rückwärts** – aus Messwerten auf die anderen Glieder und, wo möglich, auf
  die seit der Abtrennung vergangene Zeit schließen.

Beide Rechnungen gelten nur unter Annahmen (geschlossenes System, definierter
Anfangszustand).  Die Oberfläche fragt sie deshalb ausdrücklich per Häkchen
ab und rechnet erst, wenn sie bestätigt sind; im Ergebnis stehen sie erneut.
"""

from __future__ import annotations

from .i18n import N_, tr

import textwrap
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from .chain_report import (
    assumption_lines, chain_lines, forward_mass_rows, forward_tables, inverse_lines,
    molar_mass_lines, write_forward_csv,
)
from .chains import (
    INITIAL_STATES, ChainError, closed_system_text, initial_state_text,
    DecayChain, age_from_initial, age_from_ratio, build_initial, members_in_equilibrium,
    parse_separated, separated_assumption,
)
from . import theme
from .cli_chains import parse_molar_masses
from .gui_widgets import NuclidePicker
from .nuclides import canonical_name
from .plotting import (
    auto_time_end, chain_styles, default_plot_members, light_colors, plot_chain, plot_inverse,
)
from .report import format_table
from .schedule import format_timepoint, parse_datetime, parse_timepoint
from .units import ACTIVITY_UNITS, UnitError, parse_number, unit_label

ACT_UNITS = ["Bq", "kBq", "MBq", "GBq", "µCi", "mCi", "Ci", "dpm"]
AMOUNT_UNITS = ACT_UNITS + ["Teilchen", "fmol", "pmol", "nmol", "µmol", "mmol", "mol",
                            "pg", "ng", "µg", "mg", "g", "kg"]


def amount_choices() -> list[str]:
    """Einheiten für Mengenangaben in der aktuellen Sprache (``Teilchen`` = ``particles``)."""
    return [unit_label(u) for u in AMOUNT_UNITS]


DISPLAY_UNITS = ["Bq*", "Ci*", "Bq", "kBq", "MBq", "GBq", "µCi", "mCi", "Ci"]

#: Hinweis zur Eingabe abgetrennter Glieder.
SEPARATED_HINT = N_("z. B.  Th   ·   Th-230; Ra   ·   ab Th-230")

TASK_EQUILIBRIUM = "gleichgewicht"
TASK_RATIO = "verhaeltnis"
TASK_INITIAL = "anfang"


#: Beschriftung der Anfangszustände in der Oberfläche.
STATE_LABELS = {
    "nur-mutter": N_("Nur die Mutter liegt vor (frisch abgetrennt)"),
    "gleichgewicht": N_("Mutter steht im Gleichgewicht mit ihren Töchtern"),
}


def mono_font(widget, size: int = 9, bold: bool = False) -> tuple:
    """Sucht eine echte Festbreitenschrift, damit Tabellen im Textfeld ausgerichtet sind.

    ``TkFixedFont`` ist nicht auf jedem System tatsächlich nichtproportional.
    """
    available = set(tkfont.families(widget))
    for family in ("DejaVu Sans Mono", "Liberation Mono", "Noto Sans Mono", "Consolas",
                   "Menlo", "Courier New", "Courier"):
        if family in available:
            return (family, size, "bold") if bold else (family, size)
    return ("TkFixedFont", size, "bold") if bold else ("TkFixedFont", size)


class ChainPanel(ttk.Frame):
    """Die Seite für Zerfallsketten.

    Args:
        parent: Übergeordnetes Widget (das Notebook des Hauptfensters).
        app: Das Hauptfenster; liefert Datenbank (``app.db``), Fehlermeldung
            (``app.error``) und Statuszeile (``app.set_status``).
    """

    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        self.chain: DecayChain | None = None
        self.last: dict | None = None        # zuletzt gezeigtes Ergebnis (zum Neuzeichnen)

        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=(6, 0))
        left, right = ttk.Frame(paned), ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(right, weight=1)
        self._build_chain_box(left)
        self.tabs = ttk.Notebook(left)
        self.tabs.pack(fill="both", expand=True, pady=(8, 0))
        self._build_forward_tab()
        self._build_inverse_tab()
        self._build_results(right)
        self.reload_nuclides()

    # ------------------------------------------------------------------
    # Aufbau
    # ------------------------------------------------------------------

    def _build_chain_box(self, parent) -> None:
        box = ttk.LabelFrame(parent, text=tr("1 · Zerfallskette"), padding=8)
        box.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text=tr("Mutternuklid")).pack(side="left")
        self.v_head = tk.StringVar()
        self.head_picker = NuclidePicker(row, self.app, self.v_head, on_change=self.load_chain,
                                         purpose=tr("Mutternuklid der Kette"))
        self.head_picker.pack(side="left", padx=6)
        masses = ttk.Frame(box)
        masses.pack(fill="x", pady=(6, 0))
        ttk.Label(masses, text=tr("Molmassen")).pack(side="left")
        self.v_molar = tk.StringVar()
        ttk.Entry(masses, textvariable=self.v_molar, width=24).pack(side="left", padx=6)
        ttk.Label(masses, style="Muted.TLabel",
                  text=tr("optional, nur für Massen (g, mg …): leer = Atommassen aus NucDB; "
                          "eigene z. B. U-238=238,05")).pack(side="left")
        self.txt_chain = tk.Text(box, width=64, height=11, wrap="word", relief="flat",
                                 padx=6, pady=4, font=mono_font(self, 9))
        # Lange Reihen (U-238: 22 Glieder) passen nicht ganz hinein -> Scrollbar.
        sb = ttk.Scrollbar(box, orient="vertical", command=self.txt_chain.yview)
        self.txt_chain.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=(6, 0))
        self.txt_chain.pack(fill="x", pady=(6, 0))
        self.txt_chain.configure(state="disabled")

    def _build_forward_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text=tr("Vorwärts: Töchter berechnen"))
        tab.columnconfigure(1, weight=1)

        self.v_amount = tk.StringVar(value="1")
        self.v_amount_unit = tk.StringVar(value="GBq")
        self.v_reference = tk.StringVar()
        self.v_state = tk.StringVar(value="nur-mutter")
        self.v_extra = tk.StringVar()
        self.v_times = tk.StringVar(value="6 h; 24 h; 3 d")
        self.v_until = tk.StringVar()
        self.v_fw_closed = tk.BooleanVar(value=False)

        ttk.Label(tab, text=tr("Menge der Mutter")).grid(row=0, column=0, sticky="w")
        ttk.Entry(tab, textvariable=self.v_amount, width=12).grid(row=0, column=1, sticky="we", padx=4)
        ttk.Combobox(tab, textvariable=self.v_amount_unit, values=amount_choices(), width=8,
                     state="readonly").grid(row=0, column=2)
        ttk.Label(tab, text=tr("zum Zeitpunkt 0"), style="Muted.TLabel").grid(
            row=1, column=1, columnspan=2, sticky="w", padx=4)

        ttk.Label(tab, text=tr("Zeitpunkt 0")).grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(tab, textvariable=self.v_reference).grid(
            row=2, column=1, columnspan=2, sticky="we", padx=4, pady=(4, 0))
        ttk.Label(tab, text=tr("Datum/Uhrzeit, optional – nötig für Datumsangaben unten"),
                  style="Muted.TLabel").grid(row=3, column=1, columnspan=2, sticky="w", padx=4)

        state = ttk.LabelFrame(tab, text=tr("Anfangszustand (Zeitpunkt 0)"), padding=6)
        state.grid(row=4, column=0, columnspan=3, sticky="we", pady=(8, 0))
        state.columnconfigure(1, weight=1)
        for index, key in enumerate(INITIAL_STATES):
            ttk.Radiobutton(state, text=tr(STATE_LABELS[key]),
                            variable=self.v_state, value=key).grid(
                row=index, column=0, columnspan=2, sticky="w")
        self.v_fw_sep = tk.StringVar()
        ttk.Label(state, text=tr("    außer")).grid(row=2, column=0, sticky="w")
        ttk.Entry(state, textvariable=self.v_fw_sep).grid(row=2, column=1, sticky="we", padx=4)
        ttk.Label(state, text=tr("    bei t = 0 abgetrennt, ") + tr(SEPARATED_HINT),
                  style="Muted.TLabel").grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Label(state, text=tr("zusätzlich")).grid(row=4, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(state, textvariable=self.v_extra).grid(row=4, column=1, sticky="we", padx=4,
                                                         pady=(4, 0))
        ttk.Label(state, text=tr("einzelne Töchter vorgeben, z. B. Tc-99m=200 MBq; Tc-99=1 nmol"),
                  style="Muted.TLabel").grid(row=5, column=0, columnspan=2, sticky="w")

        ttk.Label(tab, text=tr("Zeitpunkte")).grid(row=5, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(tab, textvariable=self.v_times).grid(
            row=5, column=1, columnspan=2, sticky="we", padx=4, pady=(8, 0))
        ttk.Label(tab, text=tr("mit Semikolon getrennt: Zeitspannen (6 h) oder Datumsangaben"),
                  style="Muted.TLabel").grid(row=6, column=1, columnspan=2, sticky="w", padx=4)
        ttk.Label(tab, text=tr("Diagramm bis")).grid(row=7, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(tab, textvariable=self.v_until, width=12).grid(
            row=7, column=1, sticky="we", padx=4, pady=(4, 0))
        ttk.Label(tab, text=tr("(optional)"), style="Muted.TLabel").grid(row=7, column=2, sticky="w",
                                                                  pady=(4, 0))

        confirm = ttk.LabelFrame(tab, text=tr("Annahme bestätigen"), padding=6)
        confirm.grid(row=8, column=0, columnspan=3, sticky="we", pady=(8, 0))
        ttk.Checkbutton(confirm, variable=self.v_fw_closed,
                        text=tr("Geschlossenes System: Seit dem Zeitpunkt 0 entweicht nichts,\nwird nichts "
                                "abgetrennt und kommt nichts hinzu.")).pack(anchor="w")

        ttk.Button(tab, text=tr("▶  Töchter berechnen"), command=self.compute_forward).grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(10, 0), ipadx=6, ipady=2)

    def _build_inverse_tab(self) -> None:
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text=tr("Rückwärts: aus Messung"))
        tab.columnconfigure(1, weight=1)

        self.v_member = tk.StringVar()
        self.v_measured = tk.StringVar(value="550")
        self.v_measured_unit = tk.StringVar(value="MBq")
        self.v_unc = tk.StringVar(value="5")
        self.v_measured_at = tk.StringVar()
        self.v_task = tk.StringVar(value=TASK_EQUILIBRIUM)
        self.v_head_value = tk.StringVar()
        self.v_head_unit = tk.StringVar(value="MBq")
        self.v_head_unc = tk.StringVar(value="5")
        self.v_head_initial = tk.StringVar()
        self.v_head_initial_unit = tk.StringVar(value="MBq")
        self.v_inv_closed = tk.BooleanVar(value=False)
        self.v_inv_second = tk.BooleanVar(value=False)
        self.v_inv_state = tk.StringVar(value="nur-mutter")
        self.v_inv_sep = tk.StringVar()

        ttk.Label(tab, text=tr("Gemessenes Nuklid")).grid(row=0, column=0, sticky="w")
        self.cb_member = ttk.Combobox(tab, textvariable=self.v_member, width=10, state="readonly")
        self.cb_member.grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(tab, text=tr("Messwert")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(tab, textvariable=self.v_measured, width=12).grid(
            row=1, column=1, sticky="we", padx=4, pady=(4, 0))
        ttk.Combobox(tab, textvariable=self.v_measured_unit, values=amount_choices(), width=8,
                     state="readonly").grid(row=1, column=2, pady=(4, 0))
        ttk.Label(tab, text=tr("Unsicherheit")).grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(tab, textvariable=self.v_unc, width=12).grid(
            row=2, column=1, sticky="we", padx=4, pady=(4, 0))
        ttk.Label(tab, text=tr("% (relativ)"), style="Muted.TLabel").grid(row=2, column=2, sticky="w",
                                                                  pady=(4, 0))
        ttk.Label(tab, text=tr("Messzeitpunkt")).grid(row=3, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(tab, textvariable=self.v_measured_at).grid(
            row=3, column=1, columnspan=2, sticky="we", padx=4, pady=(4, 0))
        ttk.Label(tab, text=tr("Datum/Uhrzeit, optional – liefert das Datum des Zeitpunkts 0"),
                  style="Muted.TLabel").grid(row=4, column=1, columnspan=2, sticky="w", padx=4)

        task = ttk.LabelFrame(tab, text=tr("Aufgabe"), padding=6)
        task.grid(row=5, column=0, columnspan=3, sticky="we", pady=(8, 0))
        task.columnconfigure(1, weight=1)
        ttk.Radiobutton(task, variable=self.v_task, value=TASK_EQUILIBRIUM,
                        command=self._task_changed,
                        text=tr("Gleichgewicht liegt vor → alle anderen Glieder")).grid(
            row=0, column=0, columnspan=4, sticky="w")
        ttk.Radiobutton(task, variable=self.v_task, value=TASK_RATIO, command=self._task_changed,
                        text=tr("Mutter ebenfalls gemessen → vergangene Zeit aus dem Verhältnis")).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Label(task, text=tr("    Mutter")).grid(row=2, column=0, sticky="w")
        self.e_head_value = ttk.Entry(task, textvariable=self.v_head_value, width=9)
        self.e_head_value.grid(row=2, column=1, sticky="we", padx=4)
        self.cb_head_unit = ttk.Combobox(task, textvariable=self.v_head_unit, values=amount_choices(),
                                         width=7, state="readonly")
        self.cb_head_unit.grid(row=2, column=2)
        unc = ttk.Frame(task)
        unc.grid(row=2, column=3, padx=(6, 0))
        ttk.Label(unc, text="±").pack(side="left")
        self.e_head_unc = ttk.Entry(unc, textvariable=self.v_head_unc, width=4)
        self.e_head_unc.pack(side="left", padx=2)
        ttk.Label(unc, text="%").pack(side="left")
        ttk.Radiobutton(task, variable=self.v_task, value=TASK_INITIAL, command=self._task_changed,
                        text=tr("Anfangsmenge der Mutter bekannt → vergangene Zeit")).grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Label(task, text=tr("    Mutter bei t = 0")).grid(row=4, column=0, sticky="w")
        self.e_head_initial = ttk.Entry(task, textvariable=self.v_head_initial, width=9)
        self.e_head_initial.grid(row=4, column=1, sticky="we", padx=4)
        self.cb_head_initial_unit = ttk.Combobox(
            task, textvariable=self.v_head_initial_unit, values=amount_choices(), width=7,
            state="readonly")
        self.cb_head_initial_unit.grid(row=4, column=2)

        # Anfangszustand für die Zeitbestimmung
        start = ttk.LabelFrame(tab, text=tr("Zustand zum Zeitpunkt 0 (für die Zeitbestimmung)"),
                               padding=6)
        start.grid(row=6, column=0, columnspan=3, sticky="we", pady=(8, 0))
        start.columnconfigure(1, weight=1)
        self.rb_pure = ttk.Radiobutton(start, variable=self.v_inv_state, value="nur-mutter",
                                       command=self._task_changed,
                                       text=tr("Nur die Mutter (frisch abgetrennt)"))
        self.rb_pure.grid(row=0, column=0, columnspan=2, sticky="w")
        self.rb_partial = ttk.Radiobutton(
            start, variable=self.v_inv_state, value="teilweise", command=self._task_changed,
            text=tr("Gleichgewicht, außer abgetrennt:"))
        self.rb_partial.grid(row=1, column=0, sticky="w")
        self.e_inv_sep = ttk.Entry(start, textvariable=self.v_inv_sep, width=14)
        self.e_inv_sep.grid(row=1, column=1, sticky="we", padx=4)
        ttk.Label(start, text=tr("    bei t = 0 null, ") + tr(SEPARATED_HINT), style="Muted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w")

        confirm = ttk.LabelFrame(tab, text=tr("Annahmen bestätigen"), padding=6)
        confirm.grid(row=7, column=0, columnspan=3, sticky="we", pady=(8, 0))
        ttk.Checkbutton(confirm, variable=self.v_inv_closed,
                        text=tr("Geschlossenes System: Seit dem Zeitpunkt 0 ist nichts\nentwichen, abgetrennt "
                                "worden oder hinzugekommen.")).pack(anchor="w")
        self.chk_second = ttk.Checkbutton(confirm, variable=self.v_inv_second)
        self.chk_second.pack(anchor="w", pady=(4, 0))

        ttk.Button(tab, text=tr("▶  Rückrechnen"), command=self.compute_inverse).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(10, 0), ipadx=6, ipady=2)
        self._task_changed()

    def _task_changed(self) -> None:
        """Passt Eingabefelder und die zweite Annahme an die gewählte Aufgabe an."""
        task = self.v_task.get()
        for widget, active in ((self.e_head_value, task == TASK_RATIO),
                               (self.e_head_unc, task == TASK_RATIO),
                               (self.e_head_initial, task == TASK_INITIAL)):
            widget.configure(state="normal" if active else "disabled")
        self.cb_head_unit.configure(state="readonly" if task == TASK_RATIO else "disabled")
        self.cb_head_initial_unit.configure(
            state="readonly" if task == TASK_INITIAL else "disabled")
        dating = task != TASK_EQUILIBRIUM
        partial = self.v_inv_state.get() == "teilweise"
        for widget in (self.rb_pure, self.rb_partial):
            widget.configure(state="normal" if dating else "disabled")
        self.e_inv_sep.configure(state="normal" if dating and partial else "disabled")
        if task == TASK_EQUILIBRIUM:
            text = tr("Das radioaktive Gleichgewicht ist vollständig eingestellt.")
        elif partial:
            text = (tr("Zum Zeitpunkt 0 standen alle Glieder im Gleichgewicht mit\nder Mutter, außer "
                       "den abgetrennten (diese waren null)."))
        else:
            text = tr("Zum Zeitpunkt 0 lag ausschließlich die Mutter vor\n(frisch abgetrennt, keine "
                      "Töchter).")
        self.chk_second.configure(text=text)
        self.v_inv_second.set(False)          # neue Aussage -> neu bestätigen

    def _build_results(self, parent) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        frame = ttk.Frame(parent)
        frame.grid(row=0, column=0, sticky="we", padx=(8, 0))
        frame.columnconfigure(0, weight=1)
        self.txt_result = tk.Text(frame, height=15, wrap="none", relief="flat",
                                  padx=8, pady=6, font=mono_font(self, 9))
        self.txt_result.grid(row=0, column=0, sticky="we")
        sby = ttk.Scrollbar(frame, orient="vertical", command=self.txt_result.yview)
        sby.grid(row=0, column=1, sticky="ns")
        sbx = ttk.Scrollbar(frame, orient="horizontal", command=self.txt_result.xview)
        sbx.grid(row=1, column=0, sticky="we")
        self.txt_result.configure(yscrollcommand=sby.set, xscrollcommand=sbx.set)
        self.apply_theme()
        self.txt_result.tag_configure("head", font=mono_font(self, 9, bold=True))
        self.txt_result.configure(state="disabled")

        bar = ttk.Frame(parent)
        bar.grid(row=1, column=0, sticky="we", padx=(8, 0), pady=6)
        self.v_unit = tk.StringVar(value="Bq*")
        self.v_log = tk.BooleanVar(value=False)
        ttk.Label(bar, text=tr("Einheit")).pack(side="left")
        cb = ttk.Combobox(bar, textvariable=self.v_unit, values=DISPLAY_UNITS, width=6,
                          state="readonly")
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_output())
        ttk.Checkbutton(bar, text=tr("log. Achse"), variable=self.v_log,
                        command=self.refresh_output).pack(side="left", padx=(14, 0))
        self.v_log_time = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text=tr("log. Zeitachse"), variable=self.v_log_time,
                        command=self.refresh_output).pack(side="left", padx=(8, 0))
        # Auswahl der gezeichneten Glieder (bei langen Reihen wichtig).
        self.member_vars: dict[str, tk.BooleanVar] = {}
        self.mb_members = ttk.Menubutton(bar, text=tr("Glieder ▾"))
        self.menu_members = tk.Menu(self.mb_members, tearoff=False)
        self.mb_members.configure(menu=self.menu_members)
        self.mb_members.pack(side="left", padx=(8, 0))
        ttk.Button(bar, text=tr("CSV …"), command=self.export_csv).pack(side="right")
        ttk.Button(bar, text=tr("Diagramm …"), command=self.save_plot).pack(
            side="right", padx=4)

        plot = ttk.Frame(parent)
        plot.grid(row=2, column=0, sticky="nsew", padx=(8, 0))
        self.figure = Figure(figsize=(8, 4.5), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot)
        toolbar = NavigationToolbar2Tk(self.canvas, plot, pack_toolbar=False)
        toolbar.update()
        toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Kette laden
    # ------------------------------------------------------------------

    def reload_nuclides(self) -> None:
        """Nach Änderungen an der Datenbank: Liste und Kette neu aufbauen."""
        if not self.v_head.get() or self.v_head.get() not in self.app.db:
            self.v_head.set("Mo-99")
        self.head_picker.refresh()
        self.head_picker.commit()
        self.load_chain()

    def load_chain(self) -> None:
        """Baut die Kette des gewählten Mutternuklids auf und zeigt ihre Übersicht."""
        self.chain = None
        text, members = "", []
        if not self.v_head.get():
            text = tr("Bitte ein Mutternuklid wählen.")
        else:
            try:
                self.chain = DecayChain(self.app.db, self.v_head.get())
                text = "\n".join(chain_lines(self.chain))
                members = self.chain.radioactive
            except ChainError as exc:
                text = f"⚠ {exc}"
        self.txt_chain.configure(state="normal")
        self.txt_chain.delete("1.0", "end")
        self.txt_chain.insert("1.0", text)
        self.txt_chain.configure(state="disabled")
        self._fill_member_menu()
        self.cb_member.configure(values=members)
        if self.v_member.get() not in members:
            # Vorauswahl: die erste Tochter
            self.v_member.set(members[1] if len(members) > 1 else (members[0] if members else ""))

    def _fill_member_menu(self) -> None:
        """Baut das Menü „Glieder“ für die aktuelle Kette auf (Vorauswahl wie im Diagramm)."""
        self.menu_members.delete(0, "end")
        self.member_vars = {}
        if self.chain is None:
            return
        default = set(default_plot_members(self.chain))
        styles = chain_styles(self.chain)
        for name in self.chain.radioactive:
            var = tk.BooleanVar(value=name in default)
            self.member_vars[name] = var
            dash = "" if styles[name][1] == "solid" else tr("  (gestrichelt)")
            self.menu_members.add_checkbutton(label=name + dash, variable=var,
                                              command=self.refresh_output)
        self.menu_members.add_separator()
        self.menu_members.add_command(label=tr("Alle"), command=lambda: self._select_members(True))
        self.menu_members.add_command(label=tr("Standardauswahl"),
                                      command=lambda: self._select_members(None))
        self._update_member_button()

    def _select_members(self, mode: bool | None) -> None:
        """Alle Glieder (``True``) bzw. die Standardauswahl (``None``) zeigen."""
        default = set(default_plot_members(self.chain)) if self.chain else set()
        for name, var in self.member_vars.items():
            var.set(True if mode else name in default)
        self.refresh_output()

    def _update_member_button(self) -> None:
        shown = sum(v.get() for v in self.member_vars.values())
        self.mb_members.configure(text=tr("Glieder ({shown}/{len}) ▾", shown=shown, len=len(self.member_vars)))

    def selected_members(self) -> list[str] | None:
        """Ausgewählte Glieder für das Diagramm (``None``, wenn keine Kette geladen ist)."""
        if not self.member_vars:
            return None
        return [n for n, v in self.member_vars.items() if v.get()]

    def _require_chain(self) -> DecayChain:
        """Die Kette zum Mutternuklid im Feld – auch wenn der Name gerade erst getippt wurde.

        Übernimmt zugleich die eigenen Molmassen aus dem Feld „Molmassen“.
        """
        name = self.head_picker.require()
        if self.chain is None or self.chain.head != name:
            self.load_chain()
        if self.chain is None:
            raise ChainError(tr("Bitte zuerst ein Mutternuklid mit hinterlegter Zerfallskette wählen."))
        self.chain.set_molar_masses(parse_molar_masses([self.v_molar.get()]))
        return self.chain

    def apply_theme(self) -> None:
        """Farben, die nicht über ttk-Stile laufen (Textmarkierungen), neu setzen."""
        self.txt_result.tag_configure("warn", foreground=theme.palette().warn)
        if self.last is not None:
            self.refresh_output()

    # ------------------------------------------------------------------
    # Berechnungen
    # ------------------------------------------------------------------

    def compute_forward(self) -> None:
        """Vorwärtsrechnung: alle Glieder zu den eingegebenen Zeitpunkten."""
        try:
            chain = self._require_chain()
            if not self.v_fw_closed.get():
                raise ChainError(tr("Bitte zuerst die Annahme „Geschlossenes System“ bestätigen – ohne sie ist die "
                                    "Rechnung nicht gültig."))
            reference = parse_datetime(self.v_reference.get()) \
                if self.v_reference.get().strip() else None
            extra = {}
            for part in self.v_extra.get().split(";"):
                if part.strip():
                    name, sep, value = part.partition("=")
                    if not sep:
                        raise UnitError(tr("'{strip}': erwartet wird NUKLID=MENGE.", strip=part.strip()))
                    extra[canonical_name(name)] = value.strip()
            if not self.v_amount.get().strip():
                raise UnitError(tr("Bitte die Menge der Mutter angeben."))
            separated: tuple[str, ...] = ()
            if self.v_fw_sep.get().strip():
                if self.v_state.get() != "gleichgewicht":
                    raise ChainError(tr("Abgetrennte Glieder („außer …“) gibt es nur beim Anfangszustand "
                                        "„Gleichgewicht“."))
                separated = parse_separated(chain, self.v_fw_sep.get())
            initial = build_initial(chain, f"{self.v_amount.get()} {self.v_amount_unit.get()}",
                                    self.v_state.get(), extra, separated)
            solution = chain.solve(initial)
            times = [parse_timepoint(part, reference)
                     for part in self.v_times.get().split(";") if part.strip()]
            if any(t < 0 for t in times):
                raise ChainError(tr("Zeitpunkte müssen nach dem Zeitpunkt 0 liegen."))
            if self.v_until.get().strip():
                t_end = parse_timepoint(self.v_until.get(), reference)
            elif times and max(times) > 0:
                t_end = None              # automatisch, abhängig von der Zeitachse
            else:
                t_end = chain.default_horizon()
            if t_end is not None and not t_end > 0:
                raise ChainError(tr("Das Ende der Zeitachse muss nach dem Zeitpunkt 0 liegen."))
        except (UnitError, ChainError, KeyError) as exc:
            return self.app.error(exc)
        assumptions = [closed_system_text(),
                       separated_assumption(separated) if separated
                       else initial_state_text(self.v_state.get())]
        if extra:
            assumptions.append(tr("Zusätzlich vorgegeben zum Zeitpunkt 0: ")
                               + ", ".join(f"{n} = {v}" for n, v in extra.items()) + ".")
        self.last = {"kind": "forward", "solution": solution, "times": times or [0.0],
                     "marks": times, "reference": reference, "t_end": t_end,
                     "assumptions": assumptions}
        self.refresh_output()
        self.app.set_status(tr("Zerfallskette berechnet."))

    def compute_inverse(self) -> None:
        """Rückrechnung aus Messwerten (Gleichgewicht oder Altersbestimmung)."""
        task = self.v_task.get()
        try:
            chain = self._require_chain()
            if not (self.v_inv_closed.get() and self.v_inv_second.get()):
                raise ChainError(tr("Bitte zuerst beide Annahmen bestätigen – das Ergebnis gilt nur, wenn sie "
                                    "zutreffen."))
            member = self.v_member.get()
            if not self.v_measured.get().strip():
                raise UnitError(tr("Bitte den Messwert angeben."))
            activity = chain.activity_from(
                member, f"{self.v_measured.get()} {self.v_measured_unit.get()}")
            unc = parse_number(self.v_unc.get() or "0") / 100.0
            if unc < 0 or unc >= 1:
                raise UnitError(tr("Die Unsicherheit muss zwischen 0 und 100 % liegen."))
            measured_at = parse_datetime(self.v_measured_at.get()) \
                if self.v_measured_at.get().strip() else None
            separated = None
            if task != TASK_EQUILIBRIUM and self.v_inv_state.get() == "teilweise":
                separated = parse_separated(chain, self.v_inv_sep.get())
                if not separated:
                    raise ChainError(tr("Bitte angeben, welche Glieder zum Zeitpunkt 0 abgetrennt waren (z. B. Th)."))
            if task == TASK_EQUILIBRIUM:
                result = members_in_equilibrium(chain, member, activity, unc)
            elif task == TASK_RATIO:
                if not self.v_head_value.get().strip():
                    raise UnitError(tr("Bitte den Messwert der Mutter angeben."))
                head = chain.activity_from(
                    chain.head, f"{self.v_head_value.get()} {self.v_head_unit.get()}")
                unc_head = parse_number(self.v_head_unc.get() or "0") / 100.0
                # Unsicherheit des Verhältnisses: beide Messungen quadratisch addiert.
                result = age_from_ratio(chain, member, activity, head,
                                        (unc ** 2 + unc_head ** 2) ** 0.5, separated)
            else:
                if not self.v_head_initial.get().strip():
                    raise UnitError(tr("Bitte die Anfangsmenge der Mutter angeben."))
                head0 = chain.activity_from(
                    chain.head, f"{self.v_head_initial.get()} {self.v_head_initial_unit.get()}")
                result = age_from_initial(chain, member, activity, head0, unc, separated)
        except (UnitError, ChainError, KeyError) as exc:
            return self.app.error(exc)
        self.last = {"kind": "inverse", "result": result, "member": member,
                     "activity": activity, "measured_at": measured_at}
        self.refresh_output()
        if result.warnings:
            self.app.set_status(tr("Rückrechnung abgeschlossen – bitte die Warnungen beachten."),
                                warn=True)
        else:
            self.app.set_status(tr("Rückrechnung abgeschlossen."))

    # ------------------------------------------------------------------
    # Ausgabe
    # ------------------------------------------------------------------

    def refresh_output(self) -> None:
        """Schreibt den Ergebnistext und zeichnet das Diagramm neu."""
        last = self.last
        if last is None:
            return
        unit = self.v_unit.get()
        if last["kind"] == "forward":
            solution, times, reference = last["solution"], last["times"], last["reference"]
            lines = assumption_lines(last["assumptions"]) + [""]
            if reference:
                lines += [tr("Zeitpunkt 0: {timepoint}", timepoint=format_timepoint(0, reference)), ""]
            headers, activity_rows, amount_rows = forward_tables(solution, times, reference, unit)
            lines += [tr("AKTIVITÄTEN")] + format_table(headers, activity_rows).split("\n")
            lines += ["", tr("STOFFMENGEN")] + format_table(headers, amount_rows).split("\n")
            lines += ["", tr("MASSEN")] + format_table(
                headers, forward_mass_rows(solution, times)).split("\n")
            lines += molar_mass_lines(solution.chain)
            lines += [tr("ACHTUNG: {note}", note=note) for note in solution.chain.notes]
        else:
            lines = inverse_lines(last["result"], unit, last["measured_at"])
        self.draw(self.figure)
        self.txt_result.configure(state="normal")
        self.txt_result.delete("1.0", "end")
        # Erkennungsmerkmale der Zeilen in der aktuellen Sprache
        warning = tr("ACHTUNG: {w}", w="")
        no_solution = tr("KEINE LÖSUNG gefunden.")
        headings = (tr("ANNAHMEN (das Ergebnis gilt nur, wenn sie zutreffen):"), tr("Lösung"))
        for line in lines:
            if line.startswith(("  •", warning)):
                # Fließtext umbrechen; Tabellenzeilen bleiben unverändert.
                line = textwrap.fill(line, width=88, subsequent_indent="    ")
            tag = "warn" if line.startswith((warning, no_solution)) else (
                "head" if line.isupper() or line.startswith(headings) else "")
            self.txt_result.insert("end", line + "\n", tag)
        self.txt_result.configure(state="disabled")
        self.canvas.draw_idle()

    def draw(self, figure) -> None:
        """Zeichnet das Diagramm des letzten Ergebnisses in ``figure``."""
        last, unit = self.last, self.v_unit.get()
        if last["kind"] == "forward":
            solution = last["solution"]
            t_end = last["t_end"] or auto_time_end(last["times"], self.v_log_time.get())
            plot_chain(solution, t_end, marks=last["marks"], reference=last["reference"],
                       fig=figure, unit=unit, log=self.v_log.get(),
                       members=self._members_for(solution.chain),
                       log_time=self.v_log_time.get())
        else:
            plot_inverse(last["result"], last["member"], last["activity"], fig=figure,
                         unit=unit, log=self.v_log.get(), measured_at=last["measured_at"],
                         members=self._members_for(last["result"].chain),
                         log_time=self.v_log_time.get())

    def _members_for(self, chain: DecayChain) -> list[str] | None:
        """Auswahl aus dem Menü – nur, wenn sie zur gezeichneten Kette gehört."""
        self._update_member_button()
        if self.chain is None or chain.head != self.chain.head:
            return None
        return self.selected_members()

    def export_csv(self) -> None:
        """Speichert die Tabelle der Vorwärtsrechnung als CSV-Datei."""
        if not self.last or self.last["kind"] != "forward":
            return self.app.error(tr("CSV-Export gibt es für die Vorwärtsrechnung – bitte zuerst „Töchter "
                                     "berechnen“."))
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV-Datei", "*.csv")],
            initialfile=f"kette_{self.last['solution'].chain.head}.csv")
        if not path:
            return
        unit = self.v_unit.get()
        try:
            write_forward_csv(self.last["solution"], self.last["times"], path,
                              self.last["reference"], unit if unit in ACTIVITY_UNITS else "Bq")
        except OSError as exc:
            return self.app.error(exc)
        self.app.set_status(tr("CSV gespeichert: {path}", path=path))

    def save_plot(self) -> None:
        """Speichert das Diagramm als PNG, PDF oder SVG."""
        if not self.last:
            return self.app.error(tr("Es gibt noch kein Diagramm zum Speichern."))
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG-Bild", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")],
            initialfile=f"kette_{self.v_head.get()}.png")
        if not path:
            return
        try:
            # Gespeichert wird immer hell (druckfreundlich), auch im Dunkelmodus.
            with light_colors():
                figure = Figure(figsize=self.figure.get_size_inches(), dpi=100)
                self.draw(figure)
            figure.savefig(path, dpi=200)
        except (OSError, ValueError) as exc:
            return self.app.error(exc)
        self.app.set_status(tr("Diagramm gespeichert: {path}", path=path))
