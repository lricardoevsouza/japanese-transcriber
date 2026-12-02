"""Popup com o significado da palavra e dos kanji clicados, no idioma escolhido."""
from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QPushButton, QTextBrowser, QVBoxLayout

from ..dictionary import Dictionary
from ..i18n import t as _t
from . import theme
from ..japanese import KANJI_RE, PUNCT_POS, has_kanji, kata_to_hira
from ..translation import Translator, lang_name
from .tasks import run_task

# classes do UniDic em português (interface)
UNIDIC_PT = {
    "名詞": "substantivo", "動詞": "verbo", "形容詞": "adjetivo -i", "形状詞": "adjetivo -na",
    "副詞": "advérbio", "助詞": "partícula", "助動詞": "auxiliar", "代名詞": "pronome",
    "接続詞": "conjunção", "感動詞": "interjeição", "連体詞": "pré-nominal", "接頭辞": "prefixo",
    "接尾辞": "sufixo", "補助記号": "pontuação", "記号": "símbolo",
}

# classes do JMdict em português
JM_POS_PT = {
    "n": "substantivo", "n-adv": "substantivo adverbial", "n-t": "substantivo temporal",
    "n-suf": "sufixo nominal", "n-pref": "prefixo nominal", "pn": "pronome", "num": "numeral",
    "ctr": "contador", "adj-i": "adjetivo -i", "adj-ix": "adjetivo -i (いい/よい)", "adj-na": "adjetivo -na",
    "adj-no": "substantivo que aceita の", "adj-pn": "pré-nominal", "adj-t": "adjetivo -taru",
    "adj-f": "modificador pré-nominal", "adv": "advérbio", "adv-to": "advérbio (com と)",
    "prt": "partícula", "conj": "conjunção", "int": "interjeição", "exp": "expressão",
    "aux": "auxiliar", "aux-v": "verbo auxiliar", "aux-adj": "adjetivo auxiliar", "cop": "cópula",
    "pref": "prefixo", "suf": "sufixo", "vs": "substantivo verbal (com する)", "vs-i": "verbo する",
    "vs-s": "verbo する (especial)", "vs-c": "verbo す", "vk": "verbo くる (irregular)",
    "vt": "transitivo", "vi": "intransitivo", "vz": "verbo ずる", "v1": "verbo ichidan (-ru)",
    "v1-s": "verbo ichidan (especial)", "vr": "verbo irregular -ru", "unc": "não classificado",
}


def jm_pos_pt(code: str, tags: dict) -> str:
    if code in JM_POS_PT:
        return JM_POS_PT[code]
    if code.startswith("v5"):
        return "verbo godan (-u)"
    if code.startswith("v2") or code.startswith("v4"):
        return "verbo (forma clássica)"
    return tags.get(code, code)


def _tidy(src: str, out: str) -> str:
    """Normaliza a tradução de uma lista de significados: separa por ';', tira ponto final,
    usa minúscula quando o original é minúsculo e remove repetições."""
    items, seen = [], set()
    lower = src[:1].islower()
    infinitive = src.startswith("to ")   # "to return" → "voltar", não "para voltar"
    for part in out.replace("；", ";").split(";"):
        t = part.strip().rstrip("。.").strip().lstrip("-–— ").strip()
        if infinitive:
            t = re.sub(r"^(para|pour|um zu) ", "", t, flags=re.I)
        if not t:
            continue
        if lower and t[:1].isupper() and not t[1:2].isupper():
            t = t[0].lower() + t[1:]
        if t.lower() not in seen:
            seen.add(t.lower())
            items.append(t)
    return "; ".join(items) or out


def _clean_tag(desc: str) -> str:
    return re.sub(r"\s*\([a-z]+\)", "", desc).strip()  # tira "(futsuumeishi)"


