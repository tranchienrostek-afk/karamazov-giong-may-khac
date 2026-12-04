# -*- coding: utf-8 -*-
"""Sinh giọng song song: chia các câu CHƯA có giọng cho N tiến trình độc lập, rồi gộp về work/<id>/voice/.

- Mỗi worker = một tiến trình make_voice_worker.py (1 luồng ONNX, 1 bản model Turbo ~1,1 GB RAM) ghi vào thư mục RIÊNG
  work/<id>/voice_w<k>/ -> không giẫm index.json/progress.json của nhau.
- Chạy lại an toàn: chỉ làm các câu thiếu WAV hoặc sai khoá (chữ đọc/giọng) ở thư mục gộp; worker cũng bỏ qua câu đã có.
- Gộp: chép WAV + gộp index.json vào work/<id>/voice/ rồi ghi progress.json -> whisper_takes.py chạy tiếp được.

    CHUONG=q2c3 python tools/make_voice_parallel.py --dry-run          # chỉ in cách chia, không sinh gì
    CHUONG=q2c3 python tools/make_voice_parallel.py --limit 6          # thử nhanh 6 câu đầu còn thiếu
    CHUONG=q2c3 python tools/make_voice_parallel.py                    # N tự tính theo RAM trống (hoặc --workers N)
    CHUONG=q2c3 python tools/make_voice_parallel.py --workers 3

!! Đừng chạy cùng lúc với make_voice.py tuần tự trên cùng chương (hai tiến trình ghi chung index.json).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chuong import ID, VOICE_DIR, WORK  # noqa: E402
from kich_ban import load_takes  # noqa: E402

DEFAULT_VOICE = "Đức Trí"
TEMPO = 1.0                 # khớp make_voice.py (khoá = "<chữ đọc>|<giọng>|<tempo>")
GB_PER_WORKER = 1.2         # bộ nhớ một bản model Turbo (đo ở udemy: ~1,1 GB) + dư
RAM_RESERVE_GB = 1.0        # chừa cho hệ thống
MAX_WORKERS = 6
POLL_S = 5


def free_ram_gb() -> float | None:
    """RAM vật lý còn trống (GB), None nếu không đọc được."""
    try:
        class Mem(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                        ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
        m = Mem()
        m.len = ctypes.sizeof(Mem)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.avail / 2**30
    except Exception:
        try:
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
        except Exception:
            return None


def pick_workers(requested: int | None, todo: int) -> int:
    if requested:
        return max(1, min(requested, todo))
    free = free_ram_gb()
    by_ram = 1 if free is None else int((free - RAM_RESERVE_GB) // GB_PER_WORKER)
    by_cpu = max(1, (os.cpu_count() or 4) // 2)
    return max(1, min(by_ram, by_cpu, MAX_WORKERS, todo))


def missing(takes: list[dict], voice: str) -> list[dict]:
    """Câu chưa có WAV hợp lệ ở thư mục gộp (cùng điều kiện bỏ qua của make_voice.py)."""
    idx_path = VOICE_DIR / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    out = []
    for t in takes:
        key = f"{t['spoken']}|{voice}|{TEMPO}"
        if not ((VOICE_DIR / f"{t['id']}.wav").exists() and index.get(t["id"], {}).get("key") == key):
            out.append(t)
    return out


def split_round_robin(takes: list[dict], n: int) -> list[list[str]]:
    """Chia xoay vòng theo thứ tự -> mỗi worker có cả câu dài lẫn ngắn (tải đều)."""
    return [[t["id"] for t in takes[k::n]] for k in range(n)]


def merge(workdirs: list[Path], all_ids: list[str]) -> int:
    """Chép WAV + gộp index.json của các worker vào VOICE_DIR. Trả số câu đã gộp."""
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    idx_path = VOICE_DIR / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    merged = 0
    for wd in workdirs:
        wi = wd / "index.json"
        if not wi.exists():
            continue
        for tid, entry in json.loads(wi.read_text(encoding="utf-8")).items():
            src = wd / f"{tid}.wav"
            if tid in all_ids and src.exists():
                shutil.copy2(src, VOICE_DIR / f"{tid}.wav")
                index[tid] = entry
                merged += 1
    tmp = idx_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(idx_path)
    return merged


def write_progress(done: int, total: int, started: float) -> None:
    el = max(1e-6, time.time() - started)
    rate = done / el
    eta = int((total - done) / rate) if rate > 0 and done else None
    (VOICE_DIR / "progress.json").write_text(json.dumps(
        {"step": "giọng song song", "done": done, "total": total, "pct": round(100 * done / total, 1),
         "eta_sec": eta, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False, indent=1),
        encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=0, help="số tiến trình (0 = tự tính theo RAM trống)")
    ap.add_argument("--limit", type=int, default=0, help="chỉ làm N câu thiếu đầu tiên (thử nhanh)")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    takes = load_takes()
    todo = missing(takes, args.voice)
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(takes)} câu · còn thiếu {len(todo)} · RAM trống {free_ram_gb() or 0:.1f} GB", flush=True)
    if not todo:
        print("Không còn câu nào cần sinh. Chạy whisper_takes.py tiếp.")
        return
    n = pick_workers(args.workers, len(todo))
    shards = split_round_robin(todo, n)
    print(f"{n} worker · " + " · ".join(f"w{k}:{len(s)} câu" for k, s in enumerate(shards)), flush=True)
    if args.dry_run:
        return

    env = {**os.environ, "PYTHONUTF8": "1", "VIENEU_ONNX_THREADS": "1", "OMP_NUM_THREADS": "1", "CHUONG": ID}
    workdirs, procs, logs = [], [], []
    started = time.time()
    for k, ids in enumerate(shards):
        wd = WORK / f"voice_w{k}"
        wd.mkdir(parents=True, exist_ok=True)
        log = open(WORK / f"voice_w{k}.log", "a", encoding="utf-8")
        cmd = [sys.executable, str(ROOT / "tools" / "make_voice_worker.py"), "--voice", args.voice,
               "--only", ",".join(ids), "--out", str(wd)]
        procs.append(subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT))
        workdirs.append(wd)
        logs.append(log)

    all_ids = [t["id"] for t in todo]
    try:
        while any(p.poll() is None for p in procs):
            time.sleep(POLL_S)
            done = sum(len(list(wd.glob("S*.wav"))) - len(list(wd.glob("S*.raw.wav"))) for wd in workdirs)
            write_progress(done, len(todo), started)
            print(f"  {done}/{len(todo)} câu · {time.time() - started:.0f}s", flush=True)
    finally:
        for log in logs:
            log.close()

    failed = [k for k, p in enumerate(procs) if p.returncode != 0]
    merged = merge(workdirs, all_ids)
    write_progress(merged, len(todo), started)
    print(f"Đã gộp {merged}/{len(todo)} câu vào {VOICE_DIR} trong {time.time() - started:.0f}s", flush=True)
    if failed:
        raise SystemExit(f"Worker lỗi: {failed} — xem work/{ID}/voice_w<k>.log; chạy lại lệnh này để làm nốt câu thiếu.")
    still = missing(takes, args.voice)
    if still and not args.limit:
        raise SystemExit(f"Còn thiếu {len(still)} câu: {[t['id'] for t in still][:10]} — chạy lại để làm nốt.")


if __name__ == "__main__":
    main()
