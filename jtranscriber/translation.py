"""Tradução offline com NLLB-200 (Meta), via CTranslate2 + SentencePiece.

Um único modelo (~620 MB) traduz o japonês direto para ~200 idiomas, sem passar pelo inglês.
Também traduz os significados do dicionário (inglês → idioma escolhido).
"""
from __future__ import annotations

import logging
import re
import shutil
import threading
from pathlib import Path

from .paths import translate_dir

log = logging.getLogger(__name__)

LANG_NAMES = {
    "en": "Inglês", "pt": "Português", "pb": "Português", "es": "Espanhol",
    "fr": "Francês", "de": "Alemão", "it": "Italiano", "ko": "Coreano", "zh": "Chinês",
    "zt": "Chinês tradicional", "ru": "Russo", "nl": "Holandês", "pl": "Polonês",
    "tr": "Turco", "uk": "Ucraniano", "ar": "Árabe", "id": "Indonésio", "vi": "Vietnamita",
    "th": "Tailandês", "hi": "Hindi", "sv": "Sueco", "fi": "Finlandês", "da": "Dinamarquês",
    "nb": "Norueguês", "cs": "Tcheco", "el": "Grego", "he": "Hebraico", "hu": "Húngaro",
    "ro": "Romeno", "ca": "Catalão", "eo": "Esperanto", "fa": "Persa", "ga": "Irlandês",
    "gl": "Galego", "ms": "Malaio", "sk": "Eslovaco", "sl": "Esloveno", "tl": "Tagalo",
    "bg": "Búlgaro", "bn": "Bengali", "az": "Azerbaijano", "et": "Estoniano", "eu": "Basco",
    "lt": "Lituano", "lv": "Letão", "sq": "Albanês", "sw": "Suaíli", "ur": "Urdu", "ky": "Quirguiz",
}


LANG_NAMES_EN = {
    "en": "English", "pt": "Portuguese", "pb": "Portuguese", "es": "Spanish", "fr": "French",
    "de": "German", "it": "Italian", "ko": "Korean", "zh": "Chinese", "zt": "Traditional Chinese",
    "ru": "Russian", "nl": "Dutch", "pl": "Polish", "tr": "Turkish", "uk": "Ukrainian", "ar": "Arabic",
    "id": "Indonesian", "vi": "Vietnamese", "th": "Thai", "hi": "Hindi", "sv": "Swedish", "fi": "Finnish",
    "da": "Danish", "nb": "Norwegian", "cs": "Czech", "el": "Greek", "he": "Hebrew", "hu": "Hungarian",
    "ro": "Romanian", "ca": "Catalan", "eo": "Esperanto", "fa": "Persian", "ga": "Irish", "gl": "Galician",
    "ms": "Malay", "sk": "Slovak", "sl": "Slovenian", "tl": "Tagalog", "bg": "Bulgarian", "bn": "Bengali",
    "az": "Azerbaijani", "et": "Estonian", "eu": "Basque", "lt": "Lithuanian", "lv": "Latvian",
    "sq": "Albanian", "sw": "Swahili", "ur": "Urdu", "ky": "Kyrgyz", "ja": "Japanese",
}


def lang_name(code: str) -> str:
    """Nome do idioma no idioma da interface."""
    from .i18n import language
    names = LANG_NAMES_EN if language() == "en" else LANG_NAMES
    return names.get(code, code)


# ====================================================================== NLLB-200
NLLB_REPO = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
NLLB_FILES = ["config.json", "model.bin", "sentencepiece.bpe.model", "shared_vocabulary.txt"]
NLLB_CODES = {
    "pb": "por_Latn", "pt": "por_Latn", "en": "eng_Latn", "es": "spa_Latn", "fr": "fra_Latn",
    "de": "deu_Latn", "it": "ita_Latn", "ko": "kor_Hang", "zh": "zho_Hans", "zt": "zho_Hant",
    "ru": "rus_Cyrl", "nl": "nld_Latn", "pl": "pol_Latn", "tr": "tur_Latn", "uk": "ukr_Cyrl",
    "ar": "arb_Arab", "id": "ind_Latn", "vi": "vie_Latn", "th": "tha_Thai", "hi": "hin_Deva",
    "sv": "swe_Latn", "fi": "fin_Latn", "da": "dan_Latn", "nb": "nob_Latn", "cs": "ces_Latn",
    "el": "ell_Grek", "he": "heb_Hebr", "hu": "hun_Latn", "ro": "ron_Latn", "ca": "cat_Latn",
    "eo": "epo_Latn", "fa": "pes_Arab", "ga": "gle_Latn", "gl": "glg_Latn", "ms": "zsm_Latn",
    "sk": "slk_Latn", "sl": "slv_Latn", "tl": "tgl_Latn", "bg": "bul_Cyrl", "bn": "ben_Beng",
    "az": "azj_Latn", "et": "est_Latn", "eu": "eus_Latn", "lt": "lit_Latn", "lv": "lvs_Latn",
    "sq": "als_Latn", "sw": "swh_Latn", "ur": "urd_Arab", "ky": "kir_Cyrl", "ja": "jpn_Jpan",
}


