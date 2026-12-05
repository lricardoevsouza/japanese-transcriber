"""Vocabulário da sessão: palavras diferentes (na forma de dicionário), com classe gramatical,
nível do JLPT, leitura, romaji e significado."""
from __future__ import annotations

import json
import re
import threading

from .japanese import KATAKANA_RE, PUNCT_POS, analyze, has_kanji, kata_to_hira
from .paths import resource_path, sub

# categorias mostradas (chave, classes do UniDic, rótulo)
CATEGORIES = (
    ("noun", "substantivo"), ("proper", "nome próprio"), ("verb", "verbo"), ("adj_i", "adjetivo -i"),
    ("adj_na", "adjetivo -na"), ("adverb", "advérbio"), ("pronoun", "pronome"), ("particle", "partícula"),
    ("aux", "auxiliar"), ("conj", "conjunção"), ("interj", "interjeição"), ("prenoun", "pré-nominal"),
    ("prefix", "prefixo"), ("suffix", "sufixo"),
)
CATEGORY_LABEL = dict(CATEGORIES)
_POS_CAT = {
    "名詞": "noun", "動詞": "verb", "形容詞": "adj_i", "形状詞": "adj_na", "副詞": "adverb", "代名詞": "pronoun",
    "助詞": "particle", "助動詞": "aux", "接続詞": "conj", "感動詞": "interj", "連体詞": "prenoun",
    "接頭辞": "prefix", "接尾辞": "suffix",
}
JLPT_LEVELS = (5, 4, 3, 2, 1)
NO_LEVEL = 0          # palavra fora das listas do JLPT
_NUMBER_RE = re.compile(r"^[0-9０-９.,．，]+$")


def category(tok: dict) -> str | None:
    p = tok.get("p", "")
    if p in PUNCT_POS or not p:
        return None
    if p == "名詞" and tok.get("p2") == "固有名詞":
        return "proper"
    return _POS_CAT.get(p)


