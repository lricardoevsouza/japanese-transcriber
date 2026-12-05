"""Gera assets/jlpt.tsv (forma, leitura, nível) a partir das listas abertas de vocabulário do JLPT.

Fonte: https://github.com/jamsinclair/open-anki-jlpt-decks (MIT), baseadas nas listas de
Jonathan Waller (tanos.co.uk, CC BY). Uso: python scripts/make_jlpt.py <pasta com n1.csv … n5.csv>
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAREN = re.compile(r"[（(][^）)]*[）)]")


def forms(text: str) -> list[str]:
    """'(花を〜) 生ける, 活ける' → ['生ける', '活ける']; afixos ('～派', '片～') ficam de fora."""
    out = []
    for part in re.split(r"[,、/;；]", PAREN.sub("", text)):
        part = part.strip()
        if not part or "～" in part or "〜" in part or " " in part:
            continue
        out.append(part)
    return out


def main(src: Path):
    best: dict[tuple[str, str], int] = {}
    for n in range(5, 0, -1):          # do N5 ao N1: vale o nível mais fácil em que a palavra aparece
        with open(src / f"n{n}.csv", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                readings = forms(row["reading"]) or [""]
                for form in forms(row["expression"]):
                    for rd in readings:
                        best.setdefault((form, rd), n)
    out = ROOT / "assets" / "jlpt.tsv"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# JLPT vocabulary — open-anki-jlpt-decks (MIT) / tanos.co.uk (CC BY)\n")
        for (form, rd), n in sorted(best.items(), key=lambda kv: (-kv[1], kv[0])):
            f.write(f"{form}\t{rd}\t{n}\n")
    print(f"{len(best)} entradas → {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