class NLLB:
    def __init__(self):
        self._tr = None
        self._sp = None
        self._lock = threading.Lock()

    @staticmethod
    def path() -> Path:
        return translate_dir() / "nllb-200-600M"

    def installed(self) -> bool:
        p = self.path()
        return (p / ".complete").exists() and all((p / f).exists() for f in NLLB_FILES)

    def download(self, progress=None) -> None:
        from .i18n import t
        from .models import download_repo
        download_repo(NLLB_REPO, self.path(), t("tradutor NLLB-200"), progress, files=NLLB_FILES)

    def remove(self) -> None:
        with self._lock:
            self._tr = self._sp = None
        shutil.rmtree(self.path(), ignore_errors=True)

    def _load(self):
        if self._tr is None:
            import ctranslate2
            import sentencepiece as spm
            log.info("carregando NLLB")
            self._sp = spm.SentencePieceProcessor(model_file=str(self.path() / "sentencepiece.bpe.model"))
            self._tr = ctranslate2.Translator(str(self.path()), device="cpu", compute_type="int8",
                                              inter_threads=1, intra_threads=4)

    def translate(self, texts: list[str], src: str, dst: str) -> list[str]:
        texts = [t.strip() for t in texts]
        idx = [i for i, t in enumerate(texts) if t]
        out = [""] * len(texts)
        if not idx:
            return out
        with self._lock:
            self._load()
            s, d = NLLB_CODES[src], NLLB_CODES[dst]
            batch = [[s] + self._sp.encode(texts[i], out_type=str) + ["</s>"] for i in idx]
            # saída limitada ao tamanho da entrada: evita que o modelo "continue o diálogo"
            longest = max(len(b) for b in batch)
            res = self._tr.translate_batch(batch, target_prefix=[[d]] * len(batch), beam_size=4,
                                           max_decoding_length=min(256, int(longest * 2.5) + 10),
                                           no_repeat_ngram_size=4, max_batch_size=16)
            for i, r in zip(idx, res):
                hyp = r.hypotheses[0]
                if hyp and hyp[0] == d:
                    hyp = hyp[1:]
                out[i] = _trim_extra(texts[i], self._sp.decode(hyp).strip()) if src == "ja" else \
                    self._sp.decode(hyp).strip()
        return out


_SENT_JA = re.compile(r"[。！？!?…]")
_SENT_OUT = re.compile(r"(?<=[.!?…])\s+")
# abreviações que terminam em ponto mas não encerram a frase (Sr. Miller, Dra. Tanaka, Mr. Smith…)
_ABBREV = {
    "sr", "sra", "srta", "dr", "dra", "prof", "profa", "sto", "sta", "mr", "mrs", "ms", "st", "jr", "vs",
    "etc", "ex", "p", "pp", "nº", "no", "av", "eng", "mme", "mlle", "m", "hr", "fr", "frau", "sig", "sra.",
}


def _split_sentences(text: str) -> list[str]:
    pieces = [p for p in _SENT_OUT.split(text) if p.strip()]
    out: list[str] = []
    for p in pieces:
        if out:
            last_word = out[-1].rstrip().split()[-1] if out[-1].split() else ""
            word = last_word.rstrip(".").lower()
            # junta de volta se o "fim de frase" era uma abreviação ou uma inicial (J. Smith)
            if last_word.endswith(".") and (word in _ABBREV or len(word) == 1):
                out[-1] = f"{out[-1]} {p}"
                continue
        out.append(p)
    return out


def _trim_extra(src: str, out: str) -> str:
    """Remove frases inventadas: a tradução não deve ter mais frases que o original."""
    # "…" no meio também separa frases (だろうけど…関係ねえ!): sem contar, a 2ª frase seria cortada
    n_src = max(1, len(_SENT_JA.findall(re.sub(r"[…‥]+|\.{3,}", "…", src).rstrip("。！？!?…"))) + 1)
    # cada vírgula pode virar uma frase na tradução ("その名も、万能鍵だ。" → "That's the name. It's the key…")
    n_src += len(re.findall(r"[、,]", src))
    out = re.sub(r"^[-–—]\s*", "", out)
    parts = _split_sentences(out)
    if len(parts) > n_src:
        out = " ".join(parts[:n_src])
    out = re.sub(r"\b(\w+)(?:[,\s]+\1\b)+", r"\1", out, flags=re.I)  # "Sim, sim, sim" → "Sim"
    return re.sub(r"\s+[-–—]\s*$", "", out).strip()


# fim de fala seguido de vírgula: partícula final (か, ね, よ…) — juntas, o NLLB costuma se perder
_UTTERANCE_END = re.compile(r"(?<=[かねよなわぞさ][、,])")
# "し" de enumeração/motivo depois de um predicado (必要だし、 / 高いし、 / ありますし、): às vezes o NLLB
# ignora o que vem depois ("…必要だし、ブルド、大丈夫か?"), mas às vezes a frase inteira sai melhor
# ("人も多いし、ホテルも高い" → "…, and hotels are expensive"). As duas formas são traduzidas e escolhidas.
_SHI_CLAUSE = re.compile(r"(?<=[だでたいるすくうつ]し[、,])")
SHORTER_RATIO = 0.75   # a frase inteira "perdeu um pedaço" se a tradução ficar < 75% da dividida


