# -*- coding: utf-8 -*-
"""Đọc KICH_BAN_v2.md -> danh sách nhịp (beat). Kịch bản là nguồn sự thật duy nhất của lời đọc.

Mỗi nhịp: {"id", "scene", "text" (chữ gốc, dùng cho phụ đề), "spoken" (chữ cho VieNeu), "silent_s" (nhịp không lời)}.
    python tools/script_model.py      # in bảng nhịp để kiểm
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "KICH_BAN_v2.md"
LEXICON = ROOT / "tools" / "lexicon.json"

SCENE_RE = re.compile(r"^## (S\d\d) \| (.+)$")
SPOKEN_RE = re.compile(r"^- \*\*(B\w+)\*\* · Lời[^:]*: (.+)$")
SILENT_RE = re.compile(r"^- \*\*(B\w+)\*\* · \(không lời, khoảng (\d+) giây\)")

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _under_1000(n: int, full: bool) -> str:
    h, t, u = n // 100, (n // 10) % 10, n % 10
    out = []
    if full or h:
        out.append(f"{DIGITS[h]} trăm")
    if t == 0:
        if u and (full or h):
            out.append("linh")
        if u:
            out.append(DIGITS[u])
        return " ".join(out)
    out.append("mười" if t == 1 else f"{DIGITS[t]} mươi")
    if u == 1 and t > 1:
        out.append("mốt")
    elif u == 5:
        out.append("lăm")
    elif u:
        out.append(DIGITS[u])
    return " ".join(out)


def vi_number(n: int) -> str:
    """Số nguyên -> chữ tiếng Việt (đủ dùng tới hàng tỉ)."""
    if n == 0:
        return "không"
    parts, units = [], ["", "nghìn", "triệu", "tỉ"]
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        full = i < len(groups) - 1
        parts.append((_under_1000(g, full) + " " + units[i]).strip())
    return " ".join(parts)


def numbers_to_words(text: str) -> str:
    return re.sub(r"\d{1,3}(?:\.\d{3})+|\d+", lambda m: vi_number(int(m.group().replace(".", ""))), text)


def load_lexicon() -> dict[str, str]:
    data = json.loads(LEXICON.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def to_spoken(text: str, lexicon: dict[str, str]) -> str:
    for word in sorted(lexicon, key=len, reverse=True):
        flags = 0 if any(c.isupper() for c in word) else re.IGNORECASE
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lexicon[word], text, flags=flags)
    text = numbers_to_words(text)
    text = text.replace("…", ",").replace("!", ".").replace('"', "")
    text = re.sub(r"([?.])\s*\.", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def load_beats() -> list[dict]:
    lex = load_lexicon()
    beats, scene = [], None
    for line in SCRIPT.read_text(encoding="utf-8").splitlines():
        m = SCENE_RE.match(line)
        if m:
            scene = m.group(1)
            continue
        m = SPOKEN_RE.match(line)
        if m:
            text = m.group(2).strip()
            beats.append({"id": m.group(1), "scene": scene, "text": text,
                          "spoken": to_spoken(text, lex), "silent_s": 0.0})
            continue
        m = SILENT_RE.match(line)
        if m:
            beats.append({"id": m.group(1), "scene": scene, "text": "", "spoken": "",
                          "silent_s": float(m.group(2))})
    ids = [b["id"] for b in beats]
    if len(ids) != len(set(ids)):
        raise SystemExit("Trùng mã nhịp trong kịch bản")
    return beats


if __name__ == "__main__":
    bs = load_beats()
    for b in bs:
        print(f"{b['scene']} {b['id']:6s} {b['spoken'] or '(im ' + str(b['silent_s']) + 's)'}")
    print(len(bs), "nhịp ·", sum(1 for b in bs if b["spoken"]), "có lời")
