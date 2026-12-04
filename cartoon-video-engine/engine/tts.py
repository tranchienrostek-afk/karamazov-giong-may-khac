"""Vietnamese voice generation (VieNeu-TTS v3 Turbo, local/offline) -> 48 kHz mono WAV + lipsync envelope."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
ENV_FPS = 30

_engine = None


def _vieneu():
    """Load VieNeu once. Turbo = ONNX on CPU, no llama_cpp; models come from the local HF cache."""
    global _engine
    if _engine is None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from vieneu import Vieneu

        _engine = Vieneu(mode="v3turbo")
    return _engine


# VieNeu sometimes keeps generating on very short lines ("Linh." -> 17 s of babble).
# A Vietnamese syllable is one space-separated word; real speech stays well under this budget.
MAX_SEC_PER_SYLLABLE = 0.42
MAX_SEC_BASE = 0.6
TEMPERATURES = (0.8, 0.6, 0.45, 0.3)


def max_duration(text: str) -> float:
    return MAX_SEC_BASE + MAX_SEC_PER_SYLLABLE * max(1, len(re.findall(r"\w+", text)))


def _synth(text: str, voice: dict, out_raw: Path) -> None:
    """Synthesize, re-sampling at lower temperature when the take runs on far past the text."""
    tts = _vieneu()
    limit = max_duration(text)
    best = None
    for temp in TEMPERATURES:
        audio = tts.infer(text, voice=voice["voice"], emotion=voice.get("emotion", "natural"), temperature=temp)
        sec = len(audio) / tts.sample_rate
        if len(audio) and (best is None or sec < best[0]):
            best = (sec, audio)
        if len(audio) and sec <= limit:
            break
        print(f"  ! VieNeu take {sec:.2f}s > {limit:.2f}s at T={temp}, retry: {text}")
    if best is None:
        raise RuntimeError(f"VieNeu returned no audio for: {text!r}")
    tts.save(best[1], str(out_raw))


def _to_wav(raw: Path, wav: Path, tempo: float = 1.0) -> None:
    # Trim leading/trailing silence so line timing in scenes is predictable; optional speed change.
    filt = ("silenceremove=start_periods=1:start_threshold=-45dB,"
            "areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse")
    if tempo != 1.0:
        filt += f",atempo={tempo}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", filt,
                    "-ar", str(SR), "-ac", "1", str(wav)], check=True)


MAX_PAUSE = 0.25          # s; VieNeu sometimes stalls ~1 s mid-line ("Dạ … xong rồi anh")
PAUSE_DB = -40.0
FADE = 0.01               # s crossfade where a pause is shortened


def compress_pauses(samples: np.ndarray, max_pause: float = MAX_PAUSE) -> np.ndarray:
    """Shorten internal silences longer than max_pause to max_pause (comic timing lives in the scene, not the take)."""
    hop = SR // 100
    n = len(samples) // hop
    rms = np.sqrt(np.mean(samples[:n * hop].reshape(n, hop) ** 2, axis=1))
    quiet = rms < 10 ** (PAUSE_DB / 20)
    keep = int(max_pause * SR)
    fade = int(FADE * SR)
    out, pos, i = [], 0, 0
    while i < n:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < n and quiet[j]:
            j += 1
        a, b = i * hop, j * hop
        if j < n and (b - a) > keep:                 # internal pause only (tails were trimmed earlier)
            cut_from, cut_to = a + keep // 2, b - keep // 2
            out.append(samples[pos:cut_from])
            if fade and out[-1].size >= fade:
                ramp = np.linspace(1.0, 0.0, fade, dtype=samples.dtype)
                out[-1] = out[-1].copy()
                out[-1][-fade:] *= ramp
            pos = cut_to
        i = j
    out.append(samples[pos:])
    return np.concatenate(out)


def envelope(samples: np.ndarray) -> list[float]:
    """Per-video-frame loudness (0..1) used to open/close mouths."""
    hop = SR // ENV_FPS
    n = int(np.ceil(len(samples) / hop))
    rms = np.array([np.sqrt(np.mean(samples[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    peak = float(rms.max()) or 1.0
    return [round(float(v / peak), 3) for v in rms]


# Vietnamese TTS mispronounces acronyms and English words ("KPI", "deadline").
# Subtitles keep the original spelling; the voice gets a Vietnamese phonetic spelling.
VALID_PAIRS = {"ch", "gh", "gi", "kh", "ng", "nh", "ph", "qu", "th", "tr"}
VOWELS = set("aăâeêioôơuưy")


def load_lexicon(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def to_spoken(text: str, lexicon: dict[str, str]) -> str:
    for word in sorted(lexicon, key=len, reverse=True):
        flags = 0 if word.isupper() else re.IGNORECASE
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lexicon[word], text, flags=flags)
    return text


def suspicious_words(spoken: str) -> list[str]:
    """Tokens that look like acronyms / English and are probably read wrongly by a vi-VN voice."""
    hits = []
    for tok in re.findall(r"[^\W\d_]+", spoken):
        low = tok.lower()
        if len(tok) >= 2 and tok.isupper():
            hits.append(tok)
        elif re.search(r"[fjwz]", low):
            hits.append(tok)
        else:
            clusters = re.findall(r"[b-df-hj-np-tv-zđ]{2,}", "".join(c if c not in VOWELS and c.isascii() else " " for c in low))
            if any(len(c) > 3 or (len(c) == 2 and c not in VALID_PAIRS) or (len(c) == 3 and c != "ngh") for c in clusters):
                hits.append(tok)
    return hits


def build_voices(dialogue_path: Path, out_dir: Path, force: bool = False) -> dict:
    cfg = json.loads(dialogue_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "index.json"
    old = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    index = {}
    lexicon = load_lexicon(dialogue_path.parent / "pronunciation.json")
    for line_id, line in cfg["lines"].items():
        voice = cfg["voices"][line["who"]]
        spoken = line.get("say") or to_spoken(line["text"], lexicon)
        bad = suspicious_words(spoken)
        if bad:
            print(f"  ! {line_id}: chưa có phiên âm cho {bad} -> thêm vào scenes/pronunciation.json hoặc trường 'say'")
        key = f'{spoken}|{voice}'
        wav = out_dir / f"{line_id}.wav"
        if not force and wav.exists() and old.get(line_id, {}).get("key") == key:
            index[line_id] = old[line_id]
            continue
        raw = out_dir / f"{line_id}.raw.wav"
        _synth(spoken, voice, raw)
        _to_wav(raw, wav, voice.get("tempo", 1.0))
        raw.unlink()
        data, _ = sf.read(wav, dtype="float32")
        data = compress_pauses(data)
        sf.write(wav, data, SR)
        index[line_id] = {"who": line["who"], "text": line["text"], "spoken": spoken, "key": key,
                          "duration": round(len(data) / SR, 3), "env": envelope(data)}
        print(f"  voice {line_id:5s} {index[line_id]['duration']:5.2f}s  {spoken}")
    index_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index
