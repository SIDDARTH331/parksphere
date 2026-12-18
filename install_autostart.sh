#!/bin/bash
# Install a non-root service for headless Raspberry Pi operation.
set -Eeuo pipefail
cd "$(dirname "$0")"
PROJECT_DIR="$(pwd -P)"
START=false
case "${1:-}" in
    "") ;;
    --start) START=true ;;
    *) echo "Usage: bash install_autostart.sh [--start]"; exit 2 ;;
esac
if [ "$(uname -s)" != Linux ] || ! grep -aq 'Raspberry Pi' /proc/device-tree/model 2>/dev/null; then
    echo "[ERROR] Run this only on Raspberry Pi OS."
    exit 1
fi
if [ "$(id -u)" = 0 ]; then
    echo "[ERROR] Run as your normal Raspberry Pi user, not with sudo."
    exit 1
fi
if [ ! -x .venv/bin/python ] || [ ! -f .env ] || [ ! -f hardware_data/prototype.db ]; then
    echo "First run bash setup.sh --hardware"
    exit 1
fi
# Quote the project path for systemd; reject characters with special meaning.
case "$PROJECT_DIR" in
    *\"*|*\\*|*%*|*\$*|*$'\n'*) echo "[ERROR] Unsupported project path"; exit 1 ;;
esac
if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx gpio; then
    echo "[ERROR] The current account is not in the gpio group."
    echo "Ask the Pi administrator to add it, then log in again."
    exit 1
fi
SERVICE=$(mktemp)
trap 'rm -f "$SERVICE"' EXIT
cat > "$SERVICE" <<UNIT
[Unit]
Description=ParkSphere supervised miniature parking prototype
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=$(id -un)
ExecStart=/bin/bash "$PROJECT_DIR/run.sh" --hardware --lan
Restart=on-failure
RestartSec=10
KillMode=mixed
TimeoutStopSec=40
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
sudo install -m 0644 "$SERVICE" /etc/systemd/system/parksphere.service
sudo systemctl daemon-reload
if [ "$START" = true ]; then
    sudo systemctl enable --now parksphere.service
else
    sudo systemctl enable parksphere.service
fi
echo "Auto-start installed. It will run at the next boot."
echo "After checking wiring and stopping any manual instance, start with:"
echo "  sudo systemctl start parksphere"
echo "  sudo systemctl status parksphere --no-pager"
echo "To disable: sudo systemctl disable --now parksphere"
