"""Wiederverwendbare Bedienelemente der Oberfläche."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .i18n import tr
from .nuclides import NuclideDB, canonical_name

#: Tasten, bei denen die Liste nicht neu gefiltert wird (Navigation im Feld).
_NAVIGATION = {"Up", "Down", "Left", "Right", "Home", "End", "Return", "KP_Enter", "Tab",
               "Escape", "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R"}

#: Pause beim Tippen, nach der ein gültiger Name automatisch übernommen wird (ms).
AUTO_COMMIT_MS = 700


class NuclideCombobox(ttk.Combobox):
    """Auswahlfeld für ein Nuklid aus rund 2700 radioaktiven Nukliden.

    * Ohne Eingabe zeigt die Liste die gebräuchlichen Labornuklide.
    * Beim Tippen wird gefiltert: ``p32`` → P-32, ``Tc`` → alle Tc-Isotope
      (Labornuklide und langlebige zuerst), ``U-23`` → U-230 … U-239.
      Mit ↓ öffnet sich die gefilterte Liste.
    * Mit Enter, beim Verlassen des Felds, bei Auswahl aus der Liste oder nach
      einer kurzen Tipp-Pause wird der Name in die kanonische Form gebracht
      (``32p`` → ``P-32``) und ``on_change`` aufgerufen – aber nur für ein
      Nuklid, das es gibt.

    Args:
        master: Übergeordnetes Widget.
        database: Liefert die aktuelle :class:`NuclideDB` (sie kann nach einem
            Neuladen eine andere sein).
        textvariable: Variable mit dem gewählten Namen.
        on_change: Wird nach einer gültigen Auswahl aufgerufen.
        on_edit: Wird nach jeder Änderung des Texts aufgerufen (Anzeige
            gültig/ungültig).
    """

    def __init__(self, master, database: Callable[[], NuclideDB], textvariable: tk.StringVar,
                 on_change: Callable[[], None] | None = None, width: int = 10,
                 on_edit: Callable[[], None] | None = None, **kwargs) -> None:
        super().__init__(master, textvariable=textvariable, width=width, **kwargs)
        self._database = database
        self._variable = textvariable
        self._on_change = on_change
        self._on_edit = on_edit
        self._committed = textvariable.get()
        self._pending: str | None = None
        self.refresh()
        self.bind("<KeyRelease>", self._filter, add="+")
        self.bind("<Return>", lambda _e: self.commit(), add="+")
        self.bind("<KP_Enter>", lambda _e: self.commit(), add="+")
        self.bind("<FocusOut>", lambda _e: self.commit(), add="+")
        self.bind("<<ComboboxSelected>>", lambda _e: self.commit(), add="+")

    @property
    def committed(self) -> str:
        """Zuletzt übernommenes (gültiges) Nuklid."""
        return self._committed

    def refresh(self) -> None:
        """Füllt die Liste passend zum aktuellen Text neu (z. B. nach Neuladen)."""
        self.configure(values=self._database().search(self._variable.get()))

    def _filter(self, event) -> None:
        if event.keysym in _NAVIGATION:
            return
        self.refresh()
        if self._on_edit is not None:
            self._on_edit()
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending = self.after(AUTO_COMMIT_MS, self._auto_commit)

    def _auto_commit(self) -> None:
        self._pending = None
        self.commit()

    def is_valid(self) -> bool:
        """Steht im Feld ein Nuklid der Datenbank (in beliebiger Schreibweise)?"""
        text = self._variable.get()
        return bool(text.strip()) and canonical_name(text) in self._database()

    def commit(self) -> bool:
        """Übernimmt die Eingabe, wenn sie ein bekanntes Nuklid ist.

        Returns:
            ``True``, wenn ein gültiges Nuklid gewählt ist.
        """
        if not self.is_valid():
            return False
        text = self._variable.get()
        name = canonical_name(text)
        if name != text:
            self._variable.set(name)
        if name != self._committed:
            self._committed = name
            if self._on_change is not None:
                self._on_change()
        if self._on_edit is not None:
            self._on_edit()
        return True


class NuclidePicker(ttk.Frame):
    """Nuklid wählen: Eingabefeld mit Liste, Prüfzeichen und Knopf „Auswählen …“.

    Drei gleichwertige Wege, ein Nuklid für die Rechnung festzulegen:

    1. Namen eintippen (``P-32``, ``32p``, ``Tc-99m``) – er wird nach einer
       kurzen Pause, mit Enter oder beim Verlassen des Felds übernommen;
    2. mit ↓ die (beim Tippen gefilterte) Liste öffnen und anklicken;
    3. „Auswählen …“ öffnet die durchsuchbare Nuklidliste mit Halbwertszeit,
       Zerfallsart und Molmasse; „Übernehmen“ oder Doppelklick setzt das Nuklid.

    Rechts daneben zeigt ein Zeichen, ob der Text ein bekanntes Nuklid ist
    (✓) oder nicht (✗, mit Hinweis).

    Args:
        master: Übergeordnetes Widget.
        app: Hauptfenster (liefert ``db`` und den Auswahldialog).
        variable: Variable mit dem Namen des Nuklids.
        on_change: Wird nach jeder gültigen neuen Auswahl aufgerufen.
        purpose: Wofür das Nuklid gewählt wird (Titel des Auswahldialogs).
    """

    def __init__(self, master, app, variable: tk.StringVar,
                 on_change: Callable[[], None] | None = None, purpose: str = "",
                 width: int = 10) -> None:
        super().__init__(master)
        self.app = app
        self.variable = variable
        self.purpose = purpose
        self.combo = NuclideCombobox(self, lambda: app.db, variable, on_change=on_change,
                                     width=width, on_edit=self.update_mark)
        self.combo.pack(side="left")
        self.mark = ttk.Label(self, width=2, anchor="center")
        self.mark.pack(side="left", padx=(2, 0))
        self.button = ttk.Button(self, text=tr("Auswählen …"), command=self.browse)
        self.button.pack(side="left", padx=(4, 0))
        self.hint = ttk.Label(self, style="Muted.TLabel")
        self.hint.pack(side="left", padx=(6, 0))
        self.update_mark()

    def update_mark(self) -> None:
        """Zeigt ✓ bzw. ✗ samt Hinweis zum aktuellen Text."""
        text = self.variable.get().strip()
        if not text:
            self.mark.configure(text="", style="TLabel")
            self.hint.configure(text="", style="Muted.TLabel")
        elif self.combo.is_valid():
            self.mark.configure(text="✓", style="Ok.TLabel")
            self.hint.configure(text="", style="Muted.TLabel")
        else:
            self.mark.configure(text="✗", style="Warn.TLabel")
            self.hint.configure(text=tr("unbekannt"), style="Warn.TLabel")

    def refresh(self) -> None:
        """Liste neu füllen (nach Änderungen an der Datenbank)."""
        self.combo.refresh()
        self.update_mark()

    def commit(self) -> bool:
        """Übernimmt den Text, wenn er ein bekanntes Nuklid ist."""
        ok = self.combo.commit()
        self.update_mark()
        return ok

    def set(self, name: str) -> None:
        """Setzt ein Nuklid (z. B. aus dem Auswahldialog) und übernimmt es."""
        self.variable.set(name)
        self.combo.refresh()
        self.commit()

    def require(self) -> str:
        """Kanonischer Name des gewählten Nuklids – für Berechnungen.

        Raises:
            KeyError: mit verständlicher Meldung, wenn der Text kein bekanntes
                Nuklid ist.
        """
        if not self.commit():
            text = self.variable.get().strip()
            if not text:
                raise KeyError(tr("Bitte ein Nuklid wählen: Namen eintippen (z. B. P-32) oder "
                                  "„Auswählen …“."))
            raise KeyError(tr("„{text}“ ist kein Nuklid der Datenbank. Bitte den Namen prüfen "
                              "(z. B. P-32, 32p, Tc-99m), aus der Liste (↓) oder über "
                              "„Auswählen …“ wählen.", text=text))
        return canonical_name(self.variable.get())

    def browse(self) -> None:
        """Öffnet die durchsuchbare Nuklidliste zum Auswählen."""
        from .gui_nuclides import NuclideDialog
        NuclideDialog(self.app, pick=self.set, purpose=self.purpose,
                      initial=self.variable.get())
