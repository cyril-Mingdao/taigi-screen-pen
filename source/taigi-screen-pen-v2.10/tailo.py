# -*- coding: utf-8 -*-
"""
臺羅數字調 → 調符 即時轉換
著作權所有 (c) 2026 詹宗龍（臺中明道中學）
本程式是自由軟體，依 GNU Affero 通用公共授權條款 第 3 版（AGPL-3.0-only）授權，可自由使用、修改、散布；
不附任何擔保。授權全文見同資料夾的 LICENSE。
SPDX-License-Identifier: AGPL-3.0-only

規則依教育部《臺灣台語羅馬字拼音方案》標調位置：
  a > oo > e/o > iu、ui 標後字 > i/u > 成音節 ng/m/n
1、4 調不標調符；0（輕聲）與無效拼寫保持原樣。
"""
import re
import unicodedata

TONE_MARK = {
    "2": "́",  # á
    "3": "̀",  # à
    "5": "̂",  # â
    "6": "̌",  # ǎ
    "7": "̄",  # ā
    "8": "̍",  # a̍
    "9": "̋",  # a̋
}

_SYLLABLE = re.compile(
    r"^(?:tsh|chh|ph|th|kh|ts|ch|ng|[pbtlkghsjmn])?"
    r"(?:[aeiou]+|ng|m)"
    r"(?:nn|ng|[mnptkh])*h?$",
    re.IGNORECASE,
)

_LETTER = r"A-Za-zÀ-ɏḀ-ỿ̀-ͯ"
_CANDIDATE = re.compile(rf"(?<![{_LETTER}0-9])([{_LETTER}]+)([1-9])(?![0-9])")


def _strip_marks(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def _mark_index(base: str) -> int:
    s = base.lower()
    if "a" in s:
        return s.index("a")
    if "oo" in s:
        return s.index("oo")
    eo = [i for i, c in enumerate(s) if c in "eo"]
    if eo:
        return eo[0]
    for pair in ("iu", "ui"):
        if pair in s:
            return s.index(pair) + 1
    iu = [i for i, c in enumerate(s) if c in "iu"]
    if iu:
        return iu[-1]
    if "ng" in s:
        return s.index("ng")
    for c in "mn":
        if c in s:
            return s.index(c)
    return -1


def syllable_with_tone(letters: str, tone: str):
    """'gua','2' -> 'guá'；不是合理臺羅音節則回傳 None。"""
    base = _strip_marks(letters)
    if not _SYLLABLE.match(base):
        return None
    if tone in ("1", "4"):
        return base
    i = _mark_index(base)
    if i < 0:
        return None
    return unicodedata.normalize("NFC", base[: i + 1] + TONE_MARK[tone] + base[i + 1:])


def convert_number_tones(text: str) -> str:
    """把字串中所有「音節+數字調」轉成調符式，其餘文字（含漢字）不動。"""
    def repl(m):
        out = syllable_with_tone(m.group(1), m.group(2))
        return out if out is not None else m.group(0)
    return _CANDIDATE.sub(repl, text)


if __name__ == "__main__":
    for t in ["Tai5-gi2", "gua2 ai3 li2", "tsiah8 png7", "kiu2 sui2", "ng5", "hm7", "khoo3",
              "Lak8", "第2課", "B1", "tshing1"]:
        print(t, "->", convert_number_tones(t))
