"""Download dos modelos Whisper (CTranslate2) com progresso e retomada."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import requests

from .paths import models_dir
from .i18n import t

log = logging.getLogger(__name__)

HF = "https://huggingface.co"
REQUIRED = ("config.json", "model.bin", "tokenizer.json")


def repo_for(size: str) -> str:
    from faster_whisper.utils import _MODELS
    return _MODELS.get(size, size)


def model_path(size: str) -> Path:
    return models_dir() / size.replace("/", "--")


def is_downloaded(size: str) -> bool:
    p = model_path(size)
    return all((p / f).exists() for f in REQUIRED) and (p / ".complete").exists()


def download(size: str, progress: Callable[[str, float], None] | None = None) -> Path:
    dest = model_path(size)
    download_repo(repo_for(size), dest, t("modelo de transcrição '{name}'", name=size), progress)
    return dest


def download_repo(repo: str, dest: Path, label: str, progress: Callable[[str, float], None] | None = None,
                  files: list[str] | None = None) -> None:
    """Baixa arquivos de um repositório do Hugging Face com progresso único e retomada (.part)."""
    dest.mkdir(parents=True, exist_ok=True)
    if files is None:
        info = requests.get(f"{HF}/api/models/{repo}", timeout=30)
        info.raise_for_status()
        files = [s["rfilename"] for s in info.json().get("siblings", [])
                 if s["rfilename"] not in (".gitattributes", "README.md")]
    log.info("baixando %s (%s): %s", label, repo, files)
    sizes = {}
    for f in files:
        h = requests.head(f"{HF}/{repo}/resolve/main/{f}", allow_redirects=True, timeout=30)
        sizes[f] = int(h.headers.get("content-length") or 0)
    total = sum(sizes.values()) or 1
    done_before = 0
    for f in files:
        target = dest / f
        if target.exists():  # só existe depois de baixado por completo (.part → final)
            done_before += sizes[f]
            continue
        part = dest / (f + ".part")
        have = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        with requests.get(f"{HF}/{repo}/resolve/main/{f}", stream=True, timeout=60, headers=headers) as r:
            if r.status_code == 200:
                have = 0  # servidor ignorou o Range
            r.raise_for_status()
            with open(part, "ab" if have else "wb") as out:
                got = have
                for chunk in r.iter_content(1 << 20):
                    out.write(chunk)
                    got += len(chunk)
                    if progress:
                        frac = min(1.0, (done_before + got) / total)
                        progress(t("Baixando {label} — {done:.0f} de {total:.0f} MB", label=label, done=frac * total / 1e6,
                                   total=total / 1e6), frac)
        part.replace(target)
        done_before += sizes[f]
    (dest / ".complete").write_text("ok")
    log.info("%s pronto em %s", label, dest)
