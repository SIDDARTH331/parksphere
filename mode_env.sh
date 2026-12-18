#!/bin/bash
# Source after .env, from the project directory. Hardware is opt-in.
MODE=simulation
LAN=false
for option in "$@"; do
    case "$option" in
        --hardware) MODE=hardware ;;
        --simulation) MODE=simulation ;;
        --lan) LAN=true ;;
        *) echo "[ERROR] Unknown option: $option"; exit 2 ;;
    esac
done
if [ "$LAN" = true ]; then export HOST=0.0.0.0; else export HOST=127.0.0.1; fi
export PORT="${PORT:-5001}"
export SERVER_URL="http://127.0.0.1:$PORT"
if [ "$MODE" = hardware ]; then
    if [ "$(uname -s)" != Linux ] || ! grep -aq 'Raspberry Pi' /proc/device-tree/model 2>/dev/null; then
        echo "[ERROR] GPIO hardware mode requires a Raspberry Pi."
        exit 1
    fi
    export SIMULATION_MODE=false
    export DATABASE_PATH="$PROJECT_DIR/hardware_data/prototype.db"
    export QR_FOLDER="$PROJECT_DIR/hardware_data/private_qr"
    mkdir -p "$PROJECT_DIR/hardware_data"
else
    export SIMULATION_MODE=true
    export DATABASE_PATH="$PROJECT_DIR/test_data/simulation.db"
    export QR_FOLDER="$PROJECT_DIR/test_data/private_qr"
    mkdir -p "$PROJECT_DIR/test_data"
fi
