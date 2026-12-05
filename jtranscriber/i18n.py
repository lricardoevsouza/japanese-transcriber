"""Idioma da interface (português / inglês).

O texto-fonte do app é em português; `t()` devolve a versão em inglês quando o idioma
da interface é "en". Textos com variáveis usam chaves: t("Ouvindo: {src}", src=nome).
"""
from __future__ import annotations

_lang = "en"

LANGUAGES = [("en", "English"), ("pt", "Português")]


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in ("pt", "en") else "en"


def language() -> str:
    return _lang


def t(text: str, **kw) -> str:
    out = EN.get(text, text) if _lang == "en" else text
    return out.format(**kw) if kw else out


from ._i18n_en import EN  # noqa: E402  (dicionário pt → en, gerado/revisado à parte)
