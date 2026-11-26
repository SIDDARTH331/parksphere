#!/bin/bash
# ============================================================
# Smart Parking Management System Launch Script
# ============================================================

cd "$(dirname "$0")"

# Use virtual environment python if present
if [ -f "venv/bin/python" ]; then
    PYTHON_BIN="venv/bin/python"
else
    PYTHON_BIN="python3"
fi

echo "=========================================================="
echo "   🚗 Smart Parking Management System Server Launch"
echo "=========================================================="
echo "Starting Flask web server on http://127.0.0.1:5001 ..."
$PYTHON_BIN app.py
