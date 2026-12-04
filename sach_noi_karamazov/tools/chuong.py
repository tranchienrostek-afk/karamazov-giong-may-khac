# -*- coding: utf-8 -*-
"""Chương đang làm, chọn bằng biến môi trường CHUONG (c3, c4, …). Mọi công cụ lấy đường dẫn và cấu hình từ đây.

    CHUONG=c4 python tools/kich_ban.py

chuong/<id>/chuong.json    cấu hình chương (nguồn, tiêu đề bìa, tên phim, cảnh, tranh mềm, chỗ lệch kịch bản)
chuong/<id>/prompts.json   tranh của chương (thẻ nhân vật mới + cảnh); phong cách chung ở tools/sach.json
chuong/<id>/KICH_BAN_DOC.md  sinh bởi kich_ban.py
work/<id>/                 tệp sinh ra: script.json, voice/, timeline.json, .srt, render/ (khi D: thiếu chỗ)
assets/                    tranh của cả cuốn sách (thẻ nhân vật dùng lại giữa các chương)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOK = json.loads((ROOT / "tools" / "sach.json").read_text(encoding="utf-8"))


def _load() -> tuple[str, dict]:
    cid = os.environ.get("CHUONG", "").strip()
    known = sorted(p.name for p in (ROOT / "chuong").iterdir() if (p / "chuong.json").exists())
    if cid not in known:
        raise SystemExit(f"Đặt biến CHUONG là một trong {known} (vd: CHUONG=c4 python tools/...). Đang là: {cid!r}")
    return cid, json.loads((ROOT / "chuong" / cid / "chuong.json").read_text(encoding="utf-8"))


ID, CFG = _load()
DIR = ROOT / "chuong" / ID
WORK = ROOT / "work" / ID
SOURCE = ROOT / CFG["nguon"]
SCRIPT_JSON = WORK / "script.json"
SCRIPT_MD = DIR / "KICH_BAN_DOC.md"
PROMPTS = DIR / "prompts.json"
VOICE_DIR = WORK / "voice"
TIMELINE = WORK / "timeline.json"
SRT = WORK / f"karamazov_{ID}.srt"
SHOTS = [(s[0], s[1], s[2], s[3], s[4]) for s in CFG["canh"]]
SOFT_SHOTS = frozenset(CFG.get("tranh_mem", []))
COVER_ROWS = CFG["tieu_de_bia"]
OUT_NAME = CFG["phim"]
RENDER_DIRS = (Path(f"D:/render_tmp/karamazov_{ID}"), WORK / "render")
BRIEF_DIR = ROOT / "design_request" / CFG["goi_anh"]
SPEC = ROOT / "design_request" / f"spec_{ID}.json"
