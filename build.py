"""Baut den Aktivitäts-Planer als Programmpaket ohne Python (TOOL-SPEC 12).

    python build.py            Linux: ein AppImage, Windows: ein Ordner als Zip
    python build.py --ordner   Linux: Ordner statt AppImage, dazu als .tar.gz

Ergebnis in dist/:

* Linux:   ActivityPlanner-<version>-x86_64.AppImage
* Windows: ActivityPlanner-<version>-windows-x64.zip mit einem Ordner, darin
  ActivityPlanner.exe (Oberfläche, ohne Konsolenfenster) und actpart-cli.exe
  (Kommandozeile) – beide teilen sich dieselben Bibliotheken.

Gebaut wird immer für das System, auf dem das Skript läuft (Windows also nur
unter Windows, z. B. über GitHub Actions).  Vorher baut das Skript die
HTML-Dokumentation (tools/build_docs.py), damit Hilfe → Dokumentation offline
funktioniert.

Vorher einmalig:  pip install -e ".[build,docs]"
Für das AppImage zusätzlich appimagetool (siehe Fehlermeldung bzw. docs/Build.md).
Die Version steht nur in pyproject.toml.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "activity_partitioning"
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"
WORK = ROOT / "build"
APP_NAME = "ActivityPlanner"
ICON_NAME = "activity-planner"
WINDOWS = sys.platform == "win32"
APPIMAGETOOL_URL = "https://github.com/AppImage/appimagetool/releases"

# Nur, was das Programm sicher nicht braucht (Test- und Entwicklungspakete,
# die in der Entwicklungsumgebung installiert sind).  tkinter bleibt drin!
EXCLUDED = ("pytest", "scipy", "radioactivedecay", "pandas", "sympy", "networkx",
            "IPython", "PyQt5", "PyQt6", "PySide2", "PySide6", "PyInstaller")

# Dateien, die das Paket zur Laufzeit liest (Quelle relativ zum Paket -> Ziel).
# Die Nukliddatenbank kommt aus dem Paket nucdb (siehe --collect-data unten),
# _docs ist die gebaute HTML-Dokumentation (tools/build_docs.py).
DATA = ("locales", "resources", "_docs")

#: Name der Kommandozeilen-Fassung unter Windows (TOOL-SPEC 12.4).
CLI_NAME = "actpart-cli"

# Windows: eine Analyse, zwei Programme, ein gemeinsamer Ordner.
WINDOWS_SPEC = """# Von build.py erzeugt – nicht von Hand ändern.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

a = Analysis(
    [{script!r}],
    pathex=[{root!r}],
    datas={datas!r} + collect_data_files("nucdb"),
    hiddenimports={hidden!r} + collect_submodules("activity_partitioning"),
    excludes={excludes!r},
)
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name={app!r}, icon={icon!r},
          console=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name={cli!r}, icon={icon!r},
          console=True)
COLLECT(gui, cli, a.binaries, a.datas, name={folder!r})
"""

#: Module, die PyInstaller nicht selbst findet.
HIDDEN = (
    "matplotlib.backends.backend_tkagg",
    # von matplotlibs Tk-Werkzeugleiste dynamisch geladen, sonst Absturz beim Start
    "PIL._tkinter_finder",
    "PIL.ImageTk",
)

DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=Aktivitäts-Planer
Name[en]=Activity Planner
Comment=Radioaktive Aktivität auf Portionen und Zeitpunkte aufteilen, Zerfallsketten
Comment[en]=Split radioactive activity into portions and time points, decay chains
Exec={program}
Icon={icon}
Categories=Science;Education;Physics;
Terminal=false
"""

APP_RUN = """#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/{program}/{program}" "$@"
"""


def version() -> str:
    with open(ROOT / "pyproject.toml", "rb") as file:
        return tomllib.load(file)["project"]["version"]


def fail(message: str) -> None:
    print(f"\nFehler: {message}", file=sys.stderr)
    sys.exit(1)


def find_appimagetool() -> str | None:
    """Sucht appimagetool in $APPIMAGETOOL, im PATH oder als Datei in packaging/."""
    candidates = [os.environ.get("APPIMAGETOOL"), shutil.which("appimagetool")]
    candidates += sorted(str(p) for p in PACKAGING.glob("appimagetool*.AppImage"))
    return next((c for c in candidates if c and Path(c).is_file()), None)


