# -*- coding: utf-8 -*-
"""Văn bản nguồn của chương -> danh sách câu đọc (take) có mã. Nguồn là sự thật duy nhất của lời đọc.

Mỗi take: {"id", "kind" ("heading"|"body"), "para", "src_line", "text" (chữ gốc, dùng cho phụ đề),
           "spoken" (chữ đưa cho VieNeu), "pause_after" (giây im sau take)}.

    CHUONG=c4 python tools/kich_ban.py      # kiểm + ghi work/<id>/script.json và chuong/<id>/KICH_BAN_DOC.md
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import CFG, SCRIPT_JSON, SCRIPT_MD, SOURCE  # noqa: E402

LEXICON = ROOT / "tools" / "lexicon.json"   # cả cuốn sách dùng chung

_spec = importlib.util.spec_from_file_location(
    "postgres_script_model", ROOT.parent / "video_postgres_senior" / "tools" / "script_model.py")
_pg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pg)
numbers_to_words = _pg.numbers_to_words  # đọc số thành chữ, dùng chung với video PostgreSQL

MIN_WORDS = 7            # câu ngắn hơn gộp với câu kề (VieNeu hay "chạy" trên câu quá ngắn)
MAX_WORDS = 30           # câu dài hơn chia đôi ở ranh giới mệnh đề gần giữa nhất
BOUNDARY = (".", ":", ";", ",", "?", "!", "—")
PAUSE_IN_PARA = 0.25
PAUSE_PARA = 0.75
PAUSE_HEADING = 1.3
WORDS_PER_FILM_MIN = 229   # Chương III: 4.095 từ -> 17,84 phút phim (giọng Đức Trí + nghỉ + bìa)
ROMAN = {"I": "một", "II": "hai", "III": "ba", "IV": "bốn", "V": "năm", "VI": "sáu"}
SKIP_HEADING_LEVELS = {1}  # "# Quyển thứ nhất. III" chỉ là nhãn tệp, trùng nội dung H2+H3 -> không đọc


def takes(text: str) -> list[str]:
    """Bộ tách của Ngày 25/26 (tools/prepare_n26.py): không sửa ký tự nào, ghép lại bằng 1 dấu cách ra đúng `text`."""
    out: list[str] = []
    for p in (p for p in re.split(r"(?<=[.?!»])\s+", text) if p):
        if out and (len(out[-1].split()) < MIN_WORDS or len(p.split()) < MIN_WORDS):
            out[-1] = f"{out[-1]} {p}"
        else:
            out.append(p)
    if len(out) > 1 and len(out[-1].split()) < MIN_WORDS:
        out[-2:] = [f"{out[-2]} {out[-1]}"]
    out = [q for p in out for q in halve(p)]
    assert " ".join(out) == text, (text, out)
    return out


def halve(piece: str) -> list[str]:
    words = piece.split(" ")
    if len(words) <= MAX_WORDS:
        return [piece]
    cuts = [i for i, w in enumerate(words[:-1], 1) if w.rstrip("»").endswith(BOUNDARY) or words[i] in ("—",)]
    cuts = [c for c in cuts if MIN_WORDS <= c <= len(words) - MIN_WORDS] or [len(words) // 2]
    i = min(cuts, key=lambda c: (not words[c - 1].endswith((".", ":", "?", "!", ";")), abs(c - len(words) / 2)))
    return halve(" ".join(words[:i])) + halve(" ".join(words[i:]))


def load_lexicon() -> dict[str, str]:
    data = json.loads(LEXICON.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def to_spoken(text: str, lexicon: dict[str, str]) -> str:
    for word in sorted(lexicon, key=len, reverse=True):
        flags = 0 if any(c.isupper() for c in word) else re.IGNORECASE
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lexicon[word], text, flags=flags)
    text = numbers_to_words(text)
    text = text.replace("«", "").replace("»", "").replace('"', "")
    text = text.replace("...", ".").replace("…", ",").replace("!", ".")
    text = re.sub(r"\s*—\s*", ", ", text)
    text = re.sub(r"\s*[()]\s*", ", ", text)
    text = re.sub(r"\s+([,.?;:])", r"\1", text)
    text = re.sub(r",\s*([,.?;:])", r"\1", text)
    text = re.sub(r"([?.;:])\s*[.,]", r"\1", text)
    text = re.sub(r"^[,\s]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _plain(md: str) -> str:
    return re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", md).strip()


def blocks() -> list[dict]:
    """Heading và đoạn văn theo thứ tự nguồn, kèm số dòng."""
    out = []
    for n, line in enumerate(SOURCE.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            out.append({"kind": "heading", "level": len(m.group(1)), "text": _plain(m.group(2)), "line": n})
        else:
            out.append({"kind": "body", "level": 0, "text": _plain(line), "line": n})
    return out


def heading_spoken(text: str) -> str:
    m = re.match(r"^([IVX]+)\.\s+(.*)$", text)
    return f"Chương {ROMAN[m.group(1)]}. {m.group(2)}." if m else text.rstrip(".") + "."


def load_takes() -> list[dict]:
    lex = load_lexicon()
    out: list[dict] = []
    para = 0
    for b in blocks():
        if b["kind"] == "heading":
            if b["level"] in SKIP_HEADING_LEVELS:
                continue
            para += 1
            out.append({"kind": "heading", "para": para, "src_line": b["line"], "text": b["text"],
                        "spoken": to_spoken(heading_spoken(b["text"]), lex), "pause_after": PAUSE_HEADING})
            continue
        para += 1
        pieces = takes(b["text"])
        for k, piece in enumerate(pieces):
            last = k == len(pieces) - 1
            out.append({"kind": "body", "para": para, "src_line": b["line"], "text": piece,
                        "spoken": to_spoken(piece, lex), "pause_after": PAUSE_PARA if last else PAUSE_IN_PARA})
    for i, t in enumerate(out, 1):
        t["id"] = f"S{i:03d}"
    return [{"id": t.pop("id"), **t} for t in out]


FOREIGN = re.compile(r"[fjwzFJWZ]|\b(?:[bcdghklmnpstv][bcdfghklmnpqrstvxz]|[a-z]*(?:ov|ich|sk)\b)", re.IGNORECASE)
VI_CLUSTERS = ("ch", "gh", "gi", "kh", "ng", "nh", "ph", "qu", "th", "tr")


def foreign_tokens(spoken: str) -> list[str]:
    bad = []
    for w in re.findall(r"\w+", spoken):
        lw = w.lower()
        if re.search(r"[fjwz]", lw):
            bad.append(w)
        elif re.match(r"^[bcdghklmnpqrstvx]{2}", lw) and not lw.startswith(VI_CLUSTERS) and lw not in ("xcơ", "cli"):
            bad.append(w)
    return bad


def check(ts: list[dict]) -> None:
    src_body = [b["text"] for b in blocks() if b["kind"] == "body"]
    rebuilt: dict[int, list[str]] = {}
    for t in ts:
        if t["kind"] == "body":
            rebuilt.setdefault(t["src_line"], []).append(t["text"])
    assert [" ".join(v) for v in rebuilt.values()] == src_body, "ghép lại không ra đúng văn bản nguồn"
    for t in ts:
        bad = foreign_tokens(t["spoken"])
        if bad:
            print(f"  ! {t['id']} còn chữ ngoại chưa phiên âm: {bad}")


def write_md(ts: list[dict], lex: dict[str, str]) -> None:
    lines = [
        f"# Kịch bản đọc — Anh em nhà Karamazov, {CFG['ten']}",
        "",
        f"> Sinh tự động bởi `tools/kich_ban.py` từ `{CFG['nguon']}` (bản sao của `{CFG['nguon_goc']}`).",
        "> Đừng sửa tay file này — sửa nguồn, `tools/lexicon.json` hoặc mục `lech` trong chuong.json rồi chạy lại.",
        "",
        "## Chỗ lệch so với văn bản gốc (luật 4: ghi rõ, kèm lý do)",
        "",
        "- **Không đọc** heading cấp 1 (`Quyển thứ nhất. …`): đây là nhãn tệp, trùng nội dung hai heading dưới.",
        "- Heading số La Mã (`IV. …`) được đọc là `Chương bốn. …`; phụ đề giữ số La Mã.",
        "- Dấu `« »`, `—`, ngoặc đơn, `...` chỉ đổi trong chữ đưa cho giọng (thành dấu phẩy/chấm) để VieNeu ngắt hơi;",
        "  phụ đề giữ nguyên.",
        "- Tên riêng và câu tiếng nước ngoài đọc theo phiên âm dưới đây; phụ đề giữ chữ gốc.",
        *[f"- {x}" for x in CFG.get("lech", [])],
        "",
        "| Chữ gốc | Giọng đọc |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in lex.items() if any(k.lower() in t["text"].lower() for t in ts)],
        "",
        f"## Các câu đọc ({len(ts)} take)",
        "",
    ]
    for t in ts:
        lines.append(f"- **{t['id']}** · dòng {t['src_line']} · {t['text']}")
        if t["spoken"] != t["text"]:
            lines.append(f"  - đọc: {t['spoken']}")
    SCRIPT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ts = load_takes()
    check(ts)
    SCRIPT_JSON.parent.mkdir(parents=True, exist_ok=True)
    SCRIPT_JSON.write_text(json.dumps(ts, ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(ts, load_lexicon())
    words = [len(t["text"].split()) for t in ts]
    print(f"{len(ts)} take · {sum(words)} từ · take dài nhất {max(words)} từ · ngắn nhất {min(words)} từ")
    print(f"Ước phim ~{sum(words) / WORDS_PER_FILM_MIN:.1f} phút (đo ở Chương III: {WORDS_PER_FILM_MIN} từ/phút phim)")


if __name__ == "__main__":
    main()
