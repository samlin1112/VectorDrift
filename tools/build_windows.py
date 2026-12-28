"""Build a portable Windows download of Vector Drift with PyInstaller.

Usage:
    python -m pip install pyinstaller
    python tools/build_windows.py

Produces ``dist/VectorDrift-Windows.zip`` with ``VectorDrift.exe`` at the zip
root, plus the bundled ``assets/`` and PyInstaller runtime (no installer, no
Python installation needed on the player's machine).  The zip contents can be
uploaded directly to itch.io (Downloadable / Windows channel) or attached to a
GitHub Release.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
WORK = ROOT / "build" / "pyinstaller"
APP = DIST / "VectorDrift"
ZIP = DIST / "VectorDrift-Windows.zip"
README = """Vector Drift - Windows edition

1. Extract this zip anywhere.
2. Double-click VectorDrift.exe. No Python installation is required.
3. All progress is saved in your user folder (~/.vector_drift).

Controls: Enter to launch, Esc to pause, Ctrl+M to mute.
"""

README_PATH = ROOT / "build" / "windows_readme.txt"


def build(console: bool = False) -> Path:
    if sys.platform != "win32":
        raise SystemExit("Windows builds must be created on Windows (PyInstaller cannot cross-compile).")
    DIST.mkdir(exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    README_PATH.parent.mkdir(parents=True, exist_ok=True)
    README_PATH.write_text(README, encoding="utf-8")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir",
        "--console" if console else "--windowed",
        "--name", "VectorDrift",
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(WORK),
        str(ROOT / "main.py"),
    ]
    print("+", " ".join(cmd), flush=True)
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)

    exe = APP / "VectorDrift.exe"
    if not exe.is_file():
        raise RuntimeError(f"PyInstaller did not produce {exe}")
    (APP / "README.txt").write_text(README, encoding="utf-8")

    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(APP.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(APP).as_posix())

    files = [p for p in APP.rglob("*") if p.is_file()]
    size_mb = sum(p.stat().st_size for p in files) / (1024 * 1024)
    zip_mb = ZIP.stat().st_size / (1024 * 1024)
    print(f"Windows build ready: {APP} ({len(files)} files, {size_mb:.1f} MB)")
    print(f"Downloadable zip: {ZIP} ({zip_mb:.1f} MB)")
    return ZIP


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--console", action="store_true",
                        help="keep a console window (for debugging startup errors)")
    raise SystemExit(build(parser.parse_args().console) and 0)
