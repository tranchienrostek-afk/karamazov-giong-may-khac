# -*- coding: utf-8 -*-
"""Sinh lại các câu lỗi nhiều lần, Whisper chấm từng lần, giữ lần có WER thấp nhất (VieNeu mỗi lần ra một khác).

    python tools/fix_takes.py S029,S143 [--tries 4] [--out work/voice]
Ghi đè <out>/<id>.wav + index.json; in WER từng lần thử.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import soundfile as sf
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import VOICE_DIR  # noqa: E402
from kich_ban import load_takes  # noqa: E402
from make_voice import DEFAULT_VOICE, MAX_INNER_PAUSE, TEMPO, _write_json, tts  # noqa: E402
from whisper_takes import norm, wer  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids")
    ap.add_argument("--tries", type=int, default=4)
    ap.add_argument("--out", default=str(VOICE_DIR))
    args = ap.parse_args()
    out = ROOT / args.out
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    by_id = {t["id"]: t for t in load_takes()}
    model = WhisperModel("small", device="cpu", compute_type="int8")
    vcfg = {"voice": DEFAULT_VOICE, "tempo": TEMPO}
    for tid in args.ids.split(","):
        say = by_id[tid]["spoken"]
        best = None
        for k in range(args.tries):
            raw, cand = out / f"{tid}.try{k}.raw.wav", out / f"{tid}.try{k}.wav"
            tts._synth(say, vcfg, raw)
            tts._to_wav(raw, cand, TEMPO)
            raw.unlink()
            data, _ = sf.read(cand, dtype="float32")
            data = tts.compress_pauses(data, max_pause=MAX_INNER_PAUSE)
            sf.write(cand, data, tts.SR)
            segs, _ = model.transcribe(str(cand), language="vi", beam_size=5)
            heard = " ".join(s.text.strip() for s in segs)
            score = wer(norm(say), norm(heard))
            print(f"  {tid} lần {k + 1}: WER {score:.2f} · {len(data) / tts.SR:.2f}s · {heard}", flush=True)
            if best is None or score < best[0]:
                if best:
                    best[1].unlink()
                best = (score, cand, len(data) / tts.SR)
            else:
                cand.unlink()
            if score <= 0.15:
                break
        shutil.move(best[1], out / f"{tid}.wav")
        index[tid] = {"spoken": say, "key": f"{say}|{DEFAULT_VOICE}|{TEMPO}", "dur": round(best[2], 3),
                      "wer": round(best[0], 2)}
        _write_json(out / "index.json", index)
        print(f"=> {tid}: giữ WER {best[0]:.2f}", flush=True)


if __name__ == "__main__":
    main()
