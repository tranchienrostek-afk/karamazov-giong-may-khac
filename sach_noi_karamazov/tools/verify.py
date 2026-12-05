# -*- coding: utf-8 -*-
"""Kiểm MP4 thành phẩm: kích thước/fps, độ dài so với timeline, giải mã trọn, LUFS + true peak, phụ đề cuối nằm trong
video; ghi danh sách mốc câu có tên Nga cho chủ nghe (work/nghe_ten.txt).

    CHUONG=c4 python tools/verify.py <mp4>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import TIMELINE, VOICE_DIR, WORK  # noqa: E402
from kich_ban import load_lexicon, load_takes  # noqa: E402

MAX_DRIFT = 0.25


def probe(mp4: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def loudness(mp4: Path) -> tuple[float, float]:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-map", "0:a", "-af",
                          "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    summary = err[err.rfind("Summary:"):]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    tp = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary).group(1))
    return i, tp


def full_decode(mp4: Path) -> list[str]:
    err = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return [x for x in err.splitlines() if x.strip()]


def fmt(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def main() -> None:
    mp4 = Path(sys.argv[1])
    tl = json.loads(TIMELINE.read_text(encoding="utf-8"))
    info = probe(mp4)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    dur = float(info["format"]["duration"])
    vdur, adur = float(v.get("duration", dur)), float(a.get("duration", dur))
    checks = []
    checks.append(("Kích thước", f"{v['width']}x{v['height']} @ {v['r_frame_rate']}", True))
    checks.append(("Độ dài so với timeline", f"{dur:.2f}s / {tl['duration']:.2f}s",
                   abs(dur - tl["duration"]) <= MAX_DRIFT))
    checks.append(("Hình ↔ tiếng", f"{vdur:.2f}s / {adur:.2f}s", abs(vdur - adur) <= MAX_DRIFT))
    checks.append(("Phụ đề cuối trong video", f"{tl['subs'][-1]['t1']:.2f}s", tl["subs"][-1]["t1"] <= dur))
    errs = full_decode(mp4)
    checks.append(("Giải mã trọn", f"{len(errs)} lỗi", not errs))
    lufs, tp = loudness(mp4)
    checks.append(("Độ to", f"{lufs:.1f} LUFS (đích -16)", abs(lufs + 16) <= 1.5))
    checks.append(("Đỉnh thật", f"{tp:.1f} dBFS (≤ -1)", tp <= -1.0))
    ok = all(c[2] for c in checks)
    for name, val, good in checks:
        print(f"  {'ĐẠT ' if good else 'LỖI '} {name}: {val}")
    names = list(load_lexicon())
    at = {t["id"]: t["at"] for t in tl["takes"]}
    rows = [f"{fmt(at[t['id']])}  {t['id']}  {', '.join(n for n in names if n in t['text'] and not any(n in m and n != m for m in names if m in t['text']))}  — {t['text']}"
            for t in load_takes() if any(n in t["text"] for n in names)]
    text = {t["id"]: t["text"] for t in load_takes()}
    report = VOICE_DIR / "whisper_report.txt"
    flagged = re.findall(r"^!! (S\d{3}) WER ([\d.]+)", report.read_text(encoding="utf-8"), re.M) if report.exists() else []
    flag_rows = [f"{fmt(at[i])}  {i}  WER {w}  — {text[i]}" for i, w in flagged]
    (WORK / "nghe_ten.txt").write_text(
        "Câu Whisper còn nghi sau khi sinh lại (nghe xem có mất chữ không):\n\n" + ("\n".join(flag_rows) or "(không có)")
        + "\n\nMốc các câu có tên Nga (nghe kiểm phát âm):\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(flag_rows)} câu Whisper còn nghi + {len(rows)} câu có tên -> {WORK / 'nghe_ten.txt'}")
    print("KẾT QUẢ:", "ĐẠT" if ok else "CÓ LỖI")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
