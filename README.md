# Vision – Video Playback Control PoC

Small PoC service that lets automated tests trigger local video playback on a machine connected to a screen placed under the camera.

## Design (short)
- **HTTP API** (FastAPI) exposes:
 - `POST /play` – start playing a scenario video
 - `POST /stop` – stop playback
 - `GET /status` – current state (`idle|playing|error`), current video, pid
 - `GET /scenarios` – list available videos in `./videos`
 - `GET /health` – liveness
- **Playback backend**: spawns a local player process (`mpv` by default) in fullscreen mode.
- **State machine**: single active playback at a time; repeated `/play` while playing:
 - by default returns **409** unless `force=true` to stop current and start new
- **Repeatability**: player is launched with deterministic options (no UI, fixed fullscreen, no loop unless requested).
- **Assumptions**:
 - Machine has `mpv` installed (recommended). VLC can be wired similarly.
 - Videos are pre-recorded files accessible on disk.

## Quick start

### 1) Install dependencies
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2) Install player (recommended)
- Ubuntu/Debian:
```bash
sudo apt-get update && sudo apt-get install -y mpv
```
- macOS (Homebrew):
```bash
brew install mpv
```

### 3) Put videos
Place `.mp4/.mov/.mkv` files in `./videos/`.

### 4) Run server
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 5) Example calls
List scenarios:
```bash
curl -s http://localhost:8000/scenarios | jq
```

Play:
```bash
curl -s -X POST http://localhost:8000/play \
 -H 'Content-Type: application/json' \
 -d '{"scenario":"example.mp4","loop":false,"force":false}'
```

Status:
```bash
curl -s http://localhost:8000/status | jq
```

Stop:
```bash
curl -s -X POST http://localhost:8000/stop | jq
```

## Notes / limitations
- This PoC uses an external player process; for production, consider:
 - stronger process supervision (systemd), retries, logging
 - stricter scenario registry/validation (hashes, versioned assets)
 - multi-display selection controls (`--screen`, X11/Wayland specifics)
 - metrics + structured logs for CI visibility

## What I'd improve with more time
- Add a small **scenario manifest** (JSON/YAML) including expected label, duration, metadata
- Add **webhook** callback on playback end
- Add **recording/verification hooks** (timestamps aligned with camera frames)
- Add CI smoke tests with a headless backend (mock player)
