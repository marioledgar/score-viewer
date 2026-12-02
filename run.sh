#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d "venv" ]; then
    echo "[INFO] Creating Python virtual environment (venv)..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install -r backend/requirements.txt -q

LOCAL_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$LOCAL_IP" ]; then
    LOCAL_IP="localhost"
fi

echo "==================================================="
echo "            Starting Score Viewer"
echo "==================================================="
echo "  Local (this computer): http://localhost:8000"
echo "  iPad / Tablet (same Wi-Fi): http://${LOCAL_IP}:8000"
echo "==================================================="
echo ""

uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
