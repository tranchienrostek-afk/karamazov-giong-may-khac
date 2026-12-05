# -*- coding: utf-8 -*-
"""relay.py — chuyển file giữa các máy của chủ qua máy chủ trung gian (SFTP, tài khoản `relay` bị nhốt trong /srv/relay).

Mỗi máy có một tên (home, work, ...) và một hộp thư trên máy chủ: /box/<tên>.
Gửi = đặt file vào hộp của máy nhận. Nhận = tải về, kiểm SHA-256 + kích thước, rồi xoá trên máy chủ.

Dùng hằng ngày (mọi máy):
    python relay.py send <file|thư mục> --to work [--note "giọng q2c3"]   # thư mục tự nén zip
    python relay.py list                                                   # xem hộp của mình
    python relay.py get [tên file ...] [--dest D:/nhan] [--keep]           # không tên = nhận hết
    python relay.py df                                                     # chỗ trống trên máy chủ

Cài một lần trên mỗi máy:
    python relay.py init --me work --host <IP> --expect-fp SHA256:...      # tạo khoá riêng, in khoá công khai
Quản trị (chỉ máy có quyền root vào máy chủ):
    python relay.py admin-setup                                            # tạo tài khoản relay + chroot (làm 1 lần)
    python relay.py admin-addkey "<dòng ssh-ed25519 ...>" --label work      # cho một máy vào
    python relay.py admin-removekey --label work

Cấu hình máy đặt ở ~/.relay/config.json (đổi chỗ bằng biến RELAY_DIR). Khoá riêng ~/.relay/id_ed25519 không bao giờ rời máy.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RELAY_DIR = Path(os.environ.get("RELAY_DIR", Path.home() / ".relay"))
CONFIG = RELAY_DIR / "config.json"
KEY = RELAY_DIR / "id_ed25519"
KNOWN = RELAY_DIR / "known_hosts"
RESERVE_KB = 1024 * 1024          # chừa 1 GB trên máy chủ (đang chạy app thật)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
PUBKEY_RE = re.compile(r"^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( [A-Za-z0-9._@-]+)?$")
LABEL_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


# ---------- tiện ích ----------
def exe(name: str) -> str:
    win = Path(r"C:\Windows\System32\OpenSSH") / f"{name}.exe"   # Git Bash ssh vướng khoá có mật khẩu
    if win.exists():
        return str(win)
    found = shutil.which(name)
    if not found:
        sys.exit(f"Không tìm thấy {name}. Cài OpenSSH client.")
    return found


def load_cfg() -> dict:
    if not CONFIG.exists():
        sys.exit(f"Chưa cài: chạy `python relay.py init --me <tên máy> --host <IP>` trước ({CONFIG}).")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def ssh_opts(cfg: dict) -> list[str]:
    return ["-i", str(KEY), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", f"UserKnownHostsFile={KNOWN}", "-o", "StrictHostKeyChecking=yes", "-P", str(cfg.get("port", 22))]


def sftp(cfg: dict, commands: list[str], check: bool = True) -> str:
    """Chạy một loạt lệnh sftp (mỗi phần tử một dòng). Lệnh bắt đầu bằng '-' được phép lỗi."""
    with tempfile.NamedTemporaryFile("w", suffix=".sftp", delete=False, encoding="utf-8") as f:
        f.write("\n".join(commands) + "\n")
        batch = f.name
    try:
        r = subprocess.run([exe("sftp"), *ssh_opts(cfg), "-b", batch, f"{cfg['user']}@{cfg['host']}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        os.unlink(batch)
    if check and r.returncode != 0:
        sys.exit(f"sftp lỗi ({r.returncode}):\n{r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def q(p: str) -> str:
    """Bọc tên cho sftp. sftp coi '\\' trong nháy là ký tự thoát -> đổi đường dẫn Windows sang '/'."""
    return '"' + str(p).replace("\\", "/") + '"'


def free_kb(cfg: dict) -> int | None:
    out = sftp(cfg, ["df ."], check=False)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].isdigit():
            return int(parts[2])              # Size Used Avail ...
    return None


# ---------- lệnh hằng ngày ----------
def cmd_send(a) -> None:
    cfg = load_cfg()
    src = Path(a.path).resolve()
    tmpdir = None
    if src.is_dir():
        tmpdir = Path(tempfile.mkdtemp())
        src = Path(shutil.make_archive(str(tmpdir / src.name), "zip", src.parent, src.name))
        print(f"Đã nén thư mục thành {src.name} ({src.stat().st_size / 2**20:.1f} MB)")
    if not src.is_file():
        sys.exit(f"Không thấy file: {src}")
    name = a.name or src.name
    if not NAME_RE.match(name):
        sys.exit(f"Tên '{name}' chỉ được chữ/số/._- (tối đa 64). Dùng --name để đặt tên khác.")
    size = src.stat().st_size
    avail = free_kb(cfg)
    if avail is not None and size // 1024 > avail - RESERVE_KB:
        sys.exit(f"Máy chủ còn {avail / 2**20:.1f} GB, file {size / 2**30:.2f} GB — vượt phần chừa 1 GB. Không gửi.")
    digest = sha256(src)
    manifest = {"name": name, "size": size, "sha256": digest, "from": cfg["me"], "to": a.to,
                "note": a.note or "", "sent_at": dt.datetime.now().isoformat(timespec="seconds")}
    man = Path(tempfile.mkdtemp()) / f"{name}.manifest.json"
    man.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    box = f"{a.to}/"
    print(f"Gửi {name} ({size / 2**20:.1f} MB) tới hộp '{a.to}' ...", flush=True)
    sftp(cfg, [f"-rm {q(box + '.part_' + name)}", f"put {q(str(src))} {q(box + '.part_' + name)}",
               f"-rm {q(box + name)}", f"rename {q(box + '.part_' + name)} {q(box + name)}",
               f"put {q(str(man))} {q(box + name + '.manifest.json')}"])   # manifest cuối cùng = tín hiệu "đã xong"
    print(f"XONG. sha256 {digest}\nBáo máy '{a.to}' chạy: python relay.py get {name}")
    if tmpdir:
        shutil.rmtree(tmpdir, ignore_errors=True)


def manifests(cfg: dict) -> list[dict]:
    tmp = Path(tempfile.mkdtemp())
    # Không bọc nháy: sftp Windows coi '*' trong nháy là chữ thường. Tên hộp đã qua LABEL_RE (không dấu cách).
    sftp(cfg, [f"-get {cfg['me']}/*.manifest.json {q(str(tmp))}/"], check=False)
    out = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(tmp.glob("*.manifest.json"))]
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def cmd_list(a) -> None:
    cfg = load_cfg()
    items = manifests(cfg)
    if not items:
        print(f"Hộp '{cfg['me']}' trống.")
    for m in items:
        print(f"{m['name']:40s} {m['size'] / 2**20:8.1f} MB  từ {m['from']:6s} {m['sent_at']}  {m.get('note', '')}")


def cmd_get(a) -> None:
    cfg = load_cfg()
    items = [m for m in manifests(cfg) if not a.names or m["name"] in a.names]
    missing = set(a.names or []) - {m["name"] for m in items}
    if missing:
        sys.exit(f"Không có trong hộp (hoặc chưa gửi xong): {sorted(missing)}")
    if not items:
        print(f"Hộp '{cfg['me']}' trống.")
        return
    dest = Path(a.dest or Path.cwd()).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    box = f"{cfg['me']}/"
    for m in items:
        part = dest / f"{m['name']}.part"
        print(f"Nhận {m['name']} ({m['size'] / 2**20:.1f} MB) ...", flush=True)
        sftp(cfg, [f"get {q(box + m['name'])} {q(str(part))}"])
        got = sha256(part)
        if part.stat().st_size != m["size"] or got != m["sha256"]:
            sys.exit(f"!! {m['name']} SAI: kích thước {part.stat().st_size}/{m['size']}, sha256 {got} ≠ {m['sha256']}. "
                     "Giữ nguyên bản trên máy chủ; tải lại sau.")
        final = dest / m["name"]
        part.replace(final)
        print(f"  OK sha256 khớp → {final}")
        if not a.keep:
            sftp(cfg, [f"rm {q(box + m['name'])}", f"rm {q(box + m['name'] + '.manifest.json')}"])
            print("  đã xoá trên máy chủ")


def cmd_df(a) -> None:
    cfg = load_cfg()
    avail = free_kb(cfg)
    print("Không đọc được chỗ trống." if avail is None else f"Máy chủ còn trống {avail / 2**20:.1f} GB (chừa 1 GB).")


# ---------- cài đặt ----------
def cmd_init(a) -> None:
    if not LABEL_RE.match(a.me):
        sys.exit("--me: chữ thường/số/_-, ví dụ home, work")
    RELAY_DIR.mkdir(parents=True, exist_ok=True)
    if not KEY.exists():
        subprocess.run([exe("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", f"relay-{a.me}", "-f", str(KEY)], check=True)
    # ssh-keyscan của Windows (9.5) không thoả thuận được KEX với sshd 10.x -> để chính ssh ghi khoá máy chủ
    # (accept-new ghi sau bước trao khoá, trước xác thực; lỗi xác thực không sao), rồi so vân tay bên dưới.
    KNOWN.unlink(missing_ok=True)
    subprocess.run([exe("ssh"), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
                    "-o", f"UserKnownHostsFile={KNOWN}", "-o", "HostKeyAlgorithms=ssh-ed25519",
                    "-o", "PreferredAuthentications=publickey", "-i", str(KEY), "-o", "IdentitiesOnly=yes",
                    "-p", str(a.port), f"relay@{a.host}", "exit"], capture_output=True, text=True)
    if not KNOWN.exists() or not KNOWN.read_text(encoding="utf-8").strip():
        sys.exit(f"Không lấy được khoá máy chủ {a.host}.")
    fp = subprocess.run([exe("ssh-keygen"), "-l", "-f", str(KNOWN)], capture_output=True, text=True).stdout.split()[1]
    if a.expect_fp and fp != a.expect_fp:
        KNOWN.unlink()
        sys.exit(f"!! Dấu vân tay máy chủ {fp} KHÁC {a.expect_fp}. Dừng — hỏi chủ.")
    CONFIG.write_text(json.dumps({"me": a.me, "host": a.host, "port": a.port, "user": "relay"}, indent=1), encoding="utf-8")
    print(f"Máy này: '{a.me}'. Máy chủ {a.host} vân tay {fp}{' (khớp)' if a.expect_fp else ' — so với chủ!'}")
    print("Gửi dòng khoá CÔNG KHAI dưới đây cho máy quản trị (admin-addkey). Khoá riêng ở lại máy này:\n")
    print(Path(str(KEY) + ".pub").read_text(encoding="utf-8").strip())


SETUP_SH = r"""set -e
id relay >/dev/null 2>&1 || useradd -M -d /srv/relay -s /usr/sbin/nologin relay
install -d -m 755 -o root -g root /srv/relay /srv/relay/.ssh
install -d -m 755 -o root -g root /srv/relay/box
for b in {boxes}; do install -d -m 700 -o relay -g relay /srv/relay/box/$b; done
touch /srv/relay/.ssh/authorized_keys; chown root:root /srv/relay/.ssh/authorized_keys; chmod 644 /srv/relay/.ssh/authorized_keys
cat > /etc/ssh/sshd_config.d/50-relay.conf <<'EOF'
# relay.py: tài khoản chuyển file giữa các máy của chủ. Chỉ SFTP, nhốt trong /srv/relay.
Match User relay
    ChrootDirectory /srv/relay
    ForceCommand internal-sftp -d /box
    AllowTcpForwarding no
    X11Forwarding no
    PermitTTY no
    PasswordAuthentication no
