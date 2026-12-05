"""Reprodutor simples do áudio da sessão, com posição exata para destacar o texto.

Velocidades diferentes de 1x usam WSOLA (alongamento de tempo por sobreposição de trechos semelhantes):
a fala fica mais lenta ou mais rápida sem mudar o tom da voz."""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from . import SAMPLE_RATE
from .wavfile import read_wav


WSOLA_N = 512          # tamanho do trecho (32 ms a 16 kHz)
WSOLA_HOP = WSOLA_N // 2
WSOLA_TOL = 160        # busca do melhor encaixe: ±10 ms
_WINDOW = np.hanning(WSOLA_N + 1)[:-1].astype(np.float32)   # janela periódica: soma 1 com 50% de sobreposição


class _Wsola:
    """Gera a saída em blocos de WSOLA_HOP amostras, avançando `speed` × WSOLA_HOP na entrada."""

    def __init__(self, pos: int):
        self.pos = float(pos)        # posição de análise na entrada (amostras)
        self.natural = None          # continuação natural do último trecho (alvo da busca)
        self.ola = np.zeros(WSOLA_N, dtype=np.float32)
        self.out = np.zeros(0, dtype=np.float32)

    def produce(self, data: np.ndarray, speed: float, frames: int) -> np.ndarray:
        while len(self.out) < frames:
            nominal = int(self.pos)
            if nominal >= len(data):
                break
            start = nominal
            if self.natural is not None:
                lo = max(0, nominal - WSOLA_TOL)
                region = data[lo:nominal + WSOLA_TOL + WSOLA_N]
                if len(region) >= WSOLA_N:
                    corr = np.correlate(region, self.natural, "valid")
                    start = lo + int(np.argmax(corr))
            frame = data[start:start + WSOLA_N]
            if len(frame) < WSOLA_N:
                frame = np.pad(frame, (0, WSOLA_N - len(frame)))
            self.ola += frame * _WINDOW
            self.out = np.concatenate([self.out, self.ola[:WSOLA_HOP]])
            self.ola = np.concatenate([self.ola[WSOLA_HOP:], np.zeros(WSOLA_HOP, dtype=np.float32)])
            nat = data[start + WSOLA_HOP:start + WSOLA_HOP + WSOLA_N]
            self.natural = nat if len(nat) == WSOLA_N else None
            self.pos += WSOLA_HOP * speed
        chunk, self.out = self.out[:frames], self.out[frames:]
        return chunk


class Player:
    def __init__(self):
        self._data = np.zeros(0, dtype=np.float32)
        self._pos = 0
        self._playing = False
        self._stream = None
        self._lock = threading.Lock()
        self.path: Path | None = None
        self.speed = 1.0
        self._ts: _Wsola | None = None        # estado do alongamento de tempo (velocidade ≠ 1x)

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
            self._ts = None

    def _callback(self, outdata, frames, t, status):
        with self._lock:
            speed = self.speed
            if abs(speed - 1.0) < 1e-3:
                self._ts = None
                chunk = self._data[self._pos:self._pos + frames]
                self._pos += len(chunk)
            else:
                if self._ts is None:
                    self._ts = _Wsola(self._pos)
                chunk = self._ts.produce(self._data, speed, frames)
                self._pos = min(len(self._data), int(self._ts.pos))
            at_end = self._pos >= len(self._data) and len(chunk) < frames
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
        self._ts = None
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
