# -*- coding: utf-8 -*-
"""Giọng thật + shots.py -> dòng thời gian (giây) cho từng câu, từng cảnh, từng trang phụ đề.

    CHUONG=c4 python tools/timeline.py   # in tóm tắt + ghi work/<id>/timeline.json và .srt
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import SRT, TIMELINE, VOICE_DIR  # noqa: E402
from shots import shot_takes  # noqa: E402

LEAD_IN = 3.0          # bìa + tiêu đề trước câu đầu
TAIL = 5.0             # tranh cuối đứng thêm rồi tắt dần
XFADE = 1.2            # hoà tranh khi đổi cảnh (bắt đầu trước mốc cảnh mới)
SUB_FONT = "C:/Windows/Fonts/seguisb.ttf"
SUB_SIZE = 38
SUB_WIDTH = 1640       # px trong khung 1920
SUB_LINES = 2


def _wrap(text: str, f: ImageFont.FreeTypeFont) -> list[str]:
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lines, cur = [], ""
    for w in text.split(" "):
        trial = f"{cur} {w}".strip()
        if cur and d.textlength(trial, font=f) > SUB_WIDTH:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    return lines + [cur]


def pages(text: str, t0: float, t1: float) -> list[dict]:
    """Chia câu thành trang ≤ 2 dòng, thời gian chia theo số ký tự (như video_postgres_senior write_srt)."""
    f = ImageFont.truetype(SUB_FONT, SUB_SIZE)
    lines = _wrap(text, f)
    groups = [lines[i:i + SUB_LINES] for i in range(0, len(lines), SUB_LINES)]
    total = sum(len(" ".join(g)) for g in groups)
    out, t = [], t0
    for g in groups:
        dt = (t1 - t0) * len(" ".join(g)) / total
        out.append({"t0": round(t, 3), "t1": round(t + dt, 3), "lines": g})
        t += dt
    return out


def build() -> dict:
    index = json.loads((VOICE_DIR / "index.json").read_text(encoding="utf-8"))
    t = LEAD_IN
    shots, takes, subs = [], [], []
    for (sid, title, _a, _b, cams), mine in shot_takes():
        start = 0.0 if not shots else t
        for tk in mine:
            if tk["id"] not in index:
                raise SystemExit(f"Thiếu giọng {tk['id']} — chạy tools/make_voice.py trước")
            dur = index[tk["id"]]["dur"]
            takes.append({"id": tk["id"], "at": round(t, 3), "dur": dur})
            if tk["kind"] == "body":
                # giữ phụ đề qua khoảng nghỉ ngắn trong đoạn để chữ không nhấp nháy
                hold = tk["pause_after"] if tk["pause_after"] < 0.5 else 0.2
                subs += pages(tk["text"], t, t + dur + hold)
            t += dur + tk["pause_after"]
        if shots:
            shots[-1]["t1"] = round(start, 3)
        shots.append({"id": sid, "title": title, "t0": round(start, 3), "t1": None, "cams": cams})
    shots[-1]["t1"] = round(t + TAIL, 3)
    return {"duration": round(t + TAIL, 3), "xfade": XFADE, "shots": shots, "takes": takes, "subs": subs}


def srt(subs: list[dict]) -> str:
    def ts(s: float) -> str:
        ms = int(round(s * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(s['t0'])} --> {ts(s['t1'])}\n" + "\n".join(s["lines"]) + "\n"
                     for i, s in enumerate(subs, 1))


def main() -> None:
    tl = build()

    TIMELINE.write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    SRT.write_text(srt(tl["subs"]), encoding="utf-8")
    for s in tl["shots"]:
        print(f"{s['id']:26s} {s['t0'] / 60:5.2f}–{s['t1'] / 60:5.2f} phút ({s['t1'] - s['t0']:6.1f}s) {s['cams']}")
    print(f"Tổng {tl['duration'] / 60:.2f} phút · {len(tl['subs'])} trang phụ đề")


if __name__ == "__main__":
    main()
