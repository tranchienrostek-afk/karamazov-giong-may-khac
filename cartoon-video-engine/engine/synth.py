"""Royalty-free music and SFX synthesised from scratch with numpy (0đ, no samples)."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, lfilter

SR = 48000
RNG = np.random.default_rng(7)


def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def hz(note: str) -> float:
    names = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
    return 440.0 * 2 ** ((names[note[:-1]] + 12 * (int(note[-1]) + 1) - 69) / 12)


def _filt(x: np.ndarray, lo: float | None = None, hi: float | None = None, order: int = 2) -> np.ndarray:
    if lo and hi:
        b, a = butter(order, [lo / (SR / 2), hi / (SR / 2)], btype="band")
    elif lo:
        b, a = butter(order, lo / (SR / 2), btype="high")
    else:
        b, a = butter(order, hi / (SR / 2), btype="low")
    return lfilter(b, a, x)


def _env(n: int, attack: float = 0.005, release: float = 0.02) -> np.ndarray:
    e = np.ones(n)
    a, r = max(1, int(attack * SR)), max(1, int(release * SR))
    e[:a] = np.linspace(0, 1, a)[: n]
    e[-r:] *= np.linspace(1, 0, r)[-min(r, n):]
    return e


def place(buf: np.ndarray, sig: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * gain


# ---------- instruments ----------
def piano(f: float, dur: float = 1.6) -> np.ndarray:
    t = _t(dur)
    s = sum(np.sin(2 * np.pi * k * f * t) * k ** -1.4 * np.exp(-t * (2.2 + k * 0.9)) for k in range(1, 7))
    return s * _env(len(t), 0.004, 0.08) * 0.5


def pad(freqs: list[float], dur: float) -> np.ndarray:
    t = _t(dur)
    s = sum(np.sin(2 * np.pi * f * d * t) for f in freqs for d in (0.997, 1.003))
    return s / (2 * len(freqs)) * _env(len(t), 0.5, 0.5) * (0.85 + 0.15 * np.sin(2 * np.pi * 4 * t))


def pluck(f: float, dur: float = 0.35) -> np.ndarray:
    t = _t(dur)
    return (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 14) * _env(len(t), 0.002, 0.03)


def kick() -> np.ndarray:
    t = _t(0.35)
    ph = 2 * np.pi * np.cumsum(48 + 110 * np.exp(-t * 28)) / SR
    return np.sin(ph) * np.exp(-t * 8) * 1.1


def clap() -> np.ndarray:
    t = _t(0.22)
    n = _filt(RNG.standard_normal(len(t)), 900, 5000)
    return n * np.exp(-t * 22) * 0.9


def hat() -> np.ndarray:
    t = _t(0.06)
    return _filt(RNG.standard_normal(len(t)), lo=7000) * np.exp(-t * 70) * 0.35


def bass(f: float, dur: float) -> np.ndarray:
    t = _t(dur)
    return np.tanh(3 * np.sin(2 * np.pi * f * t)) * np.exp(-t * 5) * _env(len(t), 0.003, 0.02) * 0.5


def lead(f: float, dur: float) -> np.ndarray:
    t = _t(dur)
    sq = np.sign(np.sin(2 * np.pi * f * t)) + 0.5 * np.sign(np.sin(2 * np.pi * f * 1.005 * t))
    return _filt(sq, hi=3500) * _env(len(t), 0.005, 0.04) * 0.12


def bell(f: float, dur: float = 1.2) -> np.ndarray:
    t = _t(dur)
    return sum(np.sin(2 * np.pi * f * m * t) * a * np.exp(-t * d) for m, a, d in ((1, 1, 3), (2.76, .5, 5), (5.4, .25, 8)))


# ---------- music ----------
def music_sad(dur: float) -> np.ndarray:
    beat = 60 / 72
    out = np.zeros(int(dur * SR) + SR * 2)
    chords = [["A2", "E3", "A3", "C4", "E4"], ["F2", "C3", "F3", "A3", "C4"],
              ["C3", "G3", "C4", "E4", "G4"], ["G2", "D3", "G3", "B3", "D4"]]
    melody = ["E5", "D5", "C5", "B4", "C5", "A4", "G4", "B4"]
    bar = 0
    while bar * 2 * beat < dur:
        ch = chords[bar % 4]
        t0 = bar * 2 * beat
        place(out, pad([hz(n) for n in ch[1:4]], 2 * beat + 0.4), t0, 0.35)
        for i in range(4):
            place(out, piano(hz(ch[[0, 2, 3, 4][i]])), t0 + i * beat / 2, 0.45)
        place(out, piano(hz(melody[bar % 8]), 2.2), t0 + beat, 0.35)
        bar += 1
    return out[: int(dur * SR)]


def music_party(dur: float, bpm: float = 128) -> np.ndarray:
    beat = 60 / bpm
    out = np.zeros(int(dur * SR) + SR * 2)
    roots = ["A1", "F1", "C2", "G1"]
    riffs = [["A4", "C5", "E5", "D5", "C5", "E5", "A5", "G5"], ["F4", "A4", "C5", "A4", "C5", "F5", "E5", "C5"],
             ["G4", "C5", "E5", "G5", "E5", "C5", "D5", "E5"], ["B4", "D5", "G5", "D5", "B4", "D5", "E5", "D5"]]
    b = 0
    while b * beat < dur:
        t0 = b * beat
        bar = (b // 4) % 4
        place(out, kick(), t0, 0.9)
        place(out, hat(), t0 + beat / 2, 1.0)
        place(out, bass(hz(roots[bar]) * 2, beat / 2 * 0.9), t0 + beat / 2, 0.8)
        if b % 2 == 1:
            place(out, clap(), t0, 0.6)
        for k in range(2):
            note = riffs[bar][(b % 4) * 2 + k]
            place(out, lead(hz(note), beat / 2 * 0.85), t0 + k * beat / 2, 1.0)
        b += 1
    return out[: int(dur * SR)]


def music_sneaky(dur: float) -> np.ndarray:
    out = np.zeros(int(dur * SR) + SR)
    notes = ["E4", "G4", "E4", "G4", "A4", "B4", "D5", "E5"]
    step = 0.15
    i, t = 0, 0.0
    while t < dur:
        place(out, pluck(hz(notes[i % len(notes)])), t, 0.35 if i % 8 >= 4 else 0.5)
        t += step
        i += 1
    return out[: int(dur * SR)]


def music_office(dur: float, bpm: float = 104) -> np.ndarray:
    beat = 60 / bpm
    out = np.zeros(int(dur * SR) + SR * 2)
    roots = ["C3", "A2", "F2", "G2"]
    arp = [["C4", "E4", "G4", "E4"], ["A3", "C4", "E4", "C4"], ["F3", "A3", "C4", "A3"], ["G3", "B3", "D4", "B3"]]
    b = 0
    while b * beat < dur:
        t0 = b * beat
        bar = (b // 4) % 4
        place(out, kick(), t0, 0.45)
        place(out, hat(), t0 + beat / 2, 0.5)
        place(out, bass(hz(roots[bar]), beat * 0.9), t0, 0.4)
        for k in range(2):
            place(out, pluck(hz(arp[bar][(b * 2 + k) % 4])), t0 + k * beat / 2, 0.5)
        b += 1
    return out[: int(dur * SR)]


MUSIC = {"sad": music_sad, "party": music_party, "sneaky": music_sneaky, "office": music_office}


# ---------- SFX ----------
def sfx_door_slam() -> np.ndarray:
    t = _t(0.5)
    thump = np.sin(2 * np.pi * (60 + 40 * np.exp(-t * 20)) * t) * np.exp(-t * 9)
    crack = _filt(RNG.standard_normal(len(t)), hi=2500) * np.exp(-t * 30)
    return (thump + 0.7 * crack) * 0.9


def sfx_door_creak() -> np.ndarray:
    t = _t(0.8)
    f = 220 + 90 * np.sin(2 * np.pi * 3 * t) + 30 * RNG.standard_normal(len(t)).cumsum() / 400
    s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (0.5 + 0.5 * np.sin(2 * np.pi * 37 * t) ** 2)
    return _filt(s, 400, 2400) * _env(len(t), 0.05, 0.2) * 0.35


def sfx_record_scratch() -> np.ndarray:
    t = _t(0.55)
    sweep = 2200 * np.abs(np.sin(2 * np.pi * 2.6 * t)) + 300
    n = RNG.standard_normal(len(t))
    out = np.zeros_like(t)
    for i in range(0, len(t), 960):
        c = float(sweep[i])
        out[i:i + 960] = _filt(n[i:i + 960], max(80, c * 0.6), min(16000, c * 1.6))
    tone = np.sin(2 * np.pi * np.cumsum(sweep * 0.4) / SR) * 0.4
    return (out * 1.4 + tone) * _env(len(t), 0.002, 0.05) * 0.8


def sfx_whoosh() -> np.ndarray:
    t = _t(0.5)
    n = _filt(RNG.standard_normal(len(t)), 500, 3000)
    return n * np.sin(np.pi * t / 0.5) ** 2 * 0.5


def sfx_ding() -> np.ndarray:
    return bell(1568, 1.0) * 0.35 + bell(2093, 1.0) * 0.2


def sfx_boing() -> np.ndarray:
    t = _t(0.35)
    f = 180 + 500 * t / 0.35 + 25 * np.sin(2 * np.pi * 18 * t)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6) * 0.5


def sfx_pop() -> np.ndarray:
    t = _t(0.09)
    return np.sin(2 * np.pi * np.cumsum(500 + 9000 * t) / SR) * np.exp(-t * 40) * 0.5


def sfx_crickets(dur: float = 2.0) -> np.ndarray:
    t = _t(dur)
    gate = ((t % 0.7) < 0.22) * (np.sin(2 * np.pi * 28 * t) > 0)
    return np.sin(2 * np.pi * 4300 * t) * gate * 0.08 * _env(len(t), 0.05, 0.2)


def sfx_sting() -> np.ndarray:
    out = np.zeros(int(1.8 * SR))
    for at, f, d in ((0.0, 98, 0.22), (0.26, 92.5, 0.22), (0.52, 82.4, 1.2)):
        t = _t(d)
        saw = 2 * ((f * t) % 1) - 1
        place(out, _filt(saw, hi=900) * _env(len(t), 0.01, 0.3) * 0.7, at)
    return out


def sfx_sad_trombone() -> np.ndarray:
    out = np.zeros(int(3.0 * SR))
    for i, (f, d) in enumerate(((233.1, 0.45), (220.0, 0.45), (207.7, 0.45), (196.0, 1.4))):
        t = _t(d)
        vib = 1 + 0.02 * np.sin(2 * np.pi * 6 * t) * (i == 3)
        saw = 2 * ((np.cumsum(f * vib) / SR) % 1) - 1
        wah = 0.5 + 0.5 * np.sin(np.pi * np.clip(t / d, 0, 1))
        place(out, _filt(saw, hi=1400) * wah * _env(len(t), 0.03, 0.12) * 0.6, i * 0.5)
    return out


def sfx_key() -> np.ndarray:
    t = _t(0.05)
    n = _filt(RNG.standard_normal(len(t)), 900, 6500)
    return n * np.exp(-t * 95) * 0.5


def sfx_buzz() -> np.ndarray:
    t = _t(0.75)
    f = np.where(t < 0.38, 180.0, 120.0)
    s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR))
    return s * 0.16 * _env(len(t), 0.005, 0.06)


def sfx_tick() -> np.ndarray:
    """Clock tick: short bright click."""
    t = _t(0.06)
    return (np.sin(2 * np.pi * 2200 * t) + 0.5 * np.sin(2 * np.pi * 3300 * t)) * 0.35 * np.exp(-t * 90)


def sfx_tock() -> np.ndarray:
    """Clock tock: lower, woodier click."""
    t = _t(0.08)
    return np.sin(2 * np.pi * 1300 * t) * 0.4 * np.exp(-t * 70)


def sfx_boom() -> np.ndarray:
    """Trailer hit: sub-bass drop + noise burst."""
    t = _t(2.2)
    f = 55 * np.exp(-t * 0.6) + 30
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6)
    noise = np.random.default_rng(7).standard_normal(len(t)) * np.exp(-t * 9) * 0.35
    return np.tanh((sub + noise) * 1.4) * 0.8


def sfx_knock() -> np.ndarray:
    """Two knuckle knocks on a wooden door ("CỐC CỐC")."""
    out = np.zeros(int(0.5 * SR))
    for at in (0.0, 0.22):
        t = _t(0.12)
        body = np.sin(2 * np.pi * 180 * t) + 0.6 * np.sin(2 * np.pi * 410 * t)
        click = _filt(np.random.default_rng(3).standard_normal(len(t)), 600, 3000) * 0.5
        place(out, (body + click) * np.exp(-t * 38) * 0.55, at)
    return out


SFX = {"door_slam": sfx_door_slam, "door_creak": sfx_door_creak, "record_scratch": sfx_record_scratch,
       "whoosh": sfx_whoosh, "ding": sfx_ding, "boing": sfx_boing, "pop": sfx_pop, "crickets": sfx_crickets,
       "sting": sfx_sting, "sad_trombone": sfx_sad_trombone, "key": sfx_key, "buzz": sfx_buzz,
       "tick": sfx_tick, "tock": sfx_tock, "boom": sfx_boom, "knock": sfx_knock}
