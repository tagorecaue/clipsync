# ClipSync

Lightweight clipboard sync between Linux machines over TCP. Created as a workaround for Input Leap's broken clipboard on GNOME Wayland (portal RemoteDesktop doesn't propagate clipboard to the system).

## How it works

- Two modes: **server** (`--listen`) and **client** (`--connect`)
- Both sides poll the local clipboard every 0.5s
- When a change is detected, it's sent to the peer via a TCP socket (port 24801)
- Auto-detects Wayland (`wl-copy`/`wl-paste`) or X11 (`xclip`)
- Auto-reconnects if connection drops (every 3s)
- Systemd user service starts on login

## Requirements

- Python 3.6+
- Wayland: `wl-clipboard` (`apt install wl-clipboard`)
- X11: `xclip` (`apt install xclip`)

## Install

```bash
chmod +x install.sh
./install.sh
```

Or manually:

```bash
# Copy script
cp clipsync.py ~/.local/bin/clipsync.py
chmod +x ~/.local/bin/clipsync.py

# Server machine (the one others connect to):
cp clipsync-server.service ~/.config/systemd/user/clipsync.service
systemctl --user daemon-reload
systemctl --user enable --now clipsync.service

# Client machine (edit the IP first):
cp clipsync-client.service ~/.config/systemd/user/clipsync.service
systemctl --user daemon-reload
systemctl --user enable --now clipsync.service
```

## Usage

```bash
# Server: listen for connections
clipsync.py --listen

# Client: connect to server
clipsync.py --connect 192.168.68.78

# Both (listen + connect to a peer)
clipsync.py --listen --connect 192.168.68.78

# Custom port
clipsync.py --listen --port 9999
```

## Service management

```bash
systemctl --user status clipsync
systemctl --user restart clipsync
journalctl --user -u clipsync -f    # follow logs
```

## Security

- Traffic is **plain text TCP** on the local network — no encryption, no authentication
- Anyone on the same network can intercept clipboard data or connect to the server
- Suitable for trusted home/office networks
- Do NOT expose port 24801 to the internet
- Future improvement: add TLS encryption

## Architecture

```
Machine A (X11, server)         Machine B (Wayland, client)
┌─────────────────────┐         ┌─────────────────────┐
│ clipsync --listen    │◄──TCP──►│ clipsync --connect   │
│ polls xclip every .5s│  24801  │ polls wl-paste every.5s│
│ sets xclip on recv   │         │ sets wl-copy on recv │
└─────────────────────┘         └─────────────────────┘
```

## License

MIT
