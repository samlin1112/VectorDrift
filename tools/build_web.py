"""Stage, build and (optionally) serve the browser version of Vector Drift.

Usage:
    python tools/build_web.py              # build into web-build/
    python tools/build_web.py --serve      # build, then serve on localhost:8000
    python tools/build_web.py --serve --port 8080

Requires ``pygbag`` (``python -m pip install pygbag``).  The staged sources
live in ``web/`` (ignored by git) and the publishable site in ``web-build/``.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import re
import shutil
import socketserver
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE = ROOT / "web"
OUT = ROOT / "web-build"
PYGBAG_OUT = STAGE / "build" / "web"
TITLE = "Vector Drift"
WIDTH, HEIGHT = 1280, 720


def stage():
    """Copy the desktop game into the pygbag app folder, leaving out dev files."""
    STAGE.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "main.py", STAGE / "app_main.py")
    shutil.copy2(ROOT / "assets" / "images" / "ships" / "daybreak.png", STAGE / "favicon.png")

    for folder in ("vector_drift", "assets"):
        dest = STAGE / folder
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(ROOT / folder, dest, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "*.pyo", ".DS_Store"))


def build():
    # The bundled audio is plain 16-bit PCM WAV, which SDL2_mixer plays in the
    # browser; pygbag's generic warning insists on OGG unless suppressed.
    cmd = [sys.executable, "-m", "pygbag", "--build",
           "--disable-sound-format-error",
           "--title", TITLE, "--width", str(WIDTH), "--height", str(HEIGHT),
           "web"]
    print("+", " ".join(cmd), flush=True)
    # pygbag reads main.py with the locale encoding; force UTF-8 on Windows.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)

    index = PYGBAG_OUT / "index.html"
    if not index.is_file():
        raise RuntimeError(f"pygbag did not produce {index}")

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(PYGBAG_OUT, OUT, ignore=shutil.ignore_patterns("web-cache"))

    # The 0.9.3 template points at a BrowserFS file its CDN no longer ships;
    # web/static/browserfs.min.js provides the no-op shim instead.  fit.js
    # keeps the 16:9 letterbox on any viewport / device pixel ratio.
    index = OUT / "index.html"
    html = index.read_text(encoding="utf-8")
    html = re.sub(r'<script src="[^"]*browserfs\.min\.js"></script>',
                  '<script src="browserfs.min.js"></script>', html)
    html = html.replace("background-color:powderblue;", "background-color:#070a1a;")
    html = html.replace("</body>", '<script src="fit.js"></script>\n</body>')
    index.write_text(html, encoding="utf-8")

    files = [p for p in OUT.rglob("*") if p.is_file()]
    total_mb = sum(p.stat().st_size for p in files) / (1024 * 1024)
    print(f"Web build ready: {OUT} ({len(files)} files, {total_mb:.1f} MB)")
    return files


def check(files):
    """Sanity-check the publishable build (equivalent of the usual web checks)."""
    errors = []
    names = {p.relative_to(OUT).as_posix() for p in files}
    for required in ("index.html", "favicon.png", "browserfs.min.js", "fit.js"):
        if required not in names:
            errors.append(f"missing {required}")
    if not any(n.endswith(".tar.gz") or n.endswith(".apk") for n in names):
        errors.append("missing game data archive (.tar.gz / .apk)")
    html = (OUT / "index.html").read_text(encoding="utf-8", errors="replace")
    for bad in ('href="/', 'src="/'):
        if bad in html:
            errors.append(f"absolute path {bad} in index.html")
    total_mb = sum(p.stat().st_size for p in files) / (1024 * 1024)
    if total_mb > 100:
        errors.append(f"build is {total_mb:.1f} MB (aim < 100 MB)")
    if errors:
        raise RuntimeError("web build check failed:\n - " + "\n - ".join(errors))


def serve(port):
    """Serve web-build using pygbag's server, which proxies runtime wheels/JS."""
    from pygbag import testserver

    testserver.AUTO_REBUILD = False
    testserver.CACHE = STAGE / "build" / "web-cache"
    testserver.CACHE.mkdir(parents=True, exist_ok=True)
    testserver.CDN = "https://pygame-web.github.io"
    testserver.PROXY = f"http://localhost:{port}/"
    testserver.BCDN = testserver.CDN.encode("utf-8")
    testserver.BPROXY = testserver.PROXY.encode("utf-8")
    print(f"Serving {OUT} at http://localhost:{port}/  (Ctrl+C to stop)", flush=True)
    handler = functools.partial(testserver.CodeHandler, directory=str(OUT))
    testserver.code_server(HandlerClass=handler, port=port, bind="localhost")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="serve web-build after building")
    parser.add_argument("--port", type=int, default=8000, help="local server port (default 8000)")
    parser.add_argument("--skip-build", action="store_true", help="serve an existing web-build")
    args = parser.parse_args()
    if not args.skip_build:
        stage()
        check(build())
    if args.serve:
        serve(args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
