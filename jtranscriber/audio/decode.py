"""Extrai o áudio de qualquer arquivo de áudio ou vídeo (via PyAV/FFmpeg) como float32 mono 16 kHz."""
from __future__ import annotations

import numpy as np

from . import SAMPLE_RATE


def decode_file(path: str, progress=None) -> np.ndarray:
    """Decodifica a primeira faixa de áudio do arquivo. `progress(fração)` é chamado de vez em quando."""
    import av

    with av.open(str(path), mode="r") as container:
        if not container.streams.audio:
            raise RuntimeError("no audio stream")
        stream = container.streams.audio[0]
        stream.thread_type = "AUTO"
        total = float(container.duration or 0) / av.time_base if container.duration else 0.0
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        parts: list[np.ndarray] = []
        n = 0
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                arr = out.to_ndarray().reshape(-1)
                parts.append(arr)
                n += len(arr)
            if progress and total and len(parts) % 200 == 0:
                progress(min(1.0, n / SAMPLE_RATE / total))
        for out in resampler.resample(None):
            parts.append(out.to_ndarray().reshape(-1))
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(parts).astype(np.float32) / 32768.0
