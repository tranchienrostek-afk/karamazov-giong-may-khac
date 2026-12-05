# -*- coding: utf-8 -*-
"""Gán câu đọc vào cảnh. Danh sách cảnh nằm trong chuong/<id>/chuong.json ("canh"): tranh nào phủ đoạn văn nào,
camera đi thế nào. Thời lượng tranh = tổng giọng + nghỉ của các câu thuộc khoảng dòng đó (xem timeline.py).
Ảnh ở assets/<id>.png (brief.py install ghi đúng tên này); một id có thể dùng lại tranh của chương trước.

    CHUONG=c4 python tools/shots.py      # in bảng cảnh -> câu, kiểm phủ kín
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import SHOTS, SOFT_SHOTS  # noqa: E402,F401
from kich_ban import load_takes  # noqa: E402

# Tranh mềm (cắt từ ảnh ghép, phóng từ ảnh nhỏ): camera chỉ đẩy/kéo 40 % mức thường. Danh sách: "tranh_mem" của chương.
SOFT_ZOOM = 0.4


def shot_takes() -> list[tuple[tuple, list[dict]]]:
    """Gán từng take vào cảnh theo dòng nguồn; báo lỗi nếu take nào không thuộc cảnh nào hoặc thuộc hai cảnh."""
    takes = load_takes()
    out = []
    used: set[str] = set()
    for shot in SHOTS:
        _, _, a, b, _ = shot
        mine = [t for t in takes if a <= t["src_line"] <= b]
        if not mine:
            raise SystemExit(f"Cảnh {shot[0]} không có câu nào (dòng {a}-{b})")
        if used & {t["id"] for t in mine}:
            raise SystemExit(f"Cảnh {shot[0]} chồng lên cảnh trước")
        used |= {t["id"] for t in mine}
        out.append((shot, mine))
    orphan = [t["id"] for t in takes if t["id"] not in used]
    if orphan:
        raise SystemExit(f"Câu chưa có cảnh: {orphan}")
    return out


if __name__ == "__main__":
    total = 0
    for (sid, title, a, b, cams), mine in shot_takes():
        words = sum(len(t["text"].split()) for t in mine)
        total += words
        print(f"{sid:28s} {mine[0]['id']}-{mine[-1]['id']} {len(mine):3d} câu {words:4d} từ  {title}")
    print(f"{len(SHOTS)} cảnh · {total} từ · trung bình {total / len(SHOTS):.0f} từ/cảnh")
