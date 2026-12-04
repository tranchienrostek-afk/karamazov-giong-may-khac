# -*- coding: utf-8 -*-
"""Sinh giọng VieNeu cho các câu đọc -> <out>/<id>.wav + <out>/index.json (+ progress.json).

Dùng engine tts của cartoon-video-engine (VieNeu v3 Turbo, offline CPU). Chạy lại an toàn: câu nào đã có WAV
đúng chữ đọc + đúng giọng thì bỏ qua. Sửa từ video_postgres_senior/tools/make_voice.py.

    CHUONG=c4 python tools/make_voice.py                                 # toàn bộ, giọng mặc định -> work/<id>/voice
    python tools/make_voice.py --voice "Trọng Hữu" --only S003,S012 --out work/thu_giong/trong_huu
    python tools/make_voice.py --join nghe_thu/x.mp3 --out work/thu_giong/trong_huu --only S003,S012
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "cartoon-video-engine"))
sys.path.insert(0, str(ROOT / "tools"))
from engine import tts  # noqa: E402
from chuong import VOICE_DIR  # noqa: E402
from kich_ban import load_takes  # noqa: E402

DEFAULT_VOICE = "Đức Trí"
TEMPO = 1.0
MAX_INNER_PAUSE = 0.35


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def synth_all(takes: list[dict], voice: str, out: Path, force: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    index_path = out / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    vcfg = {"voice": voice, "tempo": TEMPO}
    started = time.time()
    for i, t in enumerate(takes, 1):
        tid, say = t["id"], t["spoken"]
        key = f"{say}|{voice}|{TEMPO}"
        wav = out / f"{tid}.wav"
        if not force and wav.exists() and index.get(tid, {}).get("key") == key:
            continue
        raw = out / f"{tid}.raw.wav"
        tts._synth(say, vcfg, raw)
        tts._to_wav(raw, wav, TEMPO)
        raw.unlink()
        data, _ = sf.read(wav, dtype="float32")
        data = tts.compress_pauses(data, max_pause=MAX_INNER_PAUSE)
        sf.write(wav, data, tts.SR)
        index[tid] = {"spoken": say, "key": key, "dur": round(len(data) / tts.SR, 3)}
        _write_json(index_path, index)
        rate = (time.time() - started) / i
        _write_json(out / "progress.json", {
            "step": f"giọng {tid}", "done": i, "total": len(takes), "pct": round(100 * i / len(takes), 1),
            "eta_sec": round(rate * (len(takes) - i)), "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        print(f"  [{i}/{len(takes)}] {tid} {index[tid]['dur']:6.2f}s", flush=True)
    return index


def join(takes: list[dict], out: Path, dest: Path) -> float:
    """Ghép các WAV theo thứ tự với khoảng nghỉ của kịch bản -> MP3 để nghe thử."""
    parts = []
    for t in takes:
        data, _ = sf.read(out / f"{t['id']}.wav", dtype="float32")
        parts += [data, np.zeros(int(tts.SR * max(t["pause_after"], 0.6)), dtype="float32")]
    audio = np.concatenate(parts)
    wav = dest.with_suffix(".wav")
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(wav, audio, tts.SR)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(dest)], check=True)
    wav.unlink()
    return len(audio) / tts.SR


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--out", default=str(VOICE_DIR))
    ap.add_argument("--only", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--join", default="", help="ghép thành MP3 nghe thử thay vì sinh giọng")
    args = ap.parse_args()
    only = [s for s in args.only.split(",") if s]
    takes = load_takes()
    if only:
        by_id = {t["id"]: t for t in takes}
        takes = [by_id[s] for s in only]
    out = ROOT / args.out
    if args.join:
        sec = join(takes, out, ROOT / args.join)
        print(f"Đã ghép {len(takes)} câu -> {args.join} ({sec:.1f}s)")
        return
    print(f"{len(takes)} câu · giọng {args.voice} -> {out}", flush=True)
    index = synth_all(takes, args.voice, out, args.force)
    total = sum(index[t["id"]]["dur"] for t in takes if t["id"] in index)
    missing = [t["id"] for t in takes if t["id"] not in index]
    print(f"Xong. Tổng giọng {total:.1f}s = {total / 60:.2f} phút · thiếu {missing}", flush=True)


if __name__ == "__main__":
    main()
