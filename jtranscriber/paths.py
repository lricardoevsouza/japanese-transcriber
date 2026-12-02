"""Locais de dados do usuário e de recursos empacotados."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from platformdirs import user_data_dir

APP_DIR_NAME = "JapaneseTranscriber"


def data_dir() -> Path:
    override = os.environ.get("JT_DATA_DIR")
    p = Path(override) if override else Path(user_data_dir(APP_DIR_NAME, appauthor=False))
    p.mkdir(parents=True, exist_ok=True)
    return p


def sub(name: str) -> Path:
    p = data_dir() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def sessions_dir() -> Path:
    return sub("sessions")


def models_dir() -> Path:
    return sub("models")


def translate_dir() -> Path:
    return sub("translation")


def dict_dir() -> Path:
    return sub("dictionary")


def resource_path(*parts: str) -> Path:
    """Caminho para um recurso empacotado (PyInstaller) ou do repositório."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base, *parts)
    return Path(__file__).resolve().parent.parent.joinpath(*parts)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
