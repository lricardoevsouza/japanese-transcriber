"""WAV PCM16 mono que pode ser reaberto para continuar gravando (sessões retomadas).

O cabeçalho é atualizado a cada escrita, então o arquivo é sempre válido
mesmo se o programa for fechado abruptamente.
"""
from __future__ import annotations

import struct
import threading
from pathlib import Path

import numpy as np

from . import SAMPLE_RATE

HEADER_SIZE = 44


def _header(n_bytes: int, sr: int = SAMPLE_RATE) -> bytes:
    return (
        b"RIFF" + struct.pack("<I", 36 + n_bytes) + b"WAVE"
        + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16)
        + b"data" + struct.pack("<I", n_bytes)
    )


class AppendableWav:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        if not self.path.exists() or self.path.stat().st_size < HEADER_SIZE:
            with open(self.path, "wb") as f:
                f.write(_header(0))
        self._f = open(self.path, "r+b")
        self._f.seek(0, 2)
        size = self._f.tell()
        self._data_bytes = size - HEADER_SIZE
        if self._data_bytes % 2:
            self._data_bytes -= 1
            self._f.truncate(HEADER_SIZE + self._data_bytes)
            self._f.seek(0, 2)

    @property
    def frames(self) -> int:
        return self._data_bytes // 2

    @property
    def duration(self) -> float:
        return self.frames / SAMPLE_RATE

    def write(self, samples: np.ndarray) -> None:
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
        with self._lock:
            if self._f.closed:
                return
            self._f.seek(0, 2)
            self._f.write(pcm)
            self._data_bytes += len(pcm)
            self._f.seek(0)
            self._f.write(_header(self._data_bytes))
            self._f.flush()

    def close(self) -> None:
        with self._lock:
            if not self._f.closed:
                self._f.close()


def read_wav(path: Path) -> np.ndarray:
    """Lê o WAV gerado por AppendableWav como float32 mono."""
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) <= HEADER_SIZE:
        return np.zeros(0, dtype=np.float32)
    data = raw[HEADER_SIZE:]
    data = data[: len(data) // 2 * 2]
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
