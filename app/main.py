from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


VIDEO_DIR = Path(os.environ.get("VIDEO_DIR", "videos")).resolve()
PLAYER = os.environ.get("PLAYER", "mpv")


class State(str, Enum):
 IDLE = "idle"
 PLAYING = "playing"
 ERROR = "error"


@dataclass
class Playback:
 state: State = State.IDLE
 scenario: Optional[str] = None
 started_at: Optional[float] = None
 pid: Optional[int] = None
 last_error: Optional[str] = None


class PlayRequest(BaseModel):
 scenario: str = Field(..., description="Filename inside VIDEO_DIR (e.g., demo.mp4)")
 loop: bool = Field(False, description="Loop the video")
 force: bool = Field(False, description="Stop current playback first if playing")


class StopResponse(BaseModel):
 stopped: bool
 state: State


class StatusResponse(BaseModel):
 state: State
 scenario: Optional[str]
 pid: Optional[int]
 started_at: Optional[float]
 last_error: Optional[str]


_lock = threading.RLock()
_playback = Playback()
_proc: Optional[subprocess.Popen] = None


def _scenario_path(name: str) -> Path:
 p = (VIDEO_DIR / name).resolve()
 if not str(p).startswith(str(VIDEO_DIR) + os.sep):
 raise ValueError("Invalid scenario path")
 return p


def _build_cmd(video_path: Path, loop: bool) -> list[str]:
 if PLAYER.lower() == "mpv":
 cmd = [
 "mpv",
 "--fs",
 "--no-border",
 "--keep-open=no",
 "--force-window=yes",
 "--no-osc",
 "--no-input-default-bindings",
 "--input-vo-keyboard=no",
 "--quiet",
 ]
 if loop:
 cmd.append("--loop=inf")
 cmd.append(str(video_path))
 return cmd

 raise RuntimeError(f"Unsupported PLAYER='{PLAYER}'. Set PLAYER=mpv.")


def _set_error(msg: str) -> None:
 global _proc
 _playback.state = State.ERROR
 _playback.last_error = msg
 _playback.pid = None
 _playback.started_at = None
 _playback.scenario = None
 _proc = None


def _set_idle() -> None:
 global _proc
 _playback.state = State.IDLE
 _playback.pid = None
 _playback.started_at = None
 _playback.scenario = None
 _playback.last_error = None
 _proc = None


def _watch_process(local_proc: subprocess.Popen, scenario: str) -> None:
 rc = local_proc.wait()
 with _lock:
 if _proc is None or _proc.pid != local_proc.pid:
 return
 if rc == 0:
 _set_idle()
 else:
 _set_error(f"Player exited with code {rc} (scenario={scenario})")


def _stop_locked() -> bool:
 global _proc
 if _proc is None:
 _set_idle()
 return False

 try:
 if _proc.poll() is None:
 if os.name == "nt":
 _proc.terminate()
 else:
 _proc.send_signal(signal.SIGTERM)
 try:
 _proc.wait(timeout=2.0)
 except subprocess.TimeoutExpired:
 if os.name == "nt":
 _proc.kill()
 else:
 _proc.send_signal(signal.SIGKILL)
 _proc.wait(timeout=2.0)
 finally:
 _set_idle()
 return True


def _start_locked(scenario: str, loop: bool) -> None:
 global _proc
 video_path = _scenario_path(scenario)
 if not video_path.exists() or not video_path.is_file():
 raise FileNotFoundError(f"Scenario not found: {scenario}")

 cmd = _build_cmd(video_path, loop)

 try:
 local_proc = subprocess.Popen(
 cmd,
 stdin=subprocess.DEVNULL,
 stdout=subprocess.DEVNULL,
 stderr=subprocess.DEVNULL,
 start_new_session=(os.name != "nt"),
 )
 except Exception as e:
 raise RuntimeError(f"Failed to start player: {e}") from e

 _proc = local_proc
 _playback.state = State.PLAYING
 _playback.scenario = scenario
 _playback.started_at = time.time()
 _playback.pid = local_proc.pid
 _playback.last_error = None

 t = threading.Thread(target=_watch_process, args=(local_proc, scenario), daemon=True)
 t.start()


app = FastAPI(title=" Video Playback Control PoC", version="0.1.0")


@app.get("/health")
def health() -> dict:
 return {"ok": True}


@app.get("/scenarios")
def scenarios() -> dict:
 VIDEO_DIR.mkdir(parents=True, exist_ok=True)
 exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
 files = sorted([p.name for p in VIDEO_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts])
 return {"video_dir": str(VIDEO_DIR), "scenarios": files}


@app.get("/status", response_model=StatusResponse)
def status() -> StatusResponse:
 with _lock:
 if _proc is not None and _proc.poll() is not None and _playback.state == State.PLAYING:
 _set_error(f"Player exited unexpectedly (code={_proc.returncode})")
 return StatusResponse(
 state=_playback.state,
 scenario=_playback.scenario,
 pid=_playback.pid,
 started_at=_playback.started_at,
 last_error=_playback.last_error,
 )


@app.post("/stop", response_model=StopResponse)
def stop() -> StopResponse:
 with _lock:
 stopped = _stop_locked()
 return StopResponse(stopped=stopped, state=_playback.state)


@app.post("/play", response_model=StatusResponse)
def play(req: PlayRequest) -> StatusResponse:
 with _lock:
 if _playback.state == State.PLAYING:
 if not req.force:
 raise HTTPException(status_code=409, detail="Already playing. Use force=true to interrupt.")
 _stop_locked()

 try:
 _start_locked(req.scenario, req.loop)
 except FileNotFoundError as e:
 _set_error(str(e))
 raise HTTPException(status_code=404, detail=str(e)) from e
 except Exception as e:
 _set_error(str(e))
 raise HTTPException(status_code=500, detail=str(e)) from e

 return StatusResponse(
 state=_playback.state,
 scenario=_playback.scenario,
 pid=_playback.pid,
 started_at=_playback.started_at,
 last_error=_playback.last_error,
 )
