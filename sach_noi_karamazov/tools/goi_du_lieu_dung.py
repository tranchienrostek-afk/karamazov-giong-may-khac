# -*- coding: utf-8 -*-
"""Đóng gói DỮ LIỆU dựng một chương (tranh + giọng + timeline) để gửi máy khác qua relay (riêng tư, không lên GitHub).

    CHUONG=q2c2 python tools/goi_du_lieu_dung.py [D:/relay_out]   -> <thư mục>/<id>_du_lieu_dung.zip

Trong zip, đường dẫn bắt đầu bằng `sach_noi_karamazov/` → giải nén ngay tại gốc repo ở máy kia là khớp chỗ.
Code dựng đi đường khác (repo công khai karamazov-giong-may-khac). Tranh chỉ lấy đúng các cảnh của chương.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import ID, SHOTS, SRT, TIMELINE, VOICE_DIR, WORK  # noqa: E402

EXTS = (".png", ".jpg", ".jpeg", ".webp")


def asset(sid: str) -> Path:
    for e in EXTS:
        p = ROOT / "assets" / f"{sid}{e}"
        if p.exists():
            return p
    raise SystemExit(f"Thiếu tranh assets/{sid}.* — chưa cài đủ tranh, chưa gửi được.")


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "D:/relay_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = [asset(s[0]) for s in SHOTS]
    files += [TIMELINE, WORK / "script.json", SRT, VOICE_DIR / "index.json", *sorted(VOICE_DIR.glob("S*.wav"))]
    missing = [p for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"Thiếu: {[str(p) for p in missing[:5]]}")
    out = out_dir / f"{ID}_du_lieu_dung.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:      # png/wav nén thêm chẳng được bao nhiêu
        for p in files:
            z.write(p, "sach_noi_karamazov/" + p.relative_to(ROOT).as_posix())
    wavs = sum(1 for p in files if p.suffix == ".wav")
    print(f"{out}  {out.stat().st_size / 2**20:.1f} MB · {len(SHOTS)} tranh · {wavs} câu giọng")


if __name__ == "__main__":
    main()
