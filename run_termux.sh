#!/data/data/com.termux/files/usr/bin/bash
# Run the ASI portal on Android. First run installs everything inside Ubuntu (proot).
set -e
APP="$(cd "$(dirname "$0")" && pwd)"
termux-wake-lock 2>/dev/null || true
command -v proot-distro >/dev/null || { pkg update -y && pkg install -y proot-distro; }
proot-distro login ubuntu -- true 2>/dev/null || proot-distro install ubuntu
proot-distro login ubuntu --bind "$APP:/opt/asi" -- bash -c '
set -e
if [ ! -f /root/asi-venv/.ready ]; then
  apt-get update
  apt-get install -y python3-venv libgl1 libglib2.0-0
  python3 -m venv /root/uv-venv
  /root/uv-venv/bin/pip install uv
  /root/uv-venv/bin/uv venv --clear --python 3.12 /root/asi-venv
  /root/uv-venv/bin/uv pip install --link-mode=copy --python /root/asi-venv/bin/python -r /opt/asi/requirements.txt
  touch /root/asi-venv/.ready
fi
cd /opt/asi
echo "Open http://127.0.0.1:8766 in your phone browser"
/root/asi-venv/bin/python server.py
'