def build_docs() -> None:
    """Baut die HTML-Dokumentation nach activity_partitioning/_docs."""
    try:
        import myst_parser  # noqa: F401
        import sphinx  # noqa: F401
    except ImportError:
        fail('Sphinx fehlt für die Dokumentation. Einmalig: pip install -e ".[docs]" '
             "(oder --ohne-doku)")
    print("\nDokumentation bauen …")
    if subprocess.run([sys.executable, str(ROOT / "tools" / "build_docs.py")]).returncode:
        fail("Die Dokumentation ließ sich nicht bauen (Warnungen gelten als Fehler).")


def data_folders() -> list[str]:
    """--add-data-Paare (Quelle, Ziel) für die vorhandenen Datenordner."""
    return [(str(PACKAGE / folder), f"activity_partitioning/{folder}") for folder in DATA
            if (PACKAGE / folder).exists()]


def pyinstaller():
    try:
        import PyInstaller.__main__
    except ImportError:
        fail('PyInstaller fehlt. Einmalig installieren mit: pip install -e ".[build]"')
    return PyInstaller.__main__


def run_pyinstaller_windows(program: str) -> Path:
    """Windows: Ordner mit ActivityPlanner.exe (GUI) und actpart-cli.exe."""
    run = pyinstaller()
    WORK.mkdir(parents=True, exist_ok=True)
    spec = WORK / "windows.spec"
    spec.write_text(WINDOWS_SPEC.format(
        script=str(PACKAGING / "start.py"), root=str(ROOT), datas=data_folders(),
        hidden=list(HIDDEN), excludes=list(EXCLUDED), app=APP_NAME, cli=CLI_NAME,
        icon=str(PACKAGING / f"{ICON_NAME}.ico"), folder=program), encoding="utf-8")
    run.run([str(spec), "--noconfirm", "--clean", "--distpath", str(DIST),
             "--workpath", str(WORK)])
    folder = DIST / program
    shutil.copy(ROOT / "LICENSE", folder / "LICENSE.txt")
    return folder


def run_pyinstaller(program: str) -> None:
    """Linux: ein Ordner (für das AppImage bzw. --ordner)."""
    run = pyinstaller()
    icon = PACKAGING / f"{ICON_NAME}.png"
    arguments = [
        str(PACKAGING / "start.py"),
        "--name", program,
        "--onedir",
        "--noconfirm",
        "--clean",
        "--icon", str(icon),
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(WORK),
        "--paths", str(ROOT),
        "--collect-submodules", "activity_partitioning",
        # NucDB: die Datenbank liegt als Paketdaten in nucdb/data/*.json und kommt
        # nur auf ausdrücklichen Wunsch mit (NUCDB-INTEGRATION 1.2)
        "--collect-data", "nucdb",
    ]
    for module in HIDDEN:
        arguments += ["--hidden-import", module]
    for source, target in data_folders():
        arguments += ["--add-data", f"{source}{os.pathsep}{target}"]
    for module in EXCLUDED:
        arguments += ["--exclude-module", module]
    run.run(arguments)
    shutil.copy(ROOT / "LICENSE", DIST / program / "LICENSE.txt")


def self_test(command: list[str], environment: dict[str, str] | None = None) -> None:
    """Startet das Ergebnis ohne Fenster mit --selftest."""
    print(f"\nSelbsttest: {' '.join(command)}")
    try:
        result = subprocess.run([*command, "--selftest"], env=environment, timeout=300)
    except subprocess.TimeoutExpired:
        fail("Der Selbsttest hängt.")
    if result.returncode != 0:
        fail(f"Der Selbsttest ist fehlgeschlagen (Rückgabewert {result.returncode}).")


