# -*- coding: utf-8 -*-
"""Chấm từng WAV giọng bằng faster-whisper: so chữ Whisper nghe được với chữ ĐỌC (đã phiên âm).

Tỉ lệ lỗi từ (WER) > 0,35 -> đánh dấu '!!' để sinh lại hoặc nghe kỹ. Whisper không phải tai người:
tên phiên âm hay bị nghe thành chữ khác, nên cột NAMES chỉ là gợi ý chỗ cần chủ nghe.

    python tools/whisper_takes.py work/voice [--only S003,S012] [--model small]
Ra: <dir>/whisper_report.txt
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import VOICE_DIR  # noqa: E402
from kich_ban import load_lexicon, load_takes  # noqa: E402

WER_FLAG = 0.35


def norm(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower().replace("-", " "))


def wer(ref: list[str], hyp: list[str]) -> float:
    sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    same = sum(b.size for b in sm.get_matching_blocks())
    return 1 - same / max(1, len(ref))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", default=str(VOICE_DIR))
    ap.add_argument("--only", default="")
    ap.add_argument("--model", default="small")
    args = ap.parse_args()
    vdir = ROOT / args.dir
    index = json.loads((vdir / "index.json").read_text(encoding="utf-8"))
    only = {s for s in args.only.split(",") if s}
    takes = [t for t in load_takes() if t["id"] in index and (not only or t["id"] in only)]
    names = set(load_lexicon())
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    lines, flagged, scores = [], [], []
    for t in takes:
        segs, _ = model.transcribe(str(vdir / f"{t['id']}.wav"), language="vi", beam_size=5)
        heard = " ".join(s.text.strip() for s in segs)
        score = wer(norm(t["spoken"]), norm(heard))
        scores.append(score)
        mark = "!!" if score > WER_FLAG else "  "
        if score > WER_FLAG:
            flagged.append(t["id"])
        has = [n for n in names if n in t["text"]]
        lines.append(f"{mark} {t['id']} WER {score:.2f}  tên: {', '.join(has) or '-'}\n"
                     f"     ĐỌC: {t['spoken']}\n     NGHE: {heard}\n")
        print(f"{mark} {t['id']} {score:.2f}", flush=True)
    summary = (f"{len(takes)} câu · WER trung bình {sum(scores) / max(1, len(scores)):.2f} · "
               f"vượt {WER_FLAG}: {len(flagged)} {flagged}")
    (vdir / "whisper_report.txt").write_text(summary + "\n\n" + "\n".join(lines), encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
