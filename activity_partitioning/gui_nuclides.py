"""Fenster „Nuklid auswählen / Nukliddatenbank“.

Ein Fenster für zwei Zwecke:

* **Auswählen** (``pick`` gesetzt): Nuklid suchen, in der Liste anklicken und
  mit „Übernehmen“ (oder Doppelklick, Enter) in das Feld übernehmen, aus dem
  das Fenster geöffnet wurde – die Stammlösung bzw. das Mutternuklid einer
  Kette.
* **Datenbank pflegen** (Menü „Datei → Nukliddatenbank …“): eigene Nuklide und
  eigene Werte (Halbwertszeit, Zerfallswege, Molmasse) in der gemeinsamen
  Ergänzungsdatenbank von NucDB anlegen oder entfernen.  Sie gilt für alle
  Programme, die NucDB benutzen; deshalb wird vor jedem Schreiben gefragt.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from . import theme
from .i18n import tr
from .nuclides import NuclideDBError, format_decays, parse_decays
from .units import UnitError, fmt_number, format_duration, format_molar_mass, parse_molar_mass


def _message(exc) -> str:
    """Lesbarer Text einer Ausnahme (``KeyError`` setzt sonst Anführungszeichen)."""
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc)


class NuclideDialog(tk.Toplevel):
    """Nuklidliste mit Suche; zum Auswählen und zum Pflegen eigener Einträge.

    Args:
        app: Das Hauptfenster (``app.db``, ``app.nuclides_changed()``).
        pick: Wird mit dem gewählten Namen aufgerufen („Übernehmen“).  Ohne
            ``pick`` dient das Fenster nur der Datenbankpflege.
        purpose: Wofür gewählt wird (erscheint im Titel), z. B. „Stammlösung“.
        initial: Vorauswahl (Name im aufrufenden Feld).
    """

    def __init__(self, app, pick: Callable[[str], None] | None = None, purpose: str = "",
                 initial: str = "") -> None:
        super().__init__(app)
        self.app = app
        self.pick = pick
        title = tr("Nuklid auswählen") if pick else tr("Nukliddatenbank")
        self.title(f"{title} – {purpose}" if purpose else title)
        self.geometry("980x680" if pick else "980x720")
        self.transient(app)

        if pick:
            ttk.Label(self, justify="left", wraplength=940, text=tr(
                "Nuklid suchen, in der Liste anklicken und „Übernehmen“ – oder doppelklicken. "
                "Ohne Suchtext stehen hier die gebräuchlichen Labornuklide.")).pack(
                anchor="w", padx=8, pady=(8, 2))
        ttk.Label(self, text="\n".join(app.db.describe()), style="Muted.TLabel",
                  justify="left", wraplength=940).pack(anchor="w", padx=8, pady=(4, 4))

        search = ttk.Frame(self)
        search.pack(fill="x", padx=8, pady=(4, 4))
        self.v_search = tk.StringVar()
        self.v_only_user = tk.BooleanVar(value=False)
        ttk.Label(search, text=tr("Suche")).pack(side="left")
        self.e_search = ttk.Entry(search, textvariable=self.v_search, width=16)
        self.e_search.pack(side="left", padx=4)
        self.e_search.bind("<KeyRelease>", self._search_key)
        self.e_search.bind("<Return>", lambda _e: self.take())
        self.e_search.bind("<KP_Enter>", lambda _e: self.take())
        self.e_search.bind("<Down>", lambda _e: self._focus_list())
        ttk.Label(search, text=tr("z. B. Mo-99, 32p, Tc, U-23"), style="Muted.TLabel").pack(
            side="left")
        self.v_count = tk.StringVar()
        ttk.Label(search, textvariable=self.v_count, style="Muted.TLabel").pack(
            side="left", padx=(12, 0))
        ttk.Checkbutton(search, text=tr("nur eigene Einträge"), variable=self.v_only_user,
                        command=self.refresh).pack(side="right")

        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=8)
        cols = ("name", "hwz", "mode", "molar", "decays", "source", "user")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
        for col, text, width, stretch in (
                ("name", tr("Nuklid"), 80, False), ("hwz", tr("Halbwertszeit"), 110, False),
                ("mode", tr("Zerfallsart"), 90, False), ("molar", tr("Molmasse"), 120, False),
                ("decays", tr("Töchter (Anteil)"), 300, True), ("source", tr("Quelle"), 90, False),
                ("user", tr("eigener Eintrag"), 100, False)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w", stretch=stretch)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.tree.bind("<Double-1>", lambda _e: self.take())
        self.tree.bind("<Return>", lambda _e: self.take())

        # Eigene Einträge – beim Auswählen eingeklappt
        self.form_box = ttk.Frame(self)
        self.form_box.pack(fill="x", padx=8, pady=(6, 0))
        self.v_show_form = tk.BooleanVar(value=not pick)
        if pick:
            ttk.Checkbutton(self.form_box, variable=self.v_show_form, command=self._toggle_form,
                            text=tr("Eigene Einträge bearbeiten (Ergänzungsdatenbank)")).pack(
                anchor="w")
        self.form = self._build_form(self.form_box)

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=8, pady=8)
        if pick:
            self.b_take = ttk.Button(btns, text=tr("Übernehmen"), style="Accent.TButton",
                                     command=self.take)
            self.b_take.pack(side="right")
            ttk.Button(btns, text=tr("Abbrechen"), command=self.destroy).pack(
                side="right", padx=4)
        else:
            ttk.Button(btns, text=tr("Schließen"), command=self.destroy).pack(side="right")
        state = "normal" if app.db.can_write else "disabled"
        self.form_buttons = ttk.Frame(btns)
        self.form_buttons.pack(side="left")
        ttk.Button(self.form_buttons, text=tr("Als eigenen Eintrag speichern …"),
                   command=self.apply, state=state).pack(side="left")
        ttk.Button(self.form_buttons, text=tr("Eigenen Eintrag entfernen …"), command=self.delete,
                   state=state).pack(side="left", padx=4)
        self._toggle_form()

        self.bind("<Escape>", lambda _e: self.destroy())
        self.refresh()
        self._preselect(initial)
        theme.recolor(self)
        self.e_search.focus_set()

    # ------------------------------------------------------------------

    def _build_form(self, parent) -> ttk.LabelFrame:
        form = ttk.LabelFrame(parent, text=tr("Eigener Eintrag (Ergänzungsdatenbank, für alle "
                                              "Programme)"), padding=8)
        self.v_name, self.v_half, self.v_note = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.v_decays, self.v_molar = tk.StringVar(), tk.StringVar()
        self.v_stable = tk.BooleanVar(value=False)
        ttk.Label(form, text=tr("Name")).grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.v_name, width=10).grid(row=0, column=1, padx=4,
                                                                  sticky="w")
        ttk.Label(form, text=tr("Halbwertszeit")).grid(row=0, column=2, sticky="w")
        ttk.Entry(form, textvariable=self.v_half, width=16).grid(row=0, column=3, padx=4)
        ttk.Checkbutton(form, text=tr("stabil (Endprodukt)"), variable=self.v_stable).grid(
            row=0, column=4, sticky="w", padx=(12, 0))
        ttk.Label(form, style="Muted.TLabel",
                  text=tr("mit Einheit, z. B. 65,94 h · 5,27 a · 2,9e-6 1/s "
                          "(Zerfallskonstante)")).grid(row=1, column=1, columnspan=4,
                                                        sticky="w", padx=4)
        ttk.Label(form, text=tr("Töchter")).grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(form, textvariable=self.v_decays).grid(
            row=2, column=1, columnspan=4, sticky="we", padx=4, pady=(4, 0))
        ttk.Label(form, style="Muted.TLabel",
                  text=tr("z. B.  Y-90   oder   Tc-99m: 0,8773; Tc-99: 0,1227 – bei Nukliden der "
                          "zentralen Datenbank ersetzen geänderte Töchter alle dortigen "
                          "Zweige")).grid(row=3, column=1, columnspan=4, sticky="w", padx=4)
        ttk.Label(form, text=tr("Molmasse")).grid(row=4, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(form, textvariable=self.v_molar, width=16).grid(
            row=4, column=1, columnspan=2, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(form, style="Muted.TLabel", text=tr("g/mol, optional")).grid(
            row=4, column=3, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(form, text=tr("Notiz")).grid(row=5, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(form, textvariable=self.v_note).grid(
            row=5, column=1, columnspan=4, sticky="we", padx=4, pady=(4, 0))
        form.columnconfigure(4, weight=1)
        return form

    def _toggle_form(self) -> None:
        if self.v_show_form.get():
            self.form.pack(fill="x", pady=(4, 0))
            self.form_buttons.pack(side="left")
        else:
            self.form.pack_forget()
            self.form_buttons.pack_forget()

    def _search_key(self, event) -> None:
        if event.keysym not in ("Return", "KP_Enter", "Down", "Up", "Tab"):
            self.refresh()

    def _focus_list(self) -> None:
        children = self.tree.get_children()
        if children:
            if not self.tree.selection():
                self.tree.selection_set(children[0])
            self.tree.focus(self.tree.selection()[0])
            self.tree.focus_set()

    def _preselect(self, initial: str) -> None:
        """Markiert das Nuklid aus dem aufrufenden Feld (sucht es nötigenfalls)."""
        if not initial.strip():
            return
        from .nuclides import canonical_name
        name = canonical_name(initial)
        if name not in self.tree.get_children():
            self.v_search.set(initial.strip())
            self.refresh()
        if name in self.tree.get_children():
            self.tree.selection_set(name)
            self.tree.see(name)

    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Baut die Liste neu auf (gefiltert nach Suchtext bzw. eigenen Einträgen)."""
        self.tree.delete(*self.tree.get_children())
        db = self.app.db
        names = db.user_entries() if self.v_only_user.get() else db.search(self.v_search.get(), 300)
        for name in names:
            try:
                n = db.get(name)
            except KeyError:
                continue
            own = "✓" if db.has_user_entry(n.name) else ""
            molar = "" if n.molar_mass is None else format_molar_mass(n.molar_mass)
            if n.stable:
                values = (n.name, tr("stabil"), "", molar, "", "", own)
            else:
                values = (n.name, format_duration(n.half_life_s, n.unit, 6), n.note, molar,
                          format_decays(n.decays), n.source, own)
            self.tree.insert("", "end", iid=n.name, values=values)
        shown = len(self.tree.get_children())
        if self.v_only_user.get():
            self.v_count.set(tr("{n} eigene Einträge", n=shown))
        elif not self.v_search.get().strip():
            self.v_count.set(tr("gebräuchliche Labornuklide – Suche über alle {total}",
                                total=len(db.names())))
        else:
            self.v_count.set(tr("{n} Treffer", n=shown))
        children = self.tree.get_children()
        if children and self.pick:
            self.tree.selection_set(children[0])

    def _selected(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        n = self.app.db.get(selection[0])
        self.v_name.set(n.name)
        self.v_stable.set(n.stable)
        self.v_half.set("" if n.stable else
                        f"{fmt_number(n.half_life, 8)} {n.unit}")
        self.v_note.set("" if self.app.db.is_central(n.name) else n.note)
        self.v_decays.set(format_decays(n.decays))
        self.v_molar.set("" if n.molar_mass is None else fmt_number(n.molar_mass, 10))

    def take(self) -> None:
        """Übernimmt das markierte Nuklid in das aufrufende Feld (nur beim Auswählen)."""
        if self.pick is None:
            return
        selection = self.tree.selection()
        if not selection:
            children = self.tree.get_children()
            if not children:
                messagebox.showinfo(tr("Nuklid auswählen"),
                                    tr("Kein Nuklid passt zur Suche."), parent=self)
                return
            selection = (children[0],)
        try:
            nuclide = self.app.db.get(selection[0])
        except KeyError as exc:
            messagebox.showerror(tr("Nuklid auswählen"), _message(exc), parent=self)
            return
        if nuclide.stable:
            messagebox.showerror(tr("Nuklid auswählen"),
                                 tr("{name} ist stabil und hat keine Aktivität.",
                                    name=nuclide.name), parent=self)
            return
        pick = self.pick
        self.destroy()
        pick(nuclide.name)

    # ------------------------------------------------------------------

    def apply(self) -> None:
        """Speichert das Formular nach Rückfrage in der Ergänzungsdatenbank."""
        db = self.app.db
        name = self.v_name.get().strip()
        if not name:
            messagebox.showerror(tr("Eingabe prüfen"), tr("Bitte einen Namen angeben (z. B. P-32)."),
                                 parent=self)
            return
        try:
            decays = parse_decays(self.v_decays.get())
            molar = parse_molar_mass(self.v_molar.get()) if self.v_molar.get().strip() else None
            values = dict(half_life=self.v_half.get().strip() or None, decays=decays,
                          stable=self.v_stable.get(), note=self.v_note.get().strip() or None,
                          molar_mass=molar)
            what = db.plan_user_entry(name, **values)
        except (UnitError, ValueError, NuclideDBError) as exc:
            messagebox.showerror(tr("Eingabe prüfen"), _message(exc), parent=self)
            return
        if not messagebox.askyesno(
                tr("Ergänzungsdatenbank"),
                tr("Gespeichert wird: {what}.\n\nDie Ergänzungsdatenbank gilt für alle Programme, "
                   "die NucDB benutzen ({path}). Fortfahren?", what="; ".join(what),
                   path=db.overlay_path),
                parent=self):
            return
        try:
            db.save_user_nuclide(name, **values)
        except NuclideDBError as exc:
            messagebox.showerror(tr("Eingabe prüfen"), _message(exc), parent=self)
            return
        self.refresh()
        self.app.nuclides_changed()

    def delete(self) -> None:
        """Entfernt den eigenen Eintrag des gewählten Nuklids (nach Rückfrage)."""
        db = self.app.db
        name = self.v_name.get().strip()
        if not name or not db.has_user_entry(name):
            messagebox.showinfo(tr("Ergänzungsdatenbank"),
                                tr("Zu {name} gibt es keinen eigenen Eintrag. Zentrale Nuklide "
                                   "lassen sich nicht löschen.", name=name or "–"), parent=self)
            return
        if not messagebox.askyesno(
                tr("Ergänzungsdatenbank"),
                tr("Eigenen Eintrag für {name} entfernen? Das wirkt in allen Programmen, die NucDB "
                   "benutzen.", name=name), parent=self):
            return
        try:
            db.remove_user_entry(name)
        except NuclideDBError as exc:
            messagebox.showerror(tr("Eingabe prüfen"), _message(exc), parent=self)
            return
        self.refresh()
        self.app.nuclides_changed()
