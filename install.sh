#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== ClipSync Installer ==="
echo

# Install script
mkdir -p ~/.local/bin
cp "$SCRIPT_DIR/clipsync.py" ~/.local/bin/clipsync.py
chmod +x ~/.local/bin/clipsync.py
echo "[ok] Script installed to ~/.local/bin/clipsync.py"

# Detect mode
echo
echo "How should this machine run?"
echo "  1) Server (--listen) - other machines connect to this one"
echo "  2) Client (--connect) - connects to a server"
echo
read -rp "Choose [1/2]: " MODE

mkdir -p ~/.config/systemd/user

if [[ "$MODE" == "1" ]]; then
    cp "$SCRIPT_DIR/clipsync-server.service" ~/.config/systemd/user/clipsync.service
    echo "[ok] Server service installed"
else
    read -rp "Server IP address: " SERVER_IP
    sed "s/192.168.68.78/$SERVER_IP/g" "$SCRIPT_DIR/clipsync-client.service" \
        > ~/.config/systemd/user/clipsync.service
    echo "[ok] Client service installed (connecting to $SERVER_IP)"
fi

systemctl --user daemon-reload
systemctl --user enable --now clipsync.service
echo
systemctl --user status clipsync.service --no-pager
echo
echo "[ok] ClipSync is running and will start on login"