EOF
sshd -t
systemctl reload ssh 2>/dev/null || systemctl reload sshd
echo SETUP_OK
"""


def root_ssh(a, script: str) -> str:
    cfg = load_cfg()
    r = subprocess.run([exe("ssh"), "-o", "BatchMode=yes", "-o", f"UserKnownHostsFile={KNOWN}",
                        "-o", "StrictHostKeyChecking=yes", "-p", str(cfg.get("port", 22)), f"root@{cfg['host']}", "sh -s"],
                       input=script.replace("\r\n", "\n").encode("utf-8"), capture_output=True)  # bytes: Windows không chèn CR
    out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    if r.returncode != 0:
        sys.exit(f"Lỗi trên máy chủ:\n{err.strip() or out.strip()}")
    return out


def cmd_admin_setup(a) -> None:
    boxes = a.boxes.split(",")
    if not all(LABEL_RE.match(b) for b in boxes):
        sys.exit("--boxes: tên máy chữ thường, cách nhau dấu phẩy")
    print(root_ssh(a, SETUP_SH.replace("{boxes}", " ".join(boxes))).strip())


def cmd_admin_addkey(a) -> None:
    line = a.pubkey.strip()
    if not PUBKEY_RE.match(line) or not LABEL_RE.match(a.label):
        sys.exit("Khoá phải là MỘT dòng 'ssh-ed25519 AAAA... [chú thích]'; --label chữ thường.")
    key_only = " ".join(line.split()[:2])
    script = (f"set -e\ninstall -d -m 700 -o relay -g relay /srv/relay/box/{a.label}\n"
              f"sed -i '/ relay-label:{a.label}$/d' /srv/relay/.ssh/authorized_keys\n"
              f"echo 'restrict {key_only} relay-label:{a.label}' >> /srv/relay/.ssh/authorized_keys\n"
              "grep -c relay-label: /srv/relay/.ssh/authorized_keys\n")
    print(f"Đã cho máy '{a.label}' vào. Số máy đang có quyền: {root_ssh(a, script).strip()}")


def cmd_admin_removekey(a) -> None:
    if not LABEL_RE.match(a.label):
        sys.exit("--label chữ thường")
    out = root_ssh(a, f"sed -i '/ relay-label:{a.label}$/d' /srv/relay/.ssh/authorized_keys\n"
                      "grep -c relay-label: /srv/relay/.ssh/authorized_keys || true\n")
    print(f"Đã gỡ máy '{a.label}'. Còn lại: {out.strip()}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send"); s.add_argument("path"); s.add_argument("--to", required=True)
    s.add_argument("--note"); s.add_argument("--name"); s.set_defaults(fn=cmd_send)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    s = sub.add_parser("get"); s.add_argument("names", nargs="*"); s.add_argument("--dest")
    s.add_argument("--keep", action="store_true"); s.set_defaults(fn=cmd_get)
    s = sub.add_parser("df"); s.set_defaults(fn=cmd_df)
    s = sub.add_parser("init"); s.add_argument("--me", required=True); s.add_argument("--host", required=True)
    s.add_argument("--port", type=int, default=22); s.add_argument("--expect-fp"); s.set_defaults(fn=cmd_init)
    s = sub.add_parser("admin-setup"); s.add_argument("--boxes", default="home,work"); s.set_defaults(fn=cmd_admin_setup)
    s = sub.add_parser("admin-addkey"); s.add_argument("pubkey"); s.add_argument("--label", required=True)
    s.set_defaults(fn=cmd_admin_addkey)
    s = sub.add_parser("admin-removekey"); s.add_argument("--label", required=True); s.set_defaults(fn=cmd_admin_removekey)
    a = ap.parse_args()
    if a.cmd == "send" and not LABEL_RE.match(a.to):
        sys.exit("--to: tên máy nhận, ví dụ home, work")
    a.fn(a)


if __name__ == "__main__":
    main()