def split_ja_utterances(text: str, pattern: re.Pattern = _UTTERANCE_END) -> list[str]:
    """Divide em falas: uma partícula final (か, ね, よ…) seguida de vírgula encerra uma fala.
    Partes muito curtas ficam junto da anterior."""
    parts = [p.strip() for p in pattern.split(text) if p.strip()]
    out: list[str] = []
    for p in parts:
        if out and len(p.rstrip("、,。！？!?")) < 3:
            out[-1] += p
        else:
            out.append(p)
    if len(out) > 1:   # vírgula no fim de uma fala vira ponto, para o tradutor tratá-la como frase
        out = [re.sub(r"[、,]$", "？" if p.rstrip("、,").endswith("か") else "。", p) for p in out]
    return out or [text]


# ====================================================================== interface usada pelo app
class Translator:
    def __init__(self, settings=None):
        self.settings = settings
        self.nllb = NLLB()
        self._cache: dict[tuple[str, str], str] = {}

    @staticmethod
    def cleanup_legacy() -> None:
        """Apaga pacotes do tradutor antigo (Argos: pastas como ja_en, en_pb), que não são mais usados."""
        for d in translate_dir().iterdir():
            if d.is_dir() and re.fullmatch(r"[a-z]{2}_[a-z]{2}", d.name):
                log.info("removendo pacote antigo do Argos: %s", d)
                shutil.rmtree(d, ignore_errors=True)

    # ---- disponibilidade
    def installed(self) -> bool:
        return self.nllb.installed()

    def is_available(self, lang: str) -> bool:
        return self.nllb.installed() and lang in NLLB_CODES

    def installed_languages(self) -> list[str]:
        return self.languages() if self.nllb.installed() else []

    @staticmethod
    def languages() -> list[str]:
        return sorted((c for c in NLLB_CODES if c not in ("ja", "pt")), key=lang_name)

    @staticmethod
    def download_size_hint(lang: str = "") -> str:
        from .i18n import t
        return t("~620 MB, um único download que serve para todos os idiomas")

    def install(self, progress=None) -> None:
        self.nllb.download(progress)

    def install_language(self, lang: str, progress=None) -> None:
        self.nllb.download(progress)

    def remove(self) -> None:
        self.nllb.remove()
        self._cache.clear()

    # ---- tradução
    def translate(self, text: str, lang: str, cache: dict | None = None) -> str:
        if cache is not None and lang in cache:
            return cache[lang]
        out = self.translate_batch([text], lang)[0]
        if cache is not None:
            cache[lang] = out
        return out

    def translate_batch(self, texts: list[str], lang: str) -> list[str]:
        """Traduz frases em japonês. Falas curtas emendadas por vírgula (そうなんですか、楽しみですね)
        são traduzidas separadamente e juntadas: juntas, o NLLB costuma se perder."""
        pieces, owners = [], []            # (fala, índice da frase, alternativa dividida por "し、"?)
        alt_of: dict[int, list[str]] = {}    # fala inteira → pedaços divididos por "し、"
        for i, text in enumerate(texts):
            for part in split_ja_utterances(text):
                pieces.append(part)
                owners.append((i, False))
                shi = split_ja_utterances(part, _SHI_CLAUSE)
                if len(shi) > 1:
                    alt_of[len(pieces) - 1] = shi
                    for sp in shi:
                        pieces.append(sp)
                        owners.append((i, True))
        outs = self.nllb.translate(pieces, "ja", lang) if pieces else []
        joined = [[] for _ in texts]
        k = 0
        while k < len(pieces):
            i, _ = owners[k]
            out = outs[k]
            if k in alt_of:
                n = len(alt_of[k])
                split_out = " ".join(o for o in outs[k + 1:k + 1 + n] if o)
                if len(out) < SHORTER_RATIO * len(split_out):
                    out = split_out           # a frase inteira perdeu a 2ª parte: usa a dividida
                k += n
            if out:
                joined[i].append(out)
            k += 1
        return [" ".join(parts) for parts in joined]

    def can_translate_from_en(self, lang: str) -> bool:
        return lang == "en" or self.is_available(lang)

    def translate_many_from_en(self, texts: list[str], lang: str) -> list[str]:
        """Traduz textos em inglês (significados do dicionário), com cache."""
        if lang == "en" or not self.is_available(lang):
            return list(texts)
        todo = list(dict.fromkeys(t for t in texts if (lang, t) not in self._cache))
        if todo:
            for t, o in zip(todo, self.nllb.translate(todo, "en", lang)):
                self._cache[(lang, t)] = o
        return [self._cache.get((lang, t), t) for t in texts]
