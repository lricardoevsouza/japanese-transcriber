"""Sessões: cada uma é uma pasta com meta.json, segments.jsonl e audio.wav.

Tipos (meta["kind"]): "listen" (ouvir o áudio do computador), "audio" (arquivo de áudio anexado)
e "video" (vídeo anexado, copiado para a pasta da sessão como video.<ext>)."""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import numpy as np

from .audio.wavfile import AppendableWav
from .i18n import t
from .paths import sessions_dir


# campos de segmento que são dicionários por idioma: atualizações são mescladas
# translations: idioma → tradução; tr_by: idioma → tradutor que a fez ("nllb" ou "llm:<modelo>")
MERGED_FIELDS = ("translations", "tr_by")


class Session:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.id = self.path.name
        self._lock = threading.RLock()
        self.meta: dict = {}
        self.segments: list[dict] = []
        self._wav: AppendableWav | None = None
        self._load()

    # ---------------------------------------------------------------- criação / listagem
    @classmethod
    def create(cls, name: str | None = None, kind: str = "listen") -> "Session":
        now = datetime.now()
        sid = now.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        p = sessions_dir() / sid
        p.mkdir(parents=True)
        meta = {
            "name": name or now.strftime(t("Sessão %d/%m/%Y %H:%M")),
            "created": time.time(),
            "updated": time.time(),
            "duration": 0.0,
            "words": 0,
            "segments": 0,
            "kind": kind,
        }
        (p / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
        return cls(p)

    @staticmethod
    def list_all() -> list["Session"]:
        out = []
        for d in sessions_dir().iterdir():
            if d.is_dir() and (d / "meta.json").exists():
                try:
                    out.append(Session(d))
                except Exception:
                    pass
        out.sort(key=lambda s: s.meta.get("created", 0), reverse=True)
        return out

    # ---------------------------------------------------------------- propriedades
    @property
    def name(self) -> str:
        return self.meta.get("name", self.id)

    @property
    def audio_path(self) -> Path:
        return self.path / "audio.wav"

    @property
    def kind(self) -> str:
        return self.meta.get("kind", "listen")

    @property
    def is_file(self) -> bool:
        return self.kind in ("audio", "video")

    @property
    def video_path(self) -> Path | None:
        name = self.meta.get("video_file")
        return self.path / name if name else None

    @property
    def attached(self) -> bool:
        """Arquivo já anexado (o áudio foi extraído para audio.wav)."""
        return bool(self.meta.get("source_name")) and self.audio_path.exists()

    @property
    def transcribed_to(self) -> float:
        return float(self.meta.get("transcribed_to", 0.0))

    @property
    def transcription_done(self) -> bool:
        return bool(self.meta.get("transcription_done"))

    def set_meta(self, **fields):
        with self._lock:
            self.meta.update(fields)
            self._save_meta()

    def write_full_audio(self, samples: np.ndarray):
        """Grava o áudio inteiro de um arquivo anexado (sem descartar silêncios: os tempos
        precisam bater com o vídeo/arquivo original)."""
        with self._lock:
            if self.audio_path.exists():
                self.audio_path.unlink()
            wav = AppendableWav(self.audio_path)
            step = 16000 * 60
            for i in range(0, len(samples), step):
                wav.write(samples[i:i + step])
            wav.close()
            self.meta["duration"] = len(samples) / 16000
            self._save_meta()

    @property
    def duration(self) -> float:
        return float(self.meta.get("duration", 0.0))

    @property
    def words(self) -> int:
        return int(self.meta.get("words", 0))

    @property
    def recording(self) -> bool:
        return self._wav is not None

    # ---------------------------------------------------------------- persistência
    def _load(self):
        self.meta = json.loads((self.path / "meta.json").read_text("utf-8"))
        segs: dict[int, dict] = {}
        f = self.path / "segments.jsonl"
        if f.exists():
            for line in f.read_text("utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "patch" in rec:
                    s = segs.get(rec["patch"])
                    if s is not None:
                        for k, v in rec["fields"].items():
                            if k in MERGED_FIELDS and not rec.get("replace"):
                                s.setdefault(k, {}).update(v)
                            else:
                                s[k] = v
                else:
                    segs[rec["id"]] = rec
        self.segments = [segs[k] for k in sorted(segs)]
        if self.audio_path.exists():
            dur = max(0, self.audio_path.stat().st_size - 44) / 2 / 16000
            self.meta["duration"] = dur

    def _save_meta(self):
        self.meta["updated"] = time.time()
        self.meta["segments"] = len(self.segments)
        p = self.path / "meta.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.meta, ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(p)

    def _append_line(self, rec: dict):
        with open(self.path / "segments.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def compact(self):
        with self._lock:
            p = self.path / "segments.jsonl"
            tmp = p.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for s in self.segments:
                    f.write(json.dumps(s, ensure_ascii=False) + "\n")
            tmp.replace(p)

    # ---------------------------------------------------------------- gravação
    def start_recording(self) -> float:
        """Abre o WAV para anexar; retorna o deslocamento (s) onde o novo áudio começa."""
        with self._lock:
            if self._wav is None:
                self._wav = AppendableWav(self.audio_path)
            return self._wav.duration

    def append_audio(self, samples: np.ndarray) -> float:
        with self._lock:
            if self._wav is None:
                return self.duration
            self._wav.write(samples)
            self.meta["duration"] = self._wav.duration
            return self._wav.duration

    def stop_recording(self):
        with self._lock:
            if self._wav is not None:
                self._wav.close()
                self._wav = None
            self._save_meta()
            self.compact()

    def add_segment(self, seg: dict) -> dict:
        from .japanese import count_words
        with self._lock:
            seg["id"] = (self.segments[-1]["id"] + 1) if self.segments else 0
            self.segments.append(seg)
            self.meta["words"] = self.words + count_words(seg.get("tokens", []))
            self._append_line(seg)
            self._save_meta()
            return seg

    def update_segment(self, seg_id: int, fields: dict, replace: bool = False):
        """Atualiza campos de um segmento. Traduções (e o tradutor de cada uma) são mescladas, a não ser
        com replace=True."""
        with self._lock:
            for s in reversed(self.segments):
                if s["id"] == seg_id:
                    for k, v in fields.items():
                        if k in MERGED_FIELDS and not replace:
                            s.setdefault(k, {}).update(v)
                        else:
                            s[k] = v
                    break
            rec = {"patch": seg_id, "fields": fields}
            if replace:
                rec["replace"] = True
            self._append_line(rec)

    def rename(self, name: str):
        with self._lock:
            self.meta["name"] = name
            self._save_meta()

    def delete(self):
        with self._lock:
            if self._wav:
                self._wav.close()
                self._wav = None
        shutil.rmtree(self.path, ignore_errors=True)
