"""Dicionário offline (JMdict + KANJIDIC2 via jmdict-simplified) em SQLite."""
from __future__ import annotations

import io
import json
import sqlite3
import threading
import zipfile
from typing import Callable

import requests

from .paths import dict_dir
from .i18n import t

RELEASE_API = "https://api.github.com/repos/scriptin/jmdict-simplified/releases/latest"
DB_VERSION = 1

# classe gramatical do UniDic → prefixos das classes do JMdict
POS_MAP = {
    "助詞": ("prt",), "助動詞": ("aux", "cop"), "動詞": ("v",), "形容詞": ("adj-i", "adj-ix"),
    "形状詞": ("adj-na",), "名詞": ("n", "num", "pn"), "副詞": ("adv",), "代名詞": ("pn",),
    "接続詞": ("conj",), "感動詞": ("int",), "連体詞": ("adj-pn",), "接尾辞": ("suf", "n-suf", "ctr"),
    "接頭辞": ("pref",),
}


class Dictionary:
    def __init__(self):
        self.path = dict_dir() / "jmdict.sqlite"
        self._local = threading.local()

    def installed(self) -> bool:
        if not self.path.exists():
            return False
        try:
            row = self._db().execute("SELECT v FROM meta WHERE k='version'").fetchone()
            return row is not None and int(row[0]) == DB_VERSION
        except Exception:
            return False

    def _db(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(str(self.path))
            self._local.conn = c
        return c

    # ------------------------------------------------------------ instalação
    def install(self, progress: Callable[[str, float], None] | None = None) -> None:
        def prog(msg, f):
            if progress:
                progress(msg, f)

        prog(t("Consultando versão do dicionário"), 0)
        rel = requests.get(RELEASE_API, timeout=30, headers={"Accept": "application/vnd.github+json"}).json()
        assets = rel.get("assets", [])

        def find(prefix):
            for a in assets:
                n = a["name"]
                if n.startswith(prefix) and n.endswith(".json.zip"):
                    return a["browser_download_url"]
            raise RuntimeError(f"Arquivo {prefix}* não encontrado na release do jmdict-simplified")

        jm_url = find("jmdict-eng-3")
        kd_url = find("kanjidic2-en-")

        def download(url, label):
            out = io.BytesIO()
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or 0)
                for chunk in r.iter_content(1 << 18):
                    out.write(chunk)
                    prog(label, out.tell() / total if total else 0)
            with zipfile.ZipFile(out) as z:
                name = next(n for n in z.namelist() if n.endswith(".json"))
                return json.loads(z.read(name).decode("utf-8"))

        jm = download(jm_url, t("Baixando dicionário de palavras (JMdict)"))
        kd = download(kd_url, t("Baixando dicionário de kanji (KANJIDIC2)"))

        prog(t("Criando índice do dicionário"), 0.0)
        tmp = self.path.with_suffix(".tmp")
        if tmp.exists():
            tmp.unlink()
        db = sqlite3.connect(str(tmp))
        db.executescript(
            """
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE entries(id INTEGER PRIMARY KEY, common INTEGER, data TEXT);
            CREATE TABLE keys(key TEXT, entry_id INTEGER, is_kanji INTEGER);
            CREATE TABLE kanji(ch TEXT PRIMARY KEY, data TEXT);
            """
        )
        db.execute("INSERT INTO meta VALUES('tags', ?)", (json.dumps(jm.get("tags", {}), ensure_ascii=False),))
        words = jm.get("words", [])
        n = len(words) or 1
        for i, w in enumerate(words):
            kanji = [k["text"] for k in w.get("kanji", [])]
            kana = [k["text"] for k in w.get("kana", [])]
            common = any(k.get("common") for k in w.get("kanji", []) + w.get("kana", []))
            senses = []
            for s in w.get("sense", []):
                senses.append({
                    "p": s.get("partOfSpeech", []),
                    "g": [g["text"] for g in s.get("gloss", [])],
                    "m": s.get("misc", []),
                    "i": s.get("info", []),
                })
            data = json.dumps({"k": kanji, "r": kana, "s": senses}, ensure_ascii=False)
            eid = int(w["id"])
            db.execute("INSERT INTO entries VALUES(?,?,?)", (eid, int(common), data))
            db.executemany("INSERT INTO keys VALUES(?,?,1)", [(k, eid) for k in kanji])
            db.executemany("INSERT INTO keys VALUES(?,?,0)", [(k, eid) for k in kana])
            if i % 5000 == 0:
                prog(t("Criando índice do dicionário"), i / n * 0.9)
        for c in kd.get("characters", []):
            rm = c.get("readingMeaning") or {}
            on, kun, mean = [], [], []
            for g in rm.get("groups", []):
                for r in g.get("readings", []):
                    if r["type"] == "ja_on":
                        on.append(r["value"])
                    elif r["type"] == "ja_kun":
                        kun.append(r["value"])
                mean += [m["value"] for m in g.get("meanings", []) if m.get("lang", "en") == "en"]
            misc = c.get("misc", {})
            sc = misc.get("strokeCounts") or [None]
            data = {"on": on, "kun": kun, "m": mean, "sc": sc[0], "g": misc.get("grade"),
                    "j": misc.get("jlptLevel"), "f": misc.get("frequency")}
            db.execute("INSERT INTO kanji VALUES(?,?)", (c["literal"], json.dumps(data, ensure_ascii=False)))
        db.execute("CREATE INDEX idx_keys ON keys(key)")
        db.execute("INSERT INTO meta VALUES('version', ?)", (str(DB_VERSION),))
        db.execute("INSERT INTO meta VALUES('source', ?)", (rel.get("tag_name", ""),))
        db.commit()
        db.close()
        conn = getattr(self._local, "conn", None)
        if conn:
            conn.close()
            self._local.conn = None
        tmp.replace(self.path)
        prog(t("Dicionário instalado"), 1.0)

    # ------------------------------------------------------------ consulta
    def tags(self) -> dict:
        if not hasattr(self, "_tags"):
            try:
                row = self._db().execute("SELECT v FROM meta WHERE k='tags'").fetchone()
                self._tags = json.loads(row[0]) if row else {}
            except Exception:
                self._tags = {}
        return self._tags

    def lookup(self, *candidates: str, pos1: str = "", kanji_form: str = "", limit: int = 5) -> list[dict]:
        """Busca entradas. Ordena por: forma com kanji esperada (kanji_form), compatibilidade com a
        classe gramatical do UniDic (pos1), ordem dos candidatos, palavras comuns."""
        if not self.installed():
            return []
        db = self._db()
        prefixes = POS_MAP.get(pos1, ())
        seen, results = set(), []
        for rank, key in enumerate(c for c in dict.fromkeys(candidates) if c):
            rows = db.execute(
                "SELECT e.id, e.common, e.data, k.is_kanji FROM keys k JOIN entries e ON e.id=k.entry_id "
                "WHERE k.key=?", (key,)).fetchall()
            for eid, common, data, is_kanji in rows:
                if eid in seen:
                    continue
                seen.add(eid)
                d = json.loads(data)
                pos_ok = any(p.startswith(prefixes) for s in d["s"] for p in s.get("p", [])) if prefixes else False
                kf = bool(kanji_form) and kanji_form in d["k"]
                d["common"] = bool(common)
                d["_score"] = (-kf, -pos_ok, rank, -common, -is_kanji, eid)
                results.append(d)
        results.sort(key=lambda d: d["_score"])
        return results[:limit]

    def prefers_kanji(self, kanji: str, kana: str) -> bool:
        """True se `kanji` é uma forma comum de escrever `kana` e a palavra não é 'geralmente em kana'."""
        if not self.installed():
            return False
        rows = self._db().execute(
            "SELECT e.common, e.data FROM keys k JOIN entries e ON e.id=k.entry_id WHERE k.key=? AND k.is_kanji=1",
            (kanji,)).fetchall()
        for common, data in rows:
            d = json.loads(data)
            if not common or kana not in d["r"]:
                continue
            first = d["s"][0] if d["s"] else {}
            if "uk" in first.get("m", []):
                return False
            return True
        return False

    def kanji(self, ch: str) -> dict | None:
        if not self.installed():
            return None
        row = self._db().execute("SELECT data FROM kanji WHERE ch=?", (ch,)).fetchone()
        return json.loads(row[0]) if row else None
