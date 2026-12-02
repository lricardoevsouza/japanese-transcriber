"""Captura de áudio: áudio do sistema (macOS/Windows) ou um dispositivo de entrada.

Todas as fontes entregam blocos float32 mono a 16 kHz para um callback.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
from typing import Callable

import numpy as np

from . import SAMPLE_RATE
from ..paths import resource_path
from ..i18n import t as tr

Callback = Callable[[np.ndarray], None]
log = logging.getLogger(__name__)


class CaptureError(RuntimeError):
    pass


def to_mono_16k(data: np.ndarray, sr: int, channels: int) -> np.ndarray:
    x = np.asarray(data, dtype=np.float32)
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    if sr == SAMPLE_RATE or len(x) == 0:
        return x
    ratio = sr / SAMPLE_RATE
    if abs(ratio - round(ratio)) < 1e-6 and ratio >= 1:
        r = int(round(ratio))
        n = len(x) // r * r
        return x[:n].reshape(-1, r).mean(axis=1)
    n_out = int(len(x) / ratio)
    if n_out <= 0:
        return np.zeros(0, dtype=np.float32)
    return np.interp(np.arange(n_out) * ratio, np.arange(len(x)), x).astype(np.float32)


class AudioSource:
    name = "?"

    def start(self, cb: Callback, on_error: Callable[[str], None]) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


# ---------------------------------------------------------------- macOS
class MacSystemAudio(AudioSource):
    name = "Áudio do sistema"

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self._threads: list[threading.Thread] = []

    @staticmethod
    def helper_path() -> str:
        for p in (resource_path("bin", "jt_audiocap"), resource_path("native", "macos", "jt_audiocap")):
            if p.exists():
                return str(p)
        raise CaptureError(tr(
            "Ajudante de captura (jt_audiocap) não encontrado. Rode ./run.sh setup "
            "ou compile native/macos/jt_audiocap.swift."))

    def start(self, cb, on_error):
        helper = self.helper_path()
        log.info("iniciando ajudante %s", helper)
        self.proc = subprocess.Popen(
            [helper], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        proc = self.proc

        def reader():
            chunk = 1600 * 4  # 100 ms
            buf = b""
            first = True
            while True:
                data = proc.stdout.read1(chunk) if hasattr(proc.stdout, "read1") else proc.stdout.read(chunk)
                if not data:
                    log.info("ajudante encerrou (código %s)", proc.poll())
                    break
                if first:
                    first = False
                    log.info("primeiros dados de áudio recebidos do ajudante")
                buf += data
                n = len(buf) // 4 * 4
                if n:
                    cb(np.frombuffer(buf[:n], dtype="<f4").copy())
                    buf = buf[n:]

        def err_reader():
            for line in proc.stderr:
                msg = line.decode("utf-8", "replace").strip()
                log.info("jt_audiocap: %s", msg)
                if msg.startswith("PERMISSION"):
                    on_error(tr(
                        "Sem permissão para capturar o áudio do sistema.\n\n"
                        "Abra Ajustes do Sistema → Privacidade e Segurança → "
                        "Gravação de Tela e Áudio do Sistema, habilite o Japanese Transcriber "
                        "e reinicie o app.") + "\n\n" + msg)
                elif msg.startswith(("STOPPED", "START_FAILED", "NO_DISPLAY")) and self.proc is proc:
                    on_error(tr("Falha na captura de áudio do sistema:") + " " + msg)

        for fn in (reader, err_reader):
            t = threading.Thread(target=fn, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        p, self.proc = self.proc, None
        if p:
            try:
                p.stdin.close()
            except Exception:
                pass
            try:
                p.terminate()
                p.wait(timeout=2)
            except Exception:
                p.kill()


# ---------------------------------------------------------------- Windows
class WindowsLoopback(AudioSource):
    name = "Áudio do sistema"

    def __init__(self):
        self._pa = None
        self._stream = None

    def start(self, cb, on_error):
        try:
            import pyaudiowpatch as pyaudio
        except ImportError as e:
            raise CaptureError(tr("pyaudiowpatch não instalado")) from e
        pa = pyaudio.PyAudio()
        try:
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError as e:
            pa.terminate()
            raise CaptureError(tr("WASAPI não disponível neste sistema.")) from e
        spk = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if not spk.get("isLoopbackDevice"):
            found = None
            for lb in pa.get_loopback_device_info_generator():
                if spk["name"] in lb["name"]:
                    found = lb
                    break
            if found is None:
                pa.terminate()
                raise CaptureError(tr("Dispositivo de loopback não encontrado para:") + " " + spk["name"])
            spk = found
        channels = int(spk["maxInputChannels"]) or 2
        sr = int(spk["defaultSampleRate"])
        log.info("WASAPI loopback: %s (%d canais, %d Hz)", spk["name"], channels, sr)

        def callback(in_data, frame_count, time_info, status):
            try:
                x = np.frombuffer(in_data, dtype=np.float32)
                cb(to_mono_16k(x, sr, channels))
            except Exception:
                pass
            return (None, pyaudio.paContinue)

        self._pa = pa
        self._stream = pa.open(
            format=pyaudio.paFloat32, channels=channels, rate=sr, input=True,
            input_device_index=spk["index"], frames_per_buffer=int(sr * 0.1),
            stream_callback=callback,
        )
        self._stream.start_stream()

    def stop(self):
        s, self._stream = self._stream, None
        if s:
            try:
                s.stop_stream()
                s.close()
            except Exception:
                pass
        if self._pa:
            self._pa.terminate()
            self._pa = None


# ---------------------------------------------------------------- Entrada (microfone, BlackHole, VB-Cable…)
class InputDevice(AudioSource):
    def __init__(self, device_name: str):
        self.device_name = device_name
        self.name = device_name
        self._stream = None

    def start(self, cb, on_error):
        import sounddevice as sd
        idx = None
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == self.device_name and d["max_input_channels"] > 0:
                idx = i
                break
        if idx is None:
            raise CaptureError(tr("Dispositivo não encontrado:") + " " + self.device_name)
        info = sd.query_devices(idx)
        sr = int(info["default_samplerate"])
        ch = min(2, int(info["max_input_channels"]))

        def callback(indata, frames, t, status):
            cb(to_mono_16k(indata.reshape(-1), sr, ch))

        self._stream = sd.InputStream(device=idx, channels=ch, samplerate=sr, dtype="float32",
                                      blocksize=int(sr * 0.1), callback=callback)
        self._stream.start()

    def stop(self):
        s, self._stream = self._stream, None
        if s:
            try:
                s.stop()
                s.close()
            except Exception:
                pass


def system_audio_supported() -> bool:
    return sys.platform in ("darwin", "win32")


def list_input_devices() -> list[str]:
    try:
        import sounddevice as sd
        names = []
        for d in sd.query_devices():
            if d["max_input_channels"] > 0 and d["name"] not in names:
                names.append(d["name"])
        return names
    except Exception:
        return []


def make_source(spec: str) -> AudioSource:
    if spec.startswith("input:"):
        return InputDevice(spec[len("input:"):])
    if sys.platform == "darwin":
        return MacSystemAudio()
    if sys.platform == "win32":
        return WindowsLoopback()
    raise CaptureError(tr("Captura do áudio do sistema não suportada neste SO; escolha um dispositivo de entrada."))
