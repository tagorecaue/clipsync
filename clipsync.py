#!/usr/bin/env python3
"""
Clipboard sync between two machines over TCP.
Runs on both machines - auto-detects Wayland or X11.

Usage:
  clipsync.py --connect <remote-ip>   (client mode - connects to remote)
  clipsync.py --listen                (server mode - waits for connection)
  clipsync.py --listen --connect <ip> (both: listen + connect)

Port: 24801 by default (--port to change)
"""

import subprocess, socket, threading, hashlib, time, argparse, os, sys, json, signal

PORT = 24801
POLL_INTERVAL = 2

def detect_backend():
    if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return "wayland"
    return "x11"

BACKEND = detect_backend()

def log(msg):
    t = time.strftime("%H:%M:%S")
    print(f"[{t}] {msg}", flush=True)

def get_clipboard():
    try:
        if BACKEND == "wayland":
            r = subprocess.run(["wl-paste", "--no-newline"], capture_output=True, timeout=2)
        else:
            r = subprocess.run(["xclip", "-selection", "clipboard", "-o"], capture_output=True, timeout=2)
        if r.returncode == 0:
            return r.stdout
    except Exception:
        pass
    return b""

def set_clipboard(data):
    try:
        if BACKEND == "wayland":
            subprocess.run(["wl-copy"], input=data, timeout=2)
        else:
            subprocess.run(["xclip", "-selection", "clipboard"], input=data, timeout=2)
        return True
    except Exception:
        return False

def make_hash(data):
    return hashlib.md5(data).hexdigest()

def send_msg(sock, data):
    """Send length-prefixed message."""
    encoded = data if isinstance(data, bytes) else data.encode()
    length = len(encoded)
    sock.sendall(length.to_bytes(4, "big") + encoded)

def recv_msg(sock):
    """Receive length-prefixed message."""
    header = b""
    while len(header) < 4:
        chunk = sock.recv(4 - len(header))
        if not chunk:
            return None
        header += chunk
    length = int.from_bytes(header, "big")
    if length > 10_000_000:  # 10MB max
        return None
    data = b""
    while len(data) < length:
        chunk = sock.recv(min(length - len(data), 65536))
        if not chunk:
            return None
        data += chunk
    return data

class ClipSync:
    def __init__(self):
        self.last_hash = ""
        self.lock = threading.Lock()
        self.connections = []
        self.running = True

    def add_connection(self, sock, addr):
        log(f"connected: {addr}")
        self.connections.append(sock)
        # Start receiver thread
        t = threading.Thread(target=self.receiver, args=(sock, addr), daemon=True)
        t.start()

    def receiver(self, sock, addr):
        while self.running:
            try:
                data = recv_msg(sock)
                if data is None:
                    break
                with self.lock:
                    h = make_hash(data)
                    if h != self.last_hash:
                        self.last_hash = h
                        set_clipboard(data)
                        log(f"recv {len(data)} bytes from {addr[0]}")
            except Exception as e:
                log(f"receiver error: {e}")
                break
        log(f"disconnected: {addr}")
        try:
            self.connections.remove(sock)
        except ValueError:
            pass
        sock.close()

    def _broadcast(self, data):
        """Send clipboard data to all connected peers."""
        h = make_hash(data)
        with self.lock:
            if h != self.last_hash:
                self.last_hash = h
                dead = []
                for sock in self.connections:
                    try:
                        send_msg(sock, data)
                        log(f"sent {len(data)} bytes")
                    except Exception:
                        dead.append(sock)
                for s in dead:
                    self.connections.remove(s)

    def watch_wayland(self):
        """Use wl-paste --watch to react to clipboard changes (no polling)."""
        while self.running:
            try:
                proc = subprocess.Popen(
                    ["wl-paste", "--watch", "echo", "CLIP_CHANGED"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                for line in proc.stdout:
                    if not self.running:
                        break
                    if "CLIP_CHANGED" in line:
                        data = get_clipboard()
                        if data:
                            self._broadcast(data)
                proc.terminate()
            except Exception as e:
                log(f"wl-paste --watch error: {e}, restarting in 3s")
                time.sleep(3)

    def poll_and_send(self):
        """Fallback polling for X11."""
        while self.running:
            try:
                data = get_clipboard()
                if data:
                    self._broadcast(data)
            except Exception:
                pass
            time.sleep(POLL_INTERVAL)

    def listen(self, port):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", port))
        srv.listen(2)
        srv.settimeout(1)
        log(f"listening on :{port}")
        while self.running:
            try:
                conn, addr = srv.accept()
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.add_connection(conn, addr)
            except socket.timeout:
                continue
        srv.close()

    def connect(self, host, port):
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.connect((host, port))
                self.add_connection(sock, (host, port))
                # Wait until disconnected
                while sock in self.connections and self.running:
                    time.sleep(1)
            except Exception as e:
                log(f"connect failed ({host}:{port}): {e}, retry in 3s")
                time.sleep(3)

def main():
    parser = argparse.ArgumentParser(description="Clipboard sync over TCP")
    parser.add_argument("--listen", action="store_true", help="Listen for connections")
    parser.add_argument("--connect", type=str, help="Connect to remote host")
    parser.add_argument("--port", type=int, default=PORT, help=f"Port (default {PORT})")
    args = parser.parse_args()

    if not args.listen and not args.connect:
        parser.error("Specify --listen, --connect, or both")

    log(f"backend: {BACKEND}")
    cs = ClipSync()

    def stop(*_):
        cs.running = False
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    # Clipboard watcher thread
    if BACKEND == "wayland":
        threading.Thread(target=cs.watch_wayland, daemon=True).start()
    else:
        threading.Thread(target=cs.poll_and_send, daemon=True).start()

    if args.listen and args.connect:
        threading.Thread(target=cs.listen, args=(args.port,), daemon=True).start()
        cs.connect(args.connect, args.port)
    elif args.listen:
        cs.listen(args.port)
    else:
        cs.connect(args.connect, args.port)

if __name__ == "__main__":
    main()
