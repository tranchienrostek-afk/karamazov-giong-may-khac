#!/usr/bin/env bash
# Thử DỰNG trên máy khác: kiểm đồ nghề -> dựng 2 phút phim 1080p (giây 600–720 của Chương II, có 2 lần chuyển tranh)
# -> đo phút máy / phút phim -> gửi đoạn phim về máy nhà qua relay để so hình với bản máy nhà đã dựng.
#   cd sach_noi_karamazov && PY=<python> RELAY=<đường dẫn relay.py> bash tools/thu_dung_may_khac.sh [số worker]
# Cần trước: đã giải nén q2c2_du_lieu_dung.zip (nhận qua relay) tại gốc repo.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONUTF8=1 CHUONG=q2c2
PY="${PY:-python}"
RELAY="${RELAY:-$USERPROFILE/.claude/skills/sharing-files-between-machines/relay.py}"
W="${1:-3}"
T0=600; T1=720
fail() { echo "!! $*"; exit 1; }

echo "== 1. đồ nghề"
"$PY" -c "import numpy, soundfile, PIL, scipy; print('python ok', numpy.__version__, PIL.__version__)" \
  || fail "thiếu thư viện: $PY -m pip install numpy soundfile pillow scipy"
ffmpeg -hide_banner -version | head -1 || fail "thiếu ffmpeg trong PATH"
for f in seguisb.ttf times.ttf timesbd.ttf; do [ -f "/c/Windows/Fonts/$f" ] || [ -f "C:/Windows/Fonts/$f" ] || fail "thiếu font $f"; done
echo "font ok"
[ -f work/q2c2/timeline.json ] && [ "$(ls work/q2c2/voice/S*.wav | wc -l)" = 315 ] || fail "chưa giải nén đủ dữ liệu q2c2 (timeline + 315 wav)"
[ "$(ls assets/q2c2_*.png | wc -l)" = 22 ] || fail "thiếu tranh assets/q2c2_*.png (cần 22)"
"$PY" -c "import os,shutil;print('CPU', os.cpu_count(), '· ổ trống GB', round(shutil.disk_usage('.').free/1e9,1))"
powershell -NoProfile -Command "'RAM trống GB: ' + [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)" 2>/dev/null

echo "== 2. dựng ${T0}-${T1}s, 1080p, $W worker"
S=$(date +%s)
"$PY" tools/render.py --range $T0 $T1 --workers "$W" --out thu_${T0}_${T1}.mp4 | tee work/q2c2/thu_dung.log || fail "render lỗi (xem work/q2c2/thu_dung.log)"
E=$(( $(date +%s) - S ))
OUT=$(grep -o 'Xong .*thu_[0-9_]*\.mp4' work/q2c2/thu_dung.log | tail -1 | sed 's/^Xong //')
[ -f "$OUT" ] || fail "không thấy file ra"
"$PY" -c "print(f'ĐO: {$E} s máy cho {$T1-$T0} s phim = {$E/($T1-$T0):.2f} phút máy / phút phim (máy nhà: 1,5–2,8)')"

echo "== 3. gửi về máy nhà"
"$PY" "$RELAY" send "$OUT" --to home --name "thu_dung_q2c2_${T0}_${T1}.mp4" --note "máy công ty: ${E}s cho $((T1-T0))s phim, $W worker"
echo "XONG THỬ DỰNG — nhắn máy nhà: RELAY: đã gửi thu_dung_q2c2_${T0}_${T1}.mp4, đo ${E}s/$((T1-T0))s"
