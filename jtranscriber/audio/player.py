"""Reprodutor simples do áudio da sessão, com posição exata para destacar o texto."""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from . import SAMPLE_RATE
from .wavfile import read_wav


class Player:
    def __init__(self):
        self._data = np.zeros(0, dtype=np.float32)
        self._pos = 0
        self._playing = False
        self._stream = None
        self._lock = threading.Lock()
        self.path: Path | None = None
        self.speed = 1.0

    def load(self, path: Path) -> None:
        """(Re)carrega o arquivo mantendo a posição — útil durante gravação."""
        self.path = Path(path)
        data = read_wav(self.path) if self.path.exists() else np.zeros(0, dtype=np.float32)
        with self._lock:
            self._data = data
            self._pos = min(self._pos, len(data))

    @property
    def duration(self) -> float:
        return len(self._data) / SAMPLE_RATE

    @property
    def position(self) -> float:
        return self._pos / SAMPLE_RATE

    @property
    def playing(self) -> bool:
        return self._playing

    def seek(self, seconds: float) -> None:
        with self._lock:
            self._pos = int(max(0.0, min(seconds, self.duration)) * SAMPLE_RATE)

    def _callback(self, outdata, frames, t, status):
        with self._lock:
            n_src = int(round(frames * self.speed))
            chunk = self._data[self._pos:self._pos + n_src]
            self._pos += len(chunk)
            at_end = self._pos >= len(self._data)
        if self.speed != 1.0 and len(chunk) > 1:
            chunk = np.interp(np.linspace(0, len(chunk) - 1, frames), np.arange(len(chunk)), chunk)
        out = np.zeros(frames, dtype=np.float32)
        out[: min(frames, len(chunk))] = chunk[:frames]
        outdata[:, 0] = out
        if at_end:
            self._playing = False
            import sounddevice as sd
            raise sd.CallbackStop

    def play(self) -> None:
        import sounddevice as sd
        if self._playing:
            return
        if self._pos >= len(self._data):
            self._pos = 0
        self._close_stream()
        self._playing = True
        self._stream = sd.OutputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                       callback=self._callback, blocksize=800)
        self._stream.start()

    def pause(self) -> None:
        self._playing = False
        self._close_stream()

    def _close_stream(self):
        s, self._stream = self._stream, None
        if s:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
