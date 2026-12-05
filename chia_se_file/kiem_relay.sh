#!/usr/bin/env bash
# Thử đầu-cuối relay.py trên MỘT máy: giả máy thứ hai bằng RELAY_DIR riêng (nhãn worktest), rồi gỡ nó đi.
# Chạy từ máy có quyền admin:  bash kiem_relay.sh <IP> <vân tay máy chủ>   (tạm dùng D:/relay_test vì C: hay đầy)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-/c/Users/Admin/AppData/Local/Programs/Python/Python311/python.exe}"
export PYTHONUTF8=1
T="${T:-/d/relay_test}"
rm -rf "$T"; mkdir -p "$T/src/thu_muc" "$T/nhan_home" "$T/nhan_work"
R() { "$PY" "$HERE/relay.py" "$@"; }
W() { RELAY_DIR="$T/cfg_work" "$PY" "$HERE/relay.py" "$@"; }

echo "== máy giả worktest: init + cấp quyền"
W init --me worktest --host "$1" --expect-fp "$2" | tail -1 > "$T/work.pub"
R admin-addkey "$(cat "$T/work.pub")" --label worktest

echo "== worktest gửi 1 file + 1 thư mục cho home"
head -c 3000000 /dev/urandom > "$T/src/ngau_nhien.bin"
echo "xin chào" > "$T/src/thu_muc/a.txt"; echo "b" > "$T/src/thu_muc/b.txt"
W send "$T/src/ngau_nhien.bin" --to home --note "thử file"
W send "$T/src/thu_muc" --to home --note "thử thư mục"
echo "== home xem + nhận"
R list
R get --dest "$T/nhan_home"
cmp "$T/src/ngau_nhien.bin" "$T/nhan_home/ngau_nhien.bin" && echo "file giống hệt bản gốc"
"$PY" -c "import zipfile,sys;print('zip:',sorted(zipfile.ZipFile(sys.argv[1]).namelist()))" "$T/nhan_home/thu_muc.zip"
R list

echo "== home gửi cho worktest, worktest nhận"
R send "$T/src/ngau_nhien.bin" --to worktest --name tra_lai.bin
W get tra_lai.bin --dest "$T/nhan_work"
cmp "$T/src/ngau_nhien.bin" "$T/nhan_work/tra_lai.bin" && echo "chiều ngược lại cũng giống hệt"

echo "== nhốt: tài khoản relay không đọc được ngoài /srv/relay"
printf 'ls /etc\n' > "$T/esc.sftp"
if "/c/Windows/System32/OpenSSH/sftp.exe" -i "$T/cfg_work/id_ed25519" -o IdentitiesOnly=yes -o BatchMode=yes \
     -o UserKnownHostsFile="$T/cfg_work/known_hosts" -b "$T/esc.sftp" "relay@$1" 2>&1 | grep -q passwd; then
  echo "!! THOÁT ĐƯỢC chroot"; exit 1
else echo "không thấy /etc của máy chủ (đúng)"; fi
if "/c/Windows/System32/OpenSSH/ssh.exe" -i "$T/cfg_work/id_ed25519" -o IdentitiesOnly=yes -o BatchMode=yes \
     -o UserKnownHostsFile="$T/cfg_work/known_hosts" "relay@$1" id 2>&1 | grep -q uid=; then
  echo "!! CÓ SHELL"; exit 1
else echo "không có shell (đúng)"; fi

echo "== dọn: gỡ quyền worktest, xoá thư mục thử"
R admin-removekey --label worktest
rm -rf "$T"
echo "KIỂM RELAY: ĐẠT"