# ---------------------------------------------------------------- JLPT
class _Jlpt:
    def __init__(self):
        self._pair: dict[tuple[str, str], int] = {}
        self._form: dict[str, int] = {}
        self._reading: dict[str, set] = {}
        self._loaded = False
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._loaded:
                return
            try:
                with open(resource_path("assets", "jlpt.tsv"), encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("#"):
                            continue
                        form, rd, n = line.rstrip("\n").split("\t")
                        n = int(n)
                        self._pair.setdefault((form, rd), n)
                        self._form[form] = max(self._form.get(form, 0), n)
                        self._reading.setdefault(kata_to_hira(rd or form), set()).add((form, n))
            except OSError:
                pass
            self._loaded = True

    def level(self, form: str, reading: str) -> int:
        """Nível (5 = N5 … 1 = N1) ou 0 se a palavra não está nas listas."""
        self._load()
        rd = kata_to_hira(reading)
        n = self._pair.get((form, rd)) or self._form.get(form)
        if n:
            return n
        if not has_kanji(form):
            # escrita só em kana (ありがとう, たべる): vale a leitura, se ela não for ambígua
            cands = self._reading.get(kata_to_hira(form), set())
            if len({f for f, _ in cands}) == 1:
                return next(iter(cands))[1]
        return NO_LEVEL


JLPT = _Jlpt()


# ---------------------------------------------------------------- palavras
def _form(tok: dict) -> str:
    """Forma de dicionário da palavra (食べ → 食べる; けさ que virou 今朝 → 今朝)."""
    lemma = tok.get("l") or tok.get("s", "")
    if tok.get("o") and tok.get("lk") and has_kanji(tok.get("s", "")):
        return tok["lk"]
    if tok.get("o") and KATAKANA_RE.match(tok.get("s", "")):
        return tok["s"]                     # てれび → テレビ
    return lemma


def collect(segments: list[dict]) -> list[dict]:
    """Palavras diferentes na ordem em que aparecem: forma, categoria, nº de ocorrências, início,
    e um token de exemplo (para a leitura no contexto)."""
    out: dict[tuple[str, str], dict] = {}
    for seg in segments:
        for tok in seg.get("tokens", []):
            cat = category(tok)
            surf = tok.get("s", "").strip()
            if not cat or not surf or _NUMBER_RE.match(surf):
                continue
            form = _form(tok)
            key = (form, cat)
            e = out.get(key)
            if e is None:
                out[key] = {"form": form, "cat": cat, "pos1": tok.get("p", ""), "count": 1,
                            "start": seg.get("start", 0.0), "tok": tok}
            else:
                e["count"] += 1
    return list(out.values())


class Vocabulary:
    """Leitura, romaji, nível JLPT e significado (JMdict) de cada palavra, com cache em memória
    e em disco (o significado traduzido)."""

    def __init__(self, dictionary, translator):
        self.dictionary = dictionary
        self.translator = translator
        self._info: dict[tuple[str, str], dict] = {}
        self._tr_path = sub("cache") / "vocab_translations.json"
        self._tr: dict[str, dict[str, str]] | None = None
        self._lock = threading.Lock()

    # ---- leitura / romaji / JLPT / significado em inglês
    def info(self, word: dict) -> dict:
        key = (word["form"], word["cat"])
        if key in self._info:
            return self._info[key]
        tok, form = word["tok"], word["form"]
        if tok.get("s") == form or tok.get("l") == tok.get("s") and not tok.get("o"):
            reading, romaji = tok.get("k", ""), tok.get("r", "")   # leitura do próprio contexto
        else:
            toks = analyze(form)
            reading = "".join(t.get("k", "") for t in toks)
            romaji = "".join(t.get("r", "") for t in toks)
        if not KATAKANA_RE.match(form):
            reading = kata_to_hira(reading)
        info = {"reading": reading, "romaji": romaji, "jlpt": JLPT.level(form, reading), "gloss": ""}
        if self.dictionary is not None and self.dictionary.installed():
            entries = self.dictionary.lookup(form, reading, tok.get("s", ""), pos1=word["pos1"],
                                             kanji_form=form if has_kanji(form) else "", limit=1)
            if entries and entries[0]["s"]:
                info["gloss"] = "; ".join(entries[0]["s"][0].get("g", [])[:3])
        self._info[key] = info
        return info

    # ---- significado no idioma escolhido
    def _load_tr(self) -> dict:
        if self._tr is None:
            try:
                self._tr = json.loads(self._tr_path.read_text(encoding="utf-8"))
            except Exception:
                self._tr = {}
        return self._tr

    def cached_translation(self, gloss: str, lang: str) -> str | None:
        """Significado já traduzido (ou None se ainda falta traduzir algum dos sentidos)."""
        if lang == "en" or not gloss:
            return gloss
        with self._lock:
            done = self._load_tr().get(lang, {})
            items = [done.get(g) for g in gloss.split("; ")]
        if any(i is None for i in items):
            return None
        out, seen = [], set()
        for i in items:             # "I; me" → "eu; eu" → "eu"
            if i and i.lower() not in seen:
                seen.add(i.lower())
                out.append(i)
        return "; ".join(out)

    def can_translate(self, lang: str) -> bool:
        return lang == "en" or self.translator.can_translate_from_en(lang)

    def translate(self, glosses: list[str], lang: str, on_batch=None) -> None:
        """Traduz (do inglês) os sentidos que ainda não estão no cache, um a um ("I; me" junto vira
        "Eu , eu"). Roda fora da interface; `on_batch(feitos, total)` a cada lote."""
        from .ui.word_popup import _tidy
        with self._lock:
            done = self._load_tr().setdefault(lang, {})
            todo = [g for g in dict.fromkeys(i for gl in glosses if gl for i in gl.split("; ")) if g not in done]
        if not todo or not self.can_translate(lang) or lang == "en":
            return
        step = 48
        for i in range(0, len(todo), step):
            part = todo[i:i + step]
            out = self.translator.translate_many_from_en(part, lang)
            with self._lock:
                for g, o in zip(part, out):
                    done[g] = _tidy(g, o)
            if on_batch:
                on_batch(min(i + step, len(todo)), len(todo))
        with self._lock:
            try:
                self._tr_path.write_text(json.dumps(self._tr, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
