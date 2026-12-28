"""Desktop-side checks for the browser compatibility layer."""

import base64
import json
import statistics
import wave

from vector_drift import audio, config, web
from vector_drift.solver.benchmark import _pstdev


def test_web_helpers_are_noops_on_desktop():
    assert web.is_web() is False
    assert web.sync_saves() is False
    assert web.restore_saves() == 0
    assert web.register_unload_sync() is None
    web.install()  # must not touch threading or environment on desktop


def test_save_snapshot_and_restore_roundtrip(monkeypatch, tmp_path):
    class _Storage:
        def __init__(self):
            self.data = {}

        def getItem(self, key):
            return self.data.get(key, "")

        def setItem(self, key, value):
            self.data[key] = value

    storage = _Storage()
    folder = tmp_path / ".vector_drift"
    folder.mkdir()
    (folder / "guest_profile.json").write_text('{"money": 40}', encoding="utf-8")

    monkeypatch.setattr(web, "IS_WEB", True)
    monkeypatch.setattr(web, "save_dir", lambda: folder)
    monkeypatch.setattr(web, "_local_storage", lambda: storage)

    assert web.sync_saves() is True
    snapshot = json.loads(storage.getItem(web.STORAGE_KEY))
    assert base64.b64decode(snapshot["guest_profile.json"]) == b'{"money": 40}'

    # Restore into an empty directory (simulating a fresh browser session).
    (folder / "guest_profile.json").unlink()
    assert web.restore_saves() == 1
    assert (folder / "guest_profile.json").read_text(encoding="utf-8") == '{"money": 40}'


def test_wav_duration_matches_stdlib_wave():
    path = config.ASSETS_DIR / "sounds" / "click.wav"
    with wave.open(str(path), "rb") as handle:
        expected = handle.getnframes() / handle.getframerate()
    assert abs(audio._wav_duration(path) - expected) < 0.01


def test_pstdev_matches_stdlib():
    values = [1.0, 0.0, 1.0, 0.5]
    assert abs(_pstdev(values) - statistics.pstdev(values)) < 1e-12
    assert _pstdev([]) == 0.0
