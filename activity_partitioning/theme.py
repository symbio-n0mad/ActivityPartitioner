"""Farbschema der Oberfläche: Hell, Dunkel oder wie das Betriebssystem (System).

Alle Farben der Oberfläche kommen aus den Paletten dieses Moduls
(TOOL-SPEC 9.5–9.7).  :func:`apply` setzt sie für

* die ttk-Widgets über das Theme ``clam`` und eigene Stile
  (``Muted.TLabel`` für Hinweise, ``Warn.TLabel`` für Warnungen,
  ``Ok.TLabel`` für Bestätigungen),
* die reinen Tk-Widgets (Textfelder, Menüs, die Werkzeugleiste der Diagramme,
  aufklappende Listen der Auswahlfelder) und
* die eingebetteten Diagramme (:func:`activity_partitioning.plotting.use_dark`).

Gespeicherte Diagramme bleiben unabhängig vom Schema druckfreundlich hell.

Die Wahl (``light``, ``dark``, ``system``) steht in den Einstellungen;
die Umgebungsvariable ``ACTPART_THEME`` übersteuert sie.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from .i18n import N_, settings_path

#: Wählbare Schemata: Schlüssel -> Beschriftung (übersetzt mit ``tr``).
MODES = {"system": N_("System"), "light": N_("Hell"), "dark": N_("Dunkel")}


@dataclass(frozen=True)
class Palette:
    """Farben eines Schemas."""

    bg: str            # Fensterhintergrund
    panel: str         # Ergebnis- und Textflächen
    field: str         # Eingabefelder, Listen
    fg: str            # Text
    muted: str         # Hinweise
    disabled: str      # ausgegraute Texte
    warn: str          # Warnungen, Fehler
    ok: str            # Bestätigungen
    accent: str        # Fokus, Hervorhebung
    border: str
    button: str
    hover: str
    pressed: str
    select_bg: str
    select_fg: str


LIGHT = Palette(
    bg="#ecebe7", panel="#f7f6f3", field="#ffffff", fg="#1b1b1a", muted="#55544f",
    disabled="#9a9892", warn="#c62828", ok="#1b7f3b", accent="#2a78d6", border="#bdbab3",
    button="#e2e0db", hover="#d6d3cc", pressed="#c9c6be", select_bg="#cfe0f6",
    select_fg="#0b0b0b",
)

DARK = Palette(
    bg="#1f1f1e", panel="#262625", field="#2c2c2a", fg="#e6e5e1", muted="#a9a7a0",
    disabled="#6c6b66", warn="#ff7070", ok="#5fd38a", accent="#5b9cf0", border="#4a4944",
    button="#33332f", hover="#3d3d39", pressed="#484843", select_bg="#2f4f78",
    select_fg="#ffffff",
)

_current = LIGHT


def palette() -> Palette:
    """Die gerade aktive Palette."""
    return _current


# --------------------------------------------------------------------------
# Einstellung
# --------------------------------------------------------------------------

def saved_mode() -> str:
    """Gewähltes Schema (``ACTPART_THEME``, sonst Einstellung, sonst ``system``)."""
    env = (os.environ.get("ACTPART_THEME") or "").strip().lower()
    if env in MODES:
        return env
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            value = json.load(fh).get("theme")
    except (OSError, ValueError, AttributeError):
        value = None
    return value if value in MODES else "system"


def save_mode(mode: str) -> None:
    """Speichert das Schema als Voreinstellung."""
    if mode not in MODES:
        raise ValueError(mode)
    path = settings_path()
    data = {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        pass
    data["theme"] = mode
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def system_prefers_dark() -> bool:
    """Ist im Betriebssystem ein dunkles Schema eingestellt?  Im Zweifel ``False``."""
    try:
        if sys.platform.startswith("win"):
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                 capture_output=True, text=True, timeout=2)
            return "dark" in out.stdout.lower()
        gtk = os.environ.get("GTK_THEME", "")
        if gtk:
            return "dark" in gtk.lower()
        for key in ("color-scheme", "gtk-theme"):
            out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", key],
                                 capture_output=True, text=True, timeout=2)
            if out.returncode == 0 and "dark" in out.stdout.lower():
                return True
        kde = os.path.expanduser("~/.config/kdeglobals")
        if os.path.exists(kde):
            with open(kde, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.startswith("ColorScheme="):
                        return "dark" in line.lower()
    except (OSError, ValueError, subprocess.SubprocessError, ImportError):
        pass
    return False


def is_dark(mode: str) -> bool:
    """Ob ein Schema (``light``/``dark``/``system``) dunkel dargestellt wird."""
    return mode == "dark" or (mode == "system" and system_prefers_dark())


# --------------------------------------------------------------------------
# Anwenden
# --------------------------------------------------------------------------

def apply(root: tk.Misc, mode: str) -> Palette:
    """Setzt das Schema für das ganze Programm (ttk-Stile, Tk-Widgets, Diagramme).

    Args:
        root: Das Hauptfenster.
        mode: ``light``, ``dark`` oder ``system``.

    Returns:
        Die aktive Palette.
    """
    global _current
    _current = DARK if is_dark(mode) else LIGHT
    _style(root, _current)
    _options(root, _current)
    recolor(root)
    from .plotting import use_dark
    use_dark(_current is DARK)
    return _current


def _style(root: tk.Misc, p: Palette) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=p.bg, foreground=p.fg, fieldbackground=p.field,
                    bordercolor=p.border, lightcolor=p.bg, darkcolor=p.bg, troughcolor=p.panel,
                    selectbackground=p.select_bg, selectforeground=p.select_fg,
                    insertcolor=p.fg, arrowcolor=p.fg, focuscolor=p.accent)
    style.map(".", background=[("disabled", p.bg)], foreground=[("disabled", p.disabled)])
    for name in ("TEntry", "TSpinbox"):
        style.configure(name, fieldbackground=p.field, foreground=p.fg, insertcolor=p.fg,
                        lightcolor=p.field, darkcolor=p.field, bordercolor=p.border)
        style.map(name, fieldbackground=[("disabled", p.bg), ("readonly", p.panel)],
                  foreground=[("disabled", p.disabled)],
                  bordercolor=[("focus", p.accent)], lightcolor=[("focus", p.accent)])
    style.configure("TCombobox", fieldbackground=p.field, foreground=p.fg, background=p.button,
                    arrowcolor=p.fg, lightcolor=p.field, darkcolor=p.field, insertcolor=p.fg)
    style.map("TCombobox", fieldbackground=[("disabled", p.bg), ("readonly", p.field)],
              foreground=[("disabled", p.disabled)],
              selectbackground=[("readonly", p.field)], selectforeground=[("readonly", p.fg)],
              background=[("active", p.hover), ("pressed", p.pressed)],
              bordercolor=[("focus", p.accent)], arrowcolor=[("disabled", p.disabled)])
    style.configure("TButton", background=p.button, foreground=p.fg, bordercolor=p.border,
                    lightcolor=p.button, darkcolor=p.button)
    style.map("TButton", background=[("disabled", p.bg), ("pressed", p.pressed),
                                     ("active", p.hover)],
              lightcolor=[("pressed", p.pressed), ("active", p.hover)],
              darkcolor=[("pressed", p.pressed), ("active", p.hover)],
              foreground=[("disabled", p.disabled)])
    style.configure("Accent.TButton", background=p.accent, foreground="#ffffff",
                    lightcolor=p.accent, darkcolor=p.accent, bordercolor=p.accent)
    style.map("Accent.TButton", background=[("disabled", p.bg), ("pressed", p.pressed),
                                            ("active", p.select_bg)],
              foreground=[("disabled", p.disabled), ("active", p.select_fg)])
    style.configure("TMenubutton", background=p.button, foreground=p.fg, arrowcolor=p.fg)
    style.map("TMenubutton", background=[("active", p.hover)])
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(name, background=p.bg, foreground=p.fg, indicatorbackground=p.field,
                        indicatorforeground=p.fg, upperbordercolor=p.border,
                        lowerbordercolor=p.border)
        style.map(name, background=[("active", p.bg)],
                  indicatorbackground=[("disabled", p.bg), ("pressed", p.hover),
                                       ("selected", p.field)],
                  foreground=[("disabled", p.disabled)])
    style.configure("TNotebook", background=p.bg, bordercolor=p.border, lightcolor=p.bg,
                    darkcolor=p.bg)
    style.configure("TNotebook.Tab", background=p.button, foreground=p.fg, bordercolor=p.border,
                    lightcolor=p.button, padding=(10, 3))
    style.map("TNotebook.Tab", background=[("selected", p.panel), ("active", p.hover)],
              lightcolor=[("selected", p.panel)], expand=[("selected", (1, 1, 1, 0))])
    style.configure("Treeview", background=p.field, fieldbackground=p.field, foreground=p.fg,
                    bordercolor=p.border, lightcolor=p.field, darkcolor=p.field)
    style.map("Treeview", background=[("selected", p.select_bg)],
              foreground=[("selected", p.select_fg)])
    style.configure("Treeview.Heading", background=p.button, foreground=p.fg,
                    bordercolor=p.border, lightcolor=p.button, darkcolor=p.button)
    style.map("Treeview.Heading", background=[("active", p.hover)])
    style.configure("TLabelframe", background=p.bg, bordercolor=p.border, lightcolor=p.bg,
                    darkcolor=p.bg)
    style.configure("TLabelframe.Label", background=p.bg, foreground=p.fg)
    style.configure("TPanedwindow", background=p.bg)
    style.configure("Sash", sashthickness=6, gripcount=0, background=p.bg)
    style.configure("TScrollbar", background=p.button, troughcolor=p.bg, bordercolor=p.bg,
                    arrowcolor=p.fg, lightcolor=p.button, darkcolor=p.button)
    style.map("TScrollbar", background=[("active", p.hover)])
    style.configure("Muted.TLabel", foreground=p.muted)
    style.configure("Warn.TLabel", foreground=p.warn)
    style.configure("Ok.TLabel", foreground=p.ok)
    style.configure("Status.TLabel", foreground=p.fg, background=p.bg)
    style.configure("StatusWarn.TLabel", foreground=p.warn, background=p.bg)
    style.configure("Result.TLabel", foreground=p.fg, font=("TkDefaultFont", 10, "bold"))


def _options(root: tk.Misc, p: Palette) -> None:
    """Voreinstellungen für Tk-Widgets, die erst später entstehen."""
    for pattern, value in (
            ("*TCombobox*Listbox.background", p.field), ("*TCombobox*Listbox.foreground", p.fg),
            ("*TCombobox*Listbox.selectBackground", p.select_bg),
            ("*TCombobox*Listbox.selectForeground", p.select_fg),
            ("*Menu.background", p.panel), ("*Menu.foreground", p.fg),
            ("*Menu.activeBackground", p.select_bg), ("*Menu.activeForeground", p.select_fg),
            ("*Menu.selectColor", p.fg), ("*Text.background", p.panel),
            ("*Text.foreground", p.fg), ("*Toplevel.background", p.bg)):
        root.option_add(pattern, value, "interactive")


def recolor(widget: tk.Misc) -> None:
    """Färbt die reinen Tk-Widgets unterhalb von ``widget`` nach der aktiven Palette.

    Neue Fenster (Dialoge) rufen das nach ihrem Aufbau auf.
    """
    p = _current
    cls = widget.winfo_class()
    try:
        if cls in ("Tk", "Toplevel", "Frame"):
            widget.configure(background=p.bg)
        elif cls == "Text":
            widget.configure(background=p.panel, foreground=p.fg, insertbackground=p.fg,
                             selectbackground=p.select_bg, selectforeground=p.select_fg,
                             highlightbackground=p.bg, highlightcolor=p.accent)
        elif cls == "Listbox":
            widget.configure(background=p.field, foreground=p.fg, selectbackground=p.select_bg,
                             selectforeground=p.select_fg, highlightbackground=p.bg)
        elif cls == "Canvas":
            widget.configure(background=p.panel, highlightbackground=p.bg)
        elif cls == "Menu":
            widget.configure(background=p.panel, foreground=p.fg, activebackground=p.select_bg,
                             activeforeground=p.select_fg, selectcolor=p.fg,
                             disabledforeground=p.disabled)
        elif cls in ("Label", "Button", "Checkbutton", "Radiobutton"):
            # z. B. die Werkzeugleiste der Diagramme (matplotlib)
            widget.configure(background=p.bg, foreground=p.fg, activebackground=p.hover,
                             activeforeground=p.fg, highlightbackground=p.bg)
            if cls == "Checkbutton":
                widget.configure(selectcolor=p.button)
        elif cls == "TCombobox":
            popdown = widget.tk.call("ttk::combobox::PopdownWindow", widget)
            widget.tk.call(f"{popdown}.f.l", "configure", "-background", p.field,
                           "-foreground", p.fg, "-selectbackground", p.select_bg,
                           "-selectforeground", p.select_fg)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        recolor(child)
