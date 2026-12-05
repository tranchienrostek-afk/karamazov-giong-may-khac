# -*- coding: utf-8 -*-
"""Tờ khung CHUYỂN CẢNH lấy từ MP4 cuối: mỗi điểm đổi tranh lấy 1 khung ngay giữa lúc hoà (t1 của cảnh trước),
thêm khung đầu và khung cuối phim. Dùng để soi viền đen / giật / tranh sai chỗ trên sản phẩm thật.

    CHUONG=c4 python tools/transition_sheet.py work/c4/render/output_v1_karamazov_q1_c4.mp4
    -> work/<id>/chuyen_canh.jpg
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import TIMELINE, WORK  # noqa: E402

TILE_W, TILE_H, COLS = 480, 270, 5


def grab(mp4: Path, t: float) -> Image.Image:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1",
         "-vf", f"scale={TILE_W}:{TILE_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (TILE_W, TILE_H), raw)


def main() -> None:
    mp4 = Path(sys.argv[1])
    tl = json.loads(TIMELINE.read_text(encoding="utf-8"))
    points = [(3.0, "bìa")] + [(s["t1"], f"hết {s['id']}") for s in tl["shots"][:-1]]
    points.append((tl["duration"] - 4.0, "trước khi tối dần"))
    rows = -(-len(points) // COLS)
    sheet = Image.new("RGB", (COLS * TILE_W, rows * (TILE_H + 22)), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 15)
    for i, (t, label) in enumerate(points):
        x, y = (i % COLS) * TILE_W, (i // COLS) * (TILE_H + 22)
        sheet.paste(grab(mp4, t), (x, y + 22))
        draw.text((x + 4, y + 2), f"{int(t // 60)}:{t % 60:05.2f} {label}", fill=(250, 210, 60), font=font)
    out = WORK / "chuyen_canh.jpg"
    sheet.save(out, quality=85)
    print(f"{len(points)} khung -> {out}")


if __name__ == "__main__":
    main()
