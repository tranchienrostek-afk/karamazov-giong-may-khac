# -*- coding: utf-8 -*-
"""Dựng video sách nói: tranh (assets/<id>.png) + camera trượt chậm + phụ đề chữ gốc + giọng + nhạc nền nhẹ.

    CHUONG=c4 python tools/render.py --stills               # 1 khung giữa mỗi cảnh + điểm chuyển -> <WORK>/stills.jpg
    CHUONG=c4 python tools/render.py --range 0 90 --preview   # đoạn thử 720p
    CHUONG=c4 python tools/render.py --at 2.5 300   # vài khung theo giây -> <WORK>/stills.jpg
    CHUONG=c4 python tools/render.py                # cả phim 1080p -> <WORK>/<chuong.json "phim">

Camera: sửa từ cartoon-video-engine/tools/mv_sun/v3.py (plate cover OVER, CAMERAS, view_box). Khác v3: các
chuyển động trong một cảnh nối thành MỘT đường liền qua các điểm dừng (không hoà hai khung cùng tranh -> không
bóng đôi). Nhạc nền: pad tự tổng hợp như tools/n26/render.py (0 đồng), giảm khi có lời.
Tranh chưa có -> thẻ giữ chỗ ghi tên cảnh (animatic).
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "cartoon-video-engine"))
sys.path.insert(0, str(ROOT / "tools"))
from chuong import BOOK, COVER_ROWS, OUT_NAME, RENDER_DIRS, SOFT_SHOTS, TIMELINE, VOICE_DIR  # noqa: E402
from shots import SOFT_ZOOM  # noqa: E402
ASSETS = ROOT / "assets"
FFMPEG = "ffmpeg"
FPS = 30
SR = 48000
OVER = 1.16
FONT_SB = "C:/Windows/Fonts/seguisb.ttf"
FONT_SERIF = "C:/Windows/Fonts/times.ttf"        # Georgia thiếu dấu tiếng Việt (ô vuông) — đã thử 2026-12-02
FONT_SERIF_B = "C:/Windows/Fonts/timesbd.ttf"
CHUNK_MAX_SEC = 60
BED_GAIN, BED_DUCK = 0.05, 0.45
BED_CHORDS = [["A2", "E3", "A3", "C4"], ["F2", "C3", "A3", "C4"], ["D2", "A2", "F3", "A3"], ["E2", "B2", "E3", "G3"]]
CHORD_SEC = 9.0

# (zoom, cx, cy) — tâm tính trong khoảng trượt tự do 0..1; giữ đúng giá trị CAMERAS của mv_sun/v3.py
CAMERAS = {
    "push": ((1.00, 0.5, 0.5), (1.10, 0.5, 0.45)),
    "pull": ((1.12, 0.5, 0.45), (1.00, 0.5, 0.5)),
    "pan_r": ((1.04, 0.15, 0.5), (1.06, 0.85, 0.5)),
    "pan_l": ((1.04, 0.85, 0.5), (1.06, 0.15, 0.5)),
    "tilt_up": ((1.04, 0.5, 0.9), (1.07, 0.5, 0.15)),
    "tilt_down": ((1.04, 0.5, 0.1), (1.07, 0.5, 0.85)),
    "drift": ((1.03, 0.35, 0.55), (1.08, 0.6, 0.45)),
    "top_push": ((1.00, 0.5, 0.0), (1.08, 0.5, 0.0)),     # đầu nhân vật sát mép trên tranh (c16)
    "top_pull": ((1.08, 0.5, 0.0), (1.00, 0.5, 0.0)),
}


def work_dir() -> Path:
    """D: theo kế hoạch; D: thiếu chỗ thì tạm trên C: trong dự án (ghi rõ ra màn hình)."""
    for cand in RENDER_DIRS:
        try:
            free = shutil.disk_usage(cand.anchor).free / 1e9
        except OSError:
            continue
        if free > 6:
            cand.mkdir(parents=True, exist_ok=True)
            return cand
        print(f"  ! {cand.anchor} chỉ còn {free:.1f} GB — bỏ qua", flush=True)
    raise SystemExit("Không ổ nào còn > 6 GB trống để dựng")


@lru_cache(maxsize=1)
def tl() -> dict:
    return json.loads(TIMELINE.read_text(encoding="utf-8"))


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


# ------------------------------------------------------------------ tranh + camera
@lru_cache(maxsize=4)
def plate(sid: str, title: str, w: int, h: int) -> Image.Image:
    pw, ph = int(w * OVER), int(h * OVER)
    path = next((ASSETS / f"{sid}{e}" for e in (".png", ".jpg", ".jpeg", ".webp") if (ASSETS / f"{sid}{e}").exists()), None)
    if path:
        with Image.open(path) as src:
            im = src.convert("RGB")
        s = max(pw / im.width, ph / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        l, t = (im.width - pw) // 2, (im.height - ph) // 2
        return im.crop((l, t, l + pw, t + ph))
    im = Image.new("RGB", (pw, ph), (52, 44, 38))
    d = ImageDraw.Draw(im)
    for y in range(ph):                                   # nền ấm tối có chuyển sắc để thấy camera đi
        d.line([(0, y), (pw, y)], fill=(52 + y * 30 // ph, 44 + y * 18 // ph, 38))
    if sid == "c00_bia":                                  # bìa đã có tiêu đề code vẽ đè lên
        return im
    d.text((pw / 2, ph / 2 - h * 0.05), title, fill=(240, 228, 205), font=ImageFont.truetype(FONT_SERIF, h // 18), anchor="mm")
    d.text((pw / 2, ph / 2 + h * 0.04), f"[tranh {sid} — chờ ảnh]", fill=(190, 170, 140),
           font=ImageFont.truetype(FONT_SB, h // 36), anchor="mm")
    return im


def waypoints(cams: list[str]) -> list[tuple]:
    return [CAMERAS[cams[0]][0]] + [CAMERAS[c][1] for c in cams]


def view_box(cams: list[str], k: float, w: int, h: int, zoom_scale: float = 1.0) -> tuple:
    pts = waypoints(cams)
    seg = min(int(k * (len(pts) - 1)), len(pts) - 2)
    kk = ease(k * (len(pts) - 1) - seg)
    z, cx, cy = (a + (b - a) * kk for a, b in zip(pts[seg], pts[seg + 1]))
    z = 1 + (z - 1) * zoom_scale
    pw, ph = int(w * OVER), int(h * OVER)
    vw, vh = w / z, h / z
    x0, y0 = (pw - vw) * cx, (ph - vh) * cy
    return x0, y0, x0 + vw, y0 + vh


def shot_frame(i: int, t: float, w: int, h: int) -> Image.Image:
    s = tl()["shots"][i]
    T = s["t1"] - s["t0"] + tl()["xfade"]
    k = min(max(t / T, 0.0), 1.0)
    scale = SOFT_ZOOM if s["id"] in SOFT_SHOTS else 1.0
    return plate(s["id"], s["title"], w, h).resize((w, h), Image.BICUBIC, box=view_box(s["cams"], k, w, h, scale))


# ------------------------------------------------------------------ chữ
@lru_cache(maxsize=8)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=4)
def vignette(w: int, h: int) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    a = np.clip((d - 0.45) / 0.55, 0, 1) ** 1.6 * 255 * 0.35
    arr = np.zeros((h, w, 4), np.uint8)
    arr[..., 3] = a.astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


@lru_cache(maxsize=16)
def sub_layer(n: int, w: int, h: int) -> Image.Image:
    lines = tl()["subs"][n]["lines"]
    sc = w / 1920
    f = font(FONT_SB, round(38 * sc))
    lh = round(38 * sc * 1.35)
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    bw = max(d.textlength(x, font=f) for x in lines) + 56 * sc
    bh = len(lines) * lh + 26 * sc
    y0 = h - bh - 46 * sc
    d.rounded_rectangle(((w - bw) / 2, y0, (w + bw) / 2, y0 + bh), radius=14 * sc, fill=(10, 8, 6, 165))
    for j, x in enumerate(lines):
        d.text((w / 2, y0 + 13 * sc + j * lh), x, font=f, fill=(246, 238, 222), anchor="ma")
    return over


@lru_cache(maxsize=1)
def sub_starts() -> list[float]:
    return [s["t0"] for s in tl()["subs"]]


def sub_at(t: float) -> int | None:
    n = bisect.bisect_right(sub_starts(), t) - 1
    return n if n >= 0 and t < tl()["subs"][n]["t1"] else None


def title_overlay(fr: Image.Image, t: float, T: float) -> None:
    w, h = fr.size
    sc = w / 1920
    a = min(ease((t - 0.4) / 1.4), 1 - ease((t - (T - 1.6)) / 1.2))
    if a <= 0:
        return
    over = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    d.rectangle((0, 0, w, h), fill=(0, 0, 0, int(70 * a)))
    rows = [(BOOK["ten_sach"], FONT_SERIF_B, 92, 300), (BOOK["tac_gia"], FONT_SERIF, 38, 395),
            (COVER_ROWS[0], FONT_SERIF, 44, 520), (COVER_ROWS[1], FONT_SERIF_B, 52, 590)]
    for txt, fp, size, y in rows:
        f = font(fp, round(size * sc))
        d.text((w / 2 + 3 * sc, y * sc + 3 * sc), txt, font=f, fill=(0, 0, 0, int(200 * a)), anchor="mm")
        d.text((w / 2, y * sc), txt, font=f, fill=(250, 236, 208, int(255 * a)), anchor="mm")
    fr.alpha_composite(over)


# ------------------------------------------------------------------ khung hình
def shot_at(t: float) -> int:
    shots = tl()["shots"]
    return max(0, bisect.bisect_right([s["t0"] for s in shots], t) - 1)


def frame(t: float, w: int, h: int) -> Image.Image:
    shots, xf = tl()["shots"], tl()["xfade"]
    i = shot_at(t)
    s = shots[i]
    fr = shot_frame(i, t - s["t0"], w, h)
    if i > 0 and t - s["t0"] < xf:
        prev = shot_frame(i - 1, t - shots[i - 1]["t0"], w, h)
        fr = Image.blend(prev, fr, ease((t - s["t0"]) / xf))
    fr = fr.convert("RGBA")
    fr.alpha_composite(vignette(w, h))
    if i == 0:
        title_overlay(fr, t, s["t1"])
    n = sub_at(t)
    if n is not None:
        fr.alpha_composite(sub_layer(n, w, h))
    fade = ease((t - (tl()["duration"] - 3.0)) / 2.6)
    if fade > 0:
        fr = Image.blend(fr, Image.new("RGBA", (w, h), (0, 0, 0, 255)), fade)
    return fr.convert("RGB")


# ------------------------------------------------------------------ âm thanh
def build_audio(path: Path) -> None:
    from engine import synth
    n = int(tl()["duration"] * SR)
    voice = np.zeros(n, dtype=np.float32)
    for tk in tl()["takes"]:
        data, sr = sf.read(VOICE_DIR / f"{tk['id']}.wav", dtype="float32")
        assert sr == SR, (tk["id"], sr)
        a = int(tk["at"] * SR)
        voice[a:a + len(data)] += data[: n - a]
    hop = SR // 20
    act = (np.abs(voice[: n // hop * hop]).reshape(-1, hop).max(axis=1) > 0.02).astype(np.float32)
    duck = (1.0 - (1.0 - BED_DUCK) * np.convolve(act, np.ones(5) / 5, mode="same")).astype(np.float32)
    loop = np.concatenate([synth.pad([synth.hz(x) for x in ch], CHORD_SEC).astype(np.float32) for ch in BED_CHORDS])
    loop = loop / (np.abs(loop).max() or 1.0) * BED_GAIN
    for a in range(0, n, SR * 60):                       # trộn theo khối 60 s cho nhẹ RAM
        b = min(n, a + SR * 60)
        idx = np.arange(a, b)
        voice[a:b] += loop[idx % len(loop)] * duck[np.minimum(idx // hop, len(duck) - 1)]
    fade = int(2.6 * SR)
    voice[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    sf.write(path, voice, SR)


# ------------------------------------------------------------------ xuất
def stills(times: list[float], path: Path, w: int = 640) -> None:
    h = w * 9 // 16
    cols = 3
    sheet = Image.new("RGB", (cols * w, math.ceil(len(times) / cols) * h), (20, 20, 20))
    for n, t in enumerate(times):
        im = frame(t, 1920, 1080).resize((w, h), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, w, 26), fill=(0, 0, 0))
        d.text((6, 3), f"{int(t // 60)}:{t % 60:05.2f} {tl()['shots'][shot_at(t)]['id']}", fill=(255, 230, 0),
               font=font(FONT_SB, 17))
        sheet.paste(im, ((n % cols) * w, (n // cols) * h))
    sheet.save(path, quality=88)
    print(f"{len(times)} khung -> {path}")


def _chunk(args) -> int:
    idx, f0, f1, size, path = args
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           str(path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(f0, f1):
        p.stdin.write(frame(f / FPS, *size).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg lỗi ở đoạn {idx}")
    return idx


def _progress(work: Path, step: str, done: int, total: int, started: float) -> None:
    rate = (time.time() - started) / max(done, 1)
    (work / "progress.json").write_text(json.dumps({
        "step": step, "done": done, "total": total, "pct": round(100 * done / total, 1),
        "eta_sec": round(rate * (total - done)), "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")},
        ensure_ascii=False), encoding="utf-8")


def video(t0: float, t1: float, size: tuple, out: Path, workers: int, work: Path) -> None:
    tmp = work / f"chunks_{size[1]}"
    tmp.mkdir(parents=True, exist_ok=True)
    f0, f1 = round(t0 * FPS), round(t1 * FPS)
    cuts = {f0, f1, *[round(s["t0"] * FPS) for s in tl()["shots"] if f0 < s["t0"] * FPS < f1]}
    cuts = sorted(cuts)
    bounds = []
    for a, b in zip(cuts, cuts[1:]):                      # cắt thêm để đoạn ≤ CHUNK_MAX_SEC
        step = CHUNK_MAX_SEC * FPS
        bounds += [(x, min(b, x + step)) for x in range(a, b, step)]
    jobs = [(n, a, b, size, tmp / f"c{n:03d}_{a}_{b}.mp4") for n, (a, b) in enumerate(bounds)]
    todo = [j for j in jobs if not j[4].exists()]         # dùng lại đoạn đã dựng (khớp đúng khung đầu/cuối)
    print(f"{len(jobs)} đoạn, cần dựng {len(todo)}, {workers} worker -> {tmp}", flush=True)
    started = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for n, idx in enumerate(ex.map(_chunk, [(j[0], j[1], j[2], j[3], j[4].with_suffix(".part.mp4")) for j in todo]), 1):
            j = jobs[idx]
            j[4].with_suffix(".part.mp4").replace(j[4])
            _progress(work, f"dựng đoạn {idx}", n, len(todo), started)
            print(f"  đoạn {n}/{len(todo)} xong ({time.time() - started:.0f}s)", flush=True)
    wav = work / "mix.wav"
    build_audio(wav)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{j[4].as_posix()}'\n" for j in jobs), encoding="utf-8")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-ss", f"{t0}", "-t", f"{t1 - t0}", "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-movflags", "+faststart", str(out)], check=True)
    print(f"Xong {out} trong {time.time() - started:.0f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--at", nargs="*", type=float)
    ap.add_argument("--range", nargs=2, type=float)
    ap.add_argument("--preview", action="store_true", help="720p")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out")
    a = ap.parse_args()
    work = work_dir()
    if a.stills or a.at:
        shots = tl()["shots"]
        times = a.at or sorted({round((s["t0"] + s["t1"]) / 2, 2) for s in shots} |
                              {round(s["t0"] + 0.6, 2) for s in shots[1:]} | {2.5})
        stills(times, work / "stills.jpg")
        return
    size = (1280, 720) if a.preview else (1920, 1080)
    t0, t1 = a.range or (0.0, tl()["duration"])
    name = a.out or (f"preview_{int(t0)}_{int(t1)}.mp4" if a.range else
                     "animatic_720p.mp4" if a.preview else OUT_NAME)
    video(t0, t1, size, work / name, a.workers, work)


if __name__ == "__main__":
    main()
