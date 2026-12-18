#!/bin/bash
# One-time installation on Raspberry Pi OS, with real hardware and LAN hosting.
set -Eeuo pipefail
cd "$(dirname "$0")"
PROJECT_DIR="$(pwd -P)"
if [ "$(uname -s)" != Linux ] || ! grep -aq 'Raspberry Pi' /proc/device-tree/model 2>/dev/null; then
    echo "Run this installer on your Raspberry Pi, not the Mac."
    exit 1
fi
if [ "$(id -u)" = 0 ]; then
    echo "Use your normal Pi account: bash install_pi.sh (no sudo before bash)."
    exit 1
fi
python3 verify_release.py
echo "This installs ParkSphere on the Pi and enables boot-time LAN hosting."
echo "Your existing databases are not copied or deleted. This folder has its own prototype database."
echo "For initial setup, the Pi needs internet access. Use only a trusted LAN."
read -r -p "Continue with installation? [y/N] " answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0

# Only stop an existing service with the user's approval above.
if systemctl is-active --quiet parksphere.service || systemctl is-enabled --quiet parksphere.service; then
    sudo systemctl disable --now parksphere.service
fi
bash setup.sh --hardware
sudo apt-get install -y avahi-daemon
sudo systemctl enable --now avahi-daemon.service
if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx gpio; then
    sudo usermod -aG gpio "$(id -un)"
fi
.venv/bin/python configure_camera.py

echo
echo "Before enabling the service, check HARDWARE_GUIDE.md with power OFF."
echo "HC-SR04 ECHO needs 3.3 V level conversion. Servos need a suitable separate supply and common ground."
echo "Keep the miniature gate area clear and verify wiring first. The model requires supervision."
read -r -p "Wiring checked and miniature gate area clear? Type YES to enable and start: " answer
if [[ "$answer" != YES ]]; then
    echo "Setup finished without enabling auto-start. After checking wiring, run:"
    echo "  bash install_autostart.sh --start"
    exit 0
fi

bash install_autostart.sh --start

# Wait for the actual server AND the controller heartbeat, not just an active unit.
set -a
source "$PROJECT_DIR/.env"
set +a
export PORT="${PORT:-5001}"
if ! .venv/bin/python - <<'PY'
import json, os, sys, time, urllib.request
url = f"http://127.0.0.1:{os.environ['PORT']}/healthz"
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
for _ in range(60):
    try:
        with client.open(url, timeout=2) as r:
            status = json.load(r)
        if status.get("mode") == "HARDWARE" and status.get("controller_online"):
            print("[OK] Hardware-mode server and sensor controller are responding.")
            print(f"Fresh sensor readings: {status['fresh_sensors']}/4 (initial stabilization may take a few seconds)")
            print("QR scanner: " + ("online" if status["camera_online"] else "waiting for IP Webcam" if status["camera_configured"] else "not configured"))
            sys.exit(0)
    except (OSError, ValueError):
        pass
    time.sleep(1)
print("[ERROR] Hardware controller not yet ready. Run the diagnostics below.")
sys.exit(1)
PY
then
    sudo systemctl status parksphere --no-pager || true
    echo "Check: tail -n 50 logs/server.log"
    echo "Check: tail -n 50 logs/controller_console.log"
    exit 1
fi
echo
echo "ParkSphere is enabled at boot. Open from your Mac:"
echo "  http://$(hostname -s).local:$PORT"
echo "IP address(es): $(hostname -I)"
echo "Use the Pi's LAN IP if .local resolution is unavailable."
echo "Do not start a separate Mac server for hardware monitoring."
