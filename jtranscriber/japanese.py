"""Análise do japonês: tokenização, leitura em kana, romaji e alinhamento temporal."""
from __future__ import annotations

import re
import threading
import unicodedata

_lock = threading.Lock()
_tagger = None
_cutlet = None

PUNCT_POS = {"補助記号", "記号", "空白"}
KANJI_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿々〆ヵヶ]")
# leituras mais usuais que as escolhidas pelo UniDic: superfície → (kana, romaji)
READING_FIX = {"日本": ("にほん", "Nihon"), "日本人": ("にほんじん", "nihonjin")}
GREETINGS_WA = {"こんにちは", "こんばんは", "今日は", "今晩は"}
KATAKANA_RE = re.compile(r"^[゠-ヿー・]+$")


def _init():
    global _tagger, _cutlet
    if _tagger is None:
        import cutlet
        import fugashi
        _tagger = fugashi.Tagger()
        _cutlet = cutlet.Cutlet()
        _cutlet.use_foreign_spelling = False
        _cutlet.use_wo = False


def kata_to_hira(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def has_kanji(s: str) -> bool:
    return bool(KANJI_RE.search(s))


def analyze(text: str, char_times: list[tuple[float, float]] | None = None) -> list[dict]:
    """Retorna tokens: s=superfície, k=kana, r=romaji, l=lema, p=classe, sp=espaço após,
    t0/t1=tempo (se char_times fornecido, um par por caractere de `text`)."""
    _init()
    with _lock:
        words = list(_tagger(text))
        try:
            roms = _cutlet.romaji_tokens(words, capitalize=False)
        except Exception:
            roms = []
    tokens = []
    pos = 0
    for i, w in enumerate(words):
        surf = w.surface
        f = w.feature
        pos1 = getattr(f, "pos1", "") or ""
        kana = getattr(f, "kana", None) or ""
        if kana in ("*", ""):
            kana = surf
        goshu = getattr(f, "goshu", "") or ""
        if KATAKANA_RE.match(surf):
            reading = surf
        elif goshu == "外" and _HIRA_RE.match(surf) and KATAKANA_RE.match(kana):
            reading = kana      # palavra estrangeira escrita em hiragana: てれび → テレビ
        elif pos1 in PUNCT_POS:
            reading = surf
        else:
            reading = kata_to_hira(kana)
        lemma = getattr(f, "orthBase", None) or getattr(f, "lemma", None) or surf
        if lemma == "*":
            lemma = surf
        # forma padrão do UniDic, geralmente em kanji (けさ → 今朝, かえる → 帰る)
        std = getattr(f, "lemma", None) or lemma
        std = std.split("-")[0] if std != "*" else lemma
        rom = roms[i] if i < len(roms) else None
        rtext = rom.surface if rom is not None else ""
        if surf in GREETINGS_WA and rtext.endswith("ha"):
            rtext = rtext[:-2] + "wa"
        if surf in READING_FIX:
            reading, rtext = READING_FIX[surf]
        tok = {
            "s": surf,
            "k": reading,
            "r": rtext,
            "rs": bool(rom.space) if rom is not None else True,
            "l": lemma,
            "p": pos1,
            "p2": getattr(f, "pos2", "") or "",
        }
        if std != lemma and has_kanji(std):
            tok["lk"] = std
        if char_times:
            off = text.find(surf, pos)
            if off < 0:
                off = pos
            end = min(len(char_times), off + max(1, len(surf))) - 1
            if 0 <= off < len(char_times):
                tok["t0"] = round(char_times[off][0], 3)
                tok["t1"] = round(char_times[max(off, end)][1], 3)
            pos = off + len(surf)
        if goshu == "外" and _HIRA_RE.match(surf) and KATAKANA_RE.match(kana):
            tok["o"] = surf
            tok["s"] = kana
        tokens.append(tok)
    return tokens


# ---------------------------------------------------------------- palavras (agrupamento)
_CONJ_PARTICLES = {"て", "で", "ば", "ちゃ", "じゃ", "たり", "だり", "つつ", "ながら", "ても", "でも"}
_INFLECTING = {"動詞", "形容詞", "助動詞"}


def group_words(tokens: list[dict]) -> list[list[int]]:
    """Agrupa tokens em palavras: verbo/adjetivo + auxiliares e partículas conectivas
    (帰っ+て → 帰って, 食べ+まし+た → 食べました). Retorna listas de índices."""
    groups: list[list[int]] = []
    for i, t in enumerate(tokens):
        if groups:
            head = tokens[groups[-1][0]]
            prev = tokens[groups[-1][-1]]
            p = t.get("p", "")
            attach = False
            if head.get("p") in ("動詞", "形容詞") or (head.get("p") == "助動詞" and len(groups[-1]) > 1):
                if p == "助動詞":
                    attach = True
                elif p == "助詞" and t.get("s") in _CONJ_PARTICLES and prev.get("p") in _INFLECTING:
                    attach = True
                elif p == "動詞" and t.get("p2") == "非自立可能" and prev.get("s") in ("て", "で"):
                    attach = True   # 食べている, 読んでしまう
            if prev.get("p") == "接頭辞" and p not in PUNCT_POS:
                attach = True       # お + かあ → おかあ
            elif p == "接尾辞" and head.get("p") in ("名詞", "代名詞", "接頭辞"):
                attach = True       # かあ + さん → かあさん, 学生 + たち
            if attach:
                groups[-1].append(i)
                continue
        groups.append([i])
    return groups


def _joined(tokens: list[dict], field: str) -> str:
    parts: list[str] = []
    for g in group_words(tokens):
        txt = "".join(tokens[i].get(field, "") for i in g)
        if tokens[g[0]].get("p") in PUNCT_POS and parts:
            parts[-1] += txt
        elif txt:
            parts.append(txt)
    return " ".join(parts).strip()


def kana_line(tokens: list[dict]) -> str:
    return _joined(tokens, "k")


def romaji_line(tokens: list[dict]) -> str:
    return _joined(tokens, "r")


# ---------------------------------------------------------------- kana → kanji
_KANJIFY_POS = {"名詞", "動詞", "形容詞", "副詞", "代名詞"}
_HIRA_RE = re.compile(r"^[\u3041-\u309fー]+$")


def kanjify(tokens: list[dict], dictionary) -> bool:
    """Escreve com kanji palavras que o Whisper deixou só em hiragana (けさ → 今朝),
    apenas quando o dicionário indica que a forma com kanji é comum e não 'geralmente em kana'.
    Guarda o original em 'o'. Retorna True se algo mudou."""
    if dictionary is None or not dictionary.installed():
        return False
    changed = False
    for t in tokens:
        surf, std = t.get("s", ""), t.get("lk")
        if not std or not _HIRA_RE.match(surf) or t.get("p") not in _KANJIFY_POS:
            continue
        if t.get("p2") in ("非自立可能", "固有名詞") or len(surf) < 2 and t.get("p2") != "数詞":
            continue
        base = t.get("l", surf)
        if not dictionary.prefers_kanji(std, kata_to_hira(t.get("k", "")) if t.get("p") not in ("動詞", "形容詞") else base):
            continue
        # troca o radical mantendo a terminação flexionada: たべ(たべる/食べる) → 食べ
        suf = 0
        while suf < min(len(base), len(std)) and base[-1 - suf] == std[-1 - suf]:
            suf += 1
        stem_kana, stem_kanji = base[:len(base) - suf], std[:len(std) - suf]
        if not stem_kana or not surf.startswith(stem_kana) or not has_kanji(stem_kanji):
            continue
        t["o"] = surf
        t["s"] = stem_kanji + surf[len(stem_kana):]
        changed = True
    return changed


def looks_incomplete(text: str) -> bool:
    """True se a frase parece cortada no meio: termina em vírgula, numa partícula que não encerra
    frase (に, の, を, て, が…) ou num verbo/adjetivo em forma de ligação (過ぎ, 食べ…).
    Frases que terminam em 。？！ ou em partícula final (ね, よ, か…) contam como completas."""
    t = text.strip()
    if not t:
        return False
    if t[-1] in "！？!?♪":
        return False
    # o Whisper põe "。" no fim de qualquer pedaço, até no meio de uma frase ("そんな山奥で。"):
    # não confiar nele — olhar a palavra antes
    t = t.rstrip("。…. ")
    if not t:
        return False
    if t[-1] in "、,":
        return True
    _init()
    with _lock:
        words = [w for w in _tagger(t) if (getattr(w.feature, "pos1", "") or "") not in PUNCT_POS]
    if not words:
        return False
    f = words[-1].feature
    pos1, pos2 = getattr(f, "pos1", ""), getattr(f, "pos2", "")
    if pos1 == "助詞":
        return pos2 != "終助詞"
    cform = getattr(f, "cForm", "") or ""
    if pos1 in ("動詞", "形容詞", "助動詞") and cform.startswith(("連用形", "仮定形", "未然形")):
        return True
    return pos1 in ("接続詞", "接頭辞", "連体詞")


def count_words(tokens: list[dict]) -> int:
    return sum(1 for t in tokens if t.get("p") not in PUNCT_POS and t.get("s", "").strip())


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()
