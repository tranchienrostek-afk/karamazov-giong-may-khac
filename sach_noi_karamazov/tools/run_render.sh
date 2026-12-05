#!/usr/bin/env bash
# Dựng tách khỏi phiên Claude: CHUONG=c4 bash tools/run_render.sh [--preview] ...
#   -> log work/<id>/render_run.log, tiến độ <WORK>/progress.json
cd "$(dirname "$0")/.."
: "${CHUONG:?đặt CHUONG=c3|c4…}"
export PYTHONUTF8=1 CHUONG
PY="${PY:-C:/Users/Admin/AppData/Local/Programs/Python/Python311/python.exe}"   # máy khác: PY=python bash tools/run_render.sh
mkdir -p "work/$CHUONG"
{
  echo "START $CHUONG $* $(date)"
  "$PY" tools/render.py "$@" && echo "CHAIN DONE $(date)" || echo "CHAIN FAILED $(date)"
} >> "work/$CHUONG/render_run.log" 2>&1