class WordPopup(QFrame):
    downloadRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("wordPopup")
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.view = QTextBrowser(self)
        self.view.setOpenExternalLinks(True)
        self.btn = QPushButton(_t("Baixar dicionário (≈25 MB)"), self)
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(lambda: (self.hide(), self.downloadRequested.emit()))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.addWidget(self.view)
        lay.addWidget(self.btn)
        self.resize(460, 400)
        self._req = 0

    # ------------------------------------------------------------------ montagem
    def show_word(self, toks: list[dict], dictionary: Dictionary, translator: Translator, lang: str,
                  pos: QPoint):
        self._req += 1
        req = self._req
        data = self._collect(toks, dictionary)
        needs = lang != "en" and translator.can_translate_from_en(lang) and data["texts"]
        self.view.setHtml(self._html(data, lang, None, translating=bool(needs)))
        self.btn.setVisible(not data["installed"])
        self._place(pos)
        self.show()
        if needs:
            texts = data["texts"]

            def done(out):
                if req == self._req and self.isVisible():
                    sb = self.view.verticalScrollBar().value()
                    self.view.setHtml(self._html(data, lang, dict(zip(texts, out))))
                    self.view.verticalScrollBar().setValue(sb)

            run_task(lambda p: translator.translate_many_from_en(texts, lang), done, lambda m: None)

    def _collect(self, toks: list[dict], dictionary: Dictionary) -> dict:
        words = [t for t in toks if t.get("p") not in PUNCT_POS] or toks
        head = next((t for t in words if t.get("p") not in ("接頭辞", "接尾辞")), words[0])
        surface = "".join(t["s"] for t in words)
        reading = "".join(t.get("k", "") for t in words)
        original = "".join(t.get("o", t["s"]) for t in words)
        data = {
            "surface": surface, "reading": kata_to_hira(reading), "romaji": "".join(t.get("r", "") for t in words),
            "original": original if original != surface else "", "head": head, "parts": words,
            "installed": dictionary.installed(), "entries": [], "kanji": [], "texts": [], "tags": {},
        }
        if not data["installed"]:
            return data
        data["tags"] = dictionary.tags()
        # forma com kanji esperada: a forma de dicionário (帰る) vale mais que a padrão do UniDic (返る)
        kanji_form = next((f for f in (head.get("l"), head.get("lk")) if f and has_kanji(f)), "")
        cands = [surface, original, head.get("l"), kanji_form, head["s"], head.get("o"),
                 data["reading"], kata_to_hira(head.get("k", ""))]
        entries = dictionary.lookup(*[c for c in cands if c], pos1=head.get("p", ""),
                                    kanji_form=kanji_form or (surface if has_kanji(surface) else ""), limit=4)
        # mostra só a palavra reconhecida (não homônimos como 京 para きょう)
        forms = {f for f in (surface, original, head.get("l"), kanji_form, head["s"], head.get("o")) if f}
        if any(has_kanji(f) for f in forms):
            exact = [e for e in entries if forms & set(e["k"])]
        else:
            exact = [e for e in entries if not e["k"] and forms & set(e["r"])]
        entries = (exact or entries)[:1] if not exact else exact[:2]
        data["entries"] = entries
        # forma com kanji sugerida para palavras escritas só em kana
        if entries and not has_kanji(surface) and entries[0]["k"]:
            first = entries[0]["s"][0] if entries[0]["s"] else {}
            if "uk" not in first.get("m", []):
                data["kanji_hint"] = entries[0]["k"][0]
        chars = list(dict.fromkeys(KANJI_RE.findall(surface + (head.get("l") or "") + data.get("kanji_hint", ""))))
        for ch in chars:
            k = dictionary.kanji(ch)
            if k:
                data["kanji"].append((ch, k))
        # traduz cada acepção inteira (com contexto), não palavra por palavra
        texts = []
        for e in entries:
            for s in e["s"][:5]:
                texts.append("; ".join(s.get("g", [])))
                texts += [_clean_tag(data["tags"].get(p, p)) for p in s.get("p", []) if p not in JM_POS_PT]
        for _, k in data["kanji"]:
            texts.append("; ".join(k.get("m", [])[:6]))
        data["texts"] = list(dict.fromkeys(t for t in texts if t))
        return data

    # ------------------------------------------------------------------ HTML
    def _html(self, d: dict, lang: str, tr: dict | None, translating=False) -> str:
        def T(text: str) -> str:
            return tr.get(text, text) if tr else text

        def glosses(gs: list[str]) -> str:
            src = "; ".join(gs)
            return _tidy(src, T(src)) if tr else src

        pt = lang in ("pt", "pb")

        def pos_label(p: str) -> str:
            if pt:
                return jm_pos_pt(p, d["tags"])
            return T(_clean_tag(d["tags"].get(p, p)))

        tk = theme.current()
        mute = f"color:{tk.muted}"
        h = [f"<div style='font-size:26px'><b>{escape(d['surface'])}</b>"]
        if d["reading"] and d["reading"] != d["surface"]:
            h.append(f" <span style='font-size:17px; color:{tk.kana}'>【{escape(d['reading'])}】</span>")
        h.append("</div>")
        head = d["head"]
        sub = [escape(d["romaji"])] if d["romaji"] else []
        lemma = head.get("l")
        same = {d["surface"], head["s"], head.get("o"), d["original"]}
        if lemma and (lemma not in same or len(d["parts"]) > 1):
            sub.append(_t("forma de dicionário") + f": <b>{escape(lemma)}</b>")
        sub.append(_t(UNIDIC_PT.get(head.get("p", ""), head.get("p", ""))))
        h.append(f"<div style='{mute}'>{' · '.join(s for s in sub if s)}</div>")
        if d.get("kanji_hint"):
            h.append(f"<div style='margin-top:4px'>{_t('Com kanji')}: "
                     f"<b style='font-size:18px'>{escape(d['kanji_hint'])}</b></div>")
        if d["original"]:
            h.append(f"<div style='{mute}; font-size:11px'>{_t('transcrito em kana como')} "
                     f"{escape(d['original'])}</div>")
        if len(d["parts"]) > 1:
            parts = []
            for t in d["parts"]:
                extra = f" ({escape(t['l'])})" if t.get("l") and t["l"] != t["s"] else ""
                parts.append(f"{escape(t['s'])}{extra} <span style='{mute}; font-size:11px'>"
                             f"{_t(UNIDIC_PT.get(t.get('p', ''), ''))}</span>")
            h.append("<div style='margin-top:4px'>" + " + ".join(parts) + "</div>")

        if not d["installed"]:
            h.append("<hr><p>" + _t("O dicionário offline ainda não foi baixado. "
                                    "Clique no botão abaixo para baixá-lo (uma única vez).") + "</p>")
            return "".join(h)

        entries = d["entries"]
        if entries and entries[0]["s"]:
            summary = glosses(entries[0]["s"][0].get("g", []))
            h.append(f"<div style='margin-top:6px; font-size:16px'>≈ <i>{escape(summary)}</i></div>")
        if translating:
            h.append(f"<div style='{mute}; font-size:11px'>"
                     + escape(_t("traduzindo para {lang}…", lang=lang_name(lang))) + "</div>")
        elif lang != "en" and tr is None:
            h.append(f"<div style='{mute}; font-size:11px'>"
                     + escape(_t("significados em inglês — instale o tradutor para vê-los em {lang}",
                                 lang=lang_name(lang))) + "</div>")
        if not entries:
            h.append(f"<hr><p style='{mute}'>" + _t("Nenhuma entrada encontrada no dicionário.") + "</p>")
        for e in entries:
            h.append("<hr>")
            title = "、".join(e["k"][:3]) or "、".join(e["r"][:3])
            rd = "、".join(e["r"][:3]) if e["k"] else ""
            h.append(f"<div style='font-size:17px'><b>{escape(title)}</b>"
                     + (f" <span style='color:{tk.kana}'>{escape(rd)}</span>" if rd else "") + "</div><ol>")
            for s in e["s"][:5]:
                pos = ", ".join(dict.fromkeys(pos_label(p) for p in s.get("p", [])))
                orig = "; ".join(s.get("g", []))
                h.append("<li>" + (f"<span style='{mute}; font-size:11px'>{escape(pos)}</span><br>" if pos else "")
                         + escape(glosses(s.get("g", [])))
                         + (f"<br><span style='{mute}; font-size:11px'>{escape(orig)}</span>"
                            if tr and lang != "en" else "")
                         + "</li>")
            h.append("</ol>")
        if d["kanji"]:
            rows = []
            for ch, k in d["kanji"]:
                info = []
                if k.get("sc"):
                    info.append(_t("{n} traços", n=k["sc"]))
                if k.get("j"):
                    info.append(f"JLPT N{k['j']}")
                if k.get("g"):
                    info.append(_t("série {n}", n=k["g"]))
                meaning = glosses(k.get("m", [])[:6]).replace("; ", ", ")
                rows.append(
                    f"<tr><td style='font-size:34px; padding-right:10px' valign='top'>{ch}</td><td>"
                    f"<b>{escape(meaning)}</b><br>"
                    f"<span style='color:{tk.red}'>on:</span> {escape('、'.join(k.get('on', [])))}<br>"
                    f"<span style='color:{tk.green}'>kun:</span> {escape('、'.join(k.get('kun', [])))}<br>"
                    f"<span style='{mute}; font-size:11px'>{' · '.join(info)}</span></td></tr>")
            h.append("<hr><div><b>Kanji</b></div><table>" + "".join(rows) + "</table>")
        return "".join(h)

    def _place(self, pos: QPoint):
        scr = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry()
        x = min(max(geo.left(), pos.x() - 40), geo.right() - self.width())
        y = pos.y() + 18
        if y + self.height() > geo.bottom():
            y = max(geo.top(), pos.y() - self.height() - 12)
        self.move(x, y)
