"""
workspace.py — Shared workspace directory resolution for liveaudit tools.

The workspace is set via the LIVEAUDIT_WORKSPACE environment variable at the
start of each audit session. All tools read from this to stay in sync.

Structure:
    liveaudit_runs/<target>-<version>-<timestamp>/
    ├── source/      cloned repo
    ├── scripts/     PoC scripts
    ├── payloads/    generated payloads
    ├── results/     exploit results
    ├── logs/        container logs
    └── REPORT.md    findings
"""
import os
from datetime import datetime
from pathlib import Path

RUNS_ROOT = Path("liveaudit_runs")
ENV_VAR = "LIVEAUDIT_WORKSPACE"


def get_workspace() -> Path:
    """Return the active workspace directory, reading from LIVEAUDIT_WORKSPACE env var."""
    ws = os.environ.get(ENV_VAR)
    if ws:
        return Path(ws)
    # Fallback: most recently created run directory
    if RUNS_ROOT.exists():
        runs = sorted(RUNS_ROOT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        if runs:
            return runs[0]
    return RUNS_ROOT / "default"


def create_workspace(target: str, version: str) -> Path:
    """Create a new workspace directory for a target and return its path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{target}-{version}-{timestamp}"
    ws = RUNS_ROOT / name
    for subdir in ("source", "scripts", "payloads", "results", "logs"):
        (ws / subdir).mkdir(parents=True, exist_ok=True)
    return ws
