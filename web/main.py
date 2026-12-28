"""Vector Drift — browser entry point (pygbag / WebAssembly).

This module is staged together with ``app_main.py`` (a copy of the desktop
``main.py``), ``vector_drift/`` and ``assets/`` by ``tools/build_web.py``.
Run ``python tools/build_web.py --serve`` to build and play locally.
"""

import asyncio
import os
import sys

# pygbag runs this file from the unpacked game directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from vector_drift import web as web_runtime  # noqa: E402 - must precede game imports

import pygame  # noqa: E402
import app_main as game_main  # noqa: E402 - staged copy of the desktop entry point

SAVE_SYNC_INTERVAL_S = 0.5


async def _save_sync():
    """Mirror ~/.vector_drift into localStorage while the game runs."""
    while True:
        await asyncio.sleep(SAVE_SYNC_INTERVAL_S)
        web_runtime.sync_saves()


async def main():
    # Run inside the live asyncio loop: pygbag's import hook may need to
    # resolve dependencies asynchronously while patching the solver modules.
    await asyncio.sleep(0)
    web_runtime.install()
    web_runtime.register_unload_sync()
    try:
        manager, game_display, clock, fps = game_main.setup_game(allow_account=False)
    except RuntimeError as exc:
        print("[ERROR] Web display setup failed:", exc)
        return

    resize_events = {pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED}
    sync_display = getattr(game_display, "sync", None)
    sync_task = asyncio.create_task(_save_sync())
    try:
        while manager.running:
            if not game_main.frame_one(manager, game_display, clock, fps,
                                       resize_events, sync_display):
                break
            # Required by pygbag: let the browser process input and paint.
            await asyncio.sleep(0)
    finally:
        sync_task.cancel()
        web_runtime.sync_saves()
        manager.live_resize.close()
        pygame.quit()


asyncio.run(main())