def self_test_appimage(image: Path) -> None:
    """Erst normal über FUSE; ohne FUSE packt sich das AppImage selbst aus."""
    print(f"\nSelbsttest: {image}")
    try:
        normal = subprocess.run([str(image), "--selftest"], timeout=300)
    except subprocess.TimeoutExpired:
        fail("Der Selbsttest hängt.")
    if normal.returncode != 0:
        print("Zweiter Versuch ohne FUSE (das AppImage entpackt sich dafür kurz).")
        self_test([str(image)], {**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"})


def archive(folder: Path) -> Path:
    if WINDOWS:
        return Path(shutil.make_archive(str(DIST / f"{folder.name}-windows-x64"), "zip",
                                        DIST, folder.name))
    return Path(shutil.make_archive(str(DIST / f"{folder.name}-linux-x86_64"), "gztar",
                                    DIST, folder.name))


def build_appimage(program: str, tool: str) -> Path:
    appdir = WORK / "AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    (appdir / "usr" / "bin").mkdir(parents=True)
    shutil.move(DIST / program, appdir / "usr" / "bin" / program)
    (appdir / f"{ICON_NAME}.desktop").write_text(
        DESKTOP_ENTRY.format(program=program, icon=ICON_NAME), encoding="utf-8")
    shutil.copy(PACKAGING / f"{ICON_NAME}.png", appdir / f"{ICON_NAME}.png")
    shutil.copy(PACKAGING / f"{ICON_NAME}.png", appdir / ".DirIcon")
    app_run = appdir / "AppRun"
    app_run.write_text(APP_RUN.format(program=program), encoding="utf-8")
    app_run.chmod(0o755)
    target = DIST / f"{program}-x86_64.AppImage"
    environment = {**os.environ, "ARCH": "x86_64"}
    if subprocess.run([tool, str(appdir), str(target)], env=environment).returncode != 0:
        # appimagetool ist selbst ein AppImage und braucht ggf. ebenfalls FUSE
        environment["APPIMAGE_EXTRACT_AND_RUN"] = "1"
        if subprocess.run([tool, str(appdir), str(target)], env=environment).returncode != 0:
            fail("appimagetool ist fehlgeschlagen.")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ordner", action="store_true",
                        help="Linux: Ordner statt AppImage, zusätzlich als .tar.gz")
    parser.add_argument("--ohne-test", action="store_true",
                        help="den Selbsttest am Ende auslassen")
    parser.add_argument("--ohne-doku", action="store_true",
                        help="die HTML-Dokumentation nicht neu bauen (vorhandene wird mitgepackt)")
    args = parser.parse_args()

    if sys.platform == "darwin":
        fail("macOS wird nicht unterstützt (siehe docs/Build.md, Abschnitt macOS).")
    if not WINDOWS and sys.platform != "linux":
        fail("Gebaut werden kann unter Linux und Windows.")
    for icon in (f"{ICON_NAME}.png", f"{ICON_NAME}.ico"):
        if not (PACKAGING / icon).exists():
            fail(f"packaging/{icon} fehlt – erzeugen mit: python packaging/make_icon.py")

    program = f"{APP_NAME}-{version()}"
    appimage = not WINDOWS and not args.ordner
    tool = None
    if appimage:
        tool = find_appimagetool()
        if tool is None:
            fail(
                "appimagetool fehlt. Herunterladen von\n"
                f"  {APPIMAGETOOL_URL}\n"
                "die Datei appimagetool-x86_64.AppImage nach packaging/ legen und ausführbar\n"
                "machen (chmod +x), oder mit --ordner einen Ordner statt eines AppImage bauen."
            )
    if not args.ohne_doku:
        build_docs()

    for old in DIST.glob(f"{program}*"):
        shutil.rmtree(old) if old.is_dir() else old.unlink()

    if WINDOWS:
        folder = run_pyinstaller_windows(program)
        if not args.ohne_test:
            self_test([str(folder / f"{CLI_NAME}.exe")])
        result = archive(folder)
    else:
        run_pyinstaller(program)
        if args.ordner:
            folder = DIST / program
            if not args.ohne_test:
                self_test([str(folder / program)])
            result = archive(folder)
        else:
            result = build_appimage(program, tool)
            if not args.ohne_test:
                self_test_appimage(result)
    size = result.stat().st_size / 1e6
    print(f"\nFertig: {result.relative_to(ROOT)}  ({size:.0f} MB)")


if __name__ == "__main__":
    main()
