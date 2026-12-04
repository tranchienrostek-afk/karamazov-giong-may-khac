#!/usr/bin/env bash
# Sinh giọng + chấm Whisper. Dùng python của máy này: PY=<đường dẫn python> (mặc định `python`).
#   cd sach_noi_karamazov && CHUONG=q2c3 bash tools/run_voice_may_khac.sh
cd "$(dirname "$0")/.."
: "${CHUONG:?đặt CHUONG=q2c3}"
export PYTHONUTF8=1 CHUONG
PY="${PY:-python}"
mkdir -p "work/$CHUONG"
{ echo "START $CHUONG $(date)"
  "$PY" tools/make_voice.py && "$PY" tools/whisper_takes.py && echo "CHAIN DONE $(date)" || echo "CHAIN FAILED $(date)"
} >> "work/$CHUONG/voice_run.log" 2>&1
