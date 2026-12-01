"""Tests rund um die gebaute Fassung (ohne PyInstaller selbst aufzurufen)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_selftest_passes(capsys):
    from activity_partitioning.selftest import main
    assert main() == 0
    assert "Selbsttest bestanden" in capsys.readouterr().out


def test_packaging_files_present():
    for name in ("start.py", "make_icon.py", "activity-planner.png", "activity-planner.ico",
                 "activity-planner.svg"):
        assert (ROOT / "packaging" / name).is_file(), name
    assert (ROOT / "activity_partitioning" / "resources" / "icon.png").is_file()
    from PIL import Image
    with Image.open(ROOT / "packaging" / "activity-planner.ico") as ico:
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"])


def test_build_script_configuration():
    source = (ROOT / "build.py").read_text(encoding="utf-8")
    for needed in ("console=False", "console=True", 'CLI_NAME = "actpart-cli"',
                   "PIL._tkinter_finder", '"locales"', '"resources"', '"_docs"',
                   '"--collect-data", "nucdb"', 'collect_data_files("nucdb")', "-windows-x64",
                   '"--selftest"'):
        assert needed in source, needed
    assert '"--selftest"' in (ROOT / "packaging" / "start.py").read_text(encoding="utf-8")
    assert '"tkinter"' not in source.split("EXCLUDED")[1].split(")")[0]


def test_license_is_gpl():
    """NUCDB-INTEGRATION 1.8: alle Tools stehen unter der GPL."""
    assert "GNU GENERAL PUBLIC LICENSE" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert 'license = "GPL-3.0-or-later"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_no_own_nuclide_data():
    """Keine eigene Nukliddaten-Datei mehr im Paket (NUCDB-INTEGRATION 7)."""
    assert not (ROOT / "activity_partitioning" / "data").exists()
