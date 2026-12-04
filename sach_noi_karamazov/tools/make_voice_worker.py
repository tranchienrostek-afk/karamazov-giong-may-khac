# -*- coding: utf-8 -*-
"""Chạy make_voice.py nhưng ép VieNeu (ONNX) dùng ít luồng — để nhiều tiến trình chạy song song không tranh nhau CPU.

Vì sao: Vieneu(mode="v3turbo") dựng OnnxV3LiteEngine với threads=0 (ONNX tự lấy HẾT nhân CPU cho một luồng
sinh từng token nhỏ). Đo trong dự án udemy/app/dub_helpers.py: cách đó chậm ~3,25 lần so với threads=1.
Cách nhanh là nhiều engine, mỗi engine ghim 1 luồng, chạy cùng lúc (xem make_voice_parallel.py).

Không đổi giọng/tham số sinh: chỉ đặt số luồng ONNX. Cách dùng y như make_voice.py:
    VIENEU_ONNX_THREADS=1 CHUONG=q2c3 python tools/make_voice_worker.py --only S001,S002 --out <thư mục>
"""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

THREADS = int(os.environ.get("VIENEU_ONNX_THREADS", "1"))


def pin_onnx_threads(n: int) -> bool:
    """Đặt threads mặc định = n cho OnnxV3LiteEngine. Trả False nếu bản vieneu này không có tham số `threads`."""
    import inspect

    from vieneu._v3_turbo_engine import onnx_runtime_lite as mod

    cls = mod.OnnxV3LiteEngine
    if "threads" not in inspect.signature(cls.__init__).parameters:
        return False
    original = cls.__init__

    def patched(self, *args, **kwargs):
        kwargs.setdefault("threads", n)
        return original(self, *args, **kwargs)

    cls.__init__ = patched
    return True


def main() -> None:
    if not pin_onnx_threads(THREADS):
        print("!! Bản vieneu này không nhận tham số threads — worker chạy với mặc định (có thể chậm).", flush=True)
    os.environ.setdefault("OMP_NUM_THREADS", str(THREADS))
    here = Path(__file__).resolve().parent
    sys.argv = [str(here / "make_voice.py"), *sys.argv[1:]]
    runpy.run_path(str(here / "make_voice.py"), run_name="__main__")


if __name__ == "__main__":
    main()
