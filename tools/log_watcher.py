"""
log_watcher.py — Monitor and fetch logs from the target Docker container.

Usage:
    from tools.log_watcher import log_watcher
    log_watcher(action='check_status')
    log_watcher(action='get_recent', lines=200, output_file='auto')
"""
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import docker
from docker.errors import NotFound

from .workspace import get_workspace

logger = logging.getLogger(__name__)

TARGET_CONTAINER_NAME = "liveaudit-target-instance"


def _get_client():
    return docker.from_env()


def _get_recent_logs(lines: int, output_file: str | None = None) -> dict[str, Any]:
    client = _get_client()
    try:
        container = client.containers.get(TARGET_CONTAINER_NAME)
        logs = container.logs(tail=lines).decode("utf-8", errors="replace")

        saved_to = None
        if output_file:
            log_dir = get_workspace() / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            if output_file == "auto":
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = f"session_{timestamp}.log"
            filepath = log_dir / output_file
            with open(filepath, "w") as f:
                f.write(f"# Logs captured at {datetime.now().isoformat()}\n")
                f.write(f"# Container: {TARGET_CONTAINER_NAME}\n")
                f.write(f"# Lines: {lines}\n")
                f.write("#" + "=" * 60 + "\n\n")
                f.write(logs)
            saved_to = str(filepath)

        return {
            "success": True,
            "logs": logs,
            "container_status": container.status,
            "saved_to": saved_to,
        }
    except NotFound:
        return {"success": False, "message": "Target container not found."}
    except Exception as e:
        return {"success": False, "message": str(e)}


def _check_status() -> dict[str, Any]:
    client = _get_client()
    try:
        container = client.containers.get(TARGET_CONTAINER_NAME)
        container.reload()
        exit_code = None
        if container.status == "exited":
            exit_code = container.attrs.get("State", {}).get("ExitCode")
        return {
            "success": True,
            "status": container.status,
            "exit_code": exit_code,
            "is_running": container.status == "running",
            "crashed": exit_code is not None and exit_code != 0,
        }
    except NotFound:
        return {"success": False, "message": "Target container not found."}


def log_watcher(
    action: str,
    lines: int = 50,
    output_file: str | None = None,
) -> dict[str, Any]:
    """
    Monitor and analyze target logs.

    Args:
        action: "get_recent" or "check_status"
        lines: Number of log lines to fetch (default 50)
        output_file: Save logs to file. Use "auto" for timestamped filename,
                     or provide a custom name (saved to logs/ directory)
    """
    try:
        if action == "get_recent":
            return _get_recent_logs(lines, output_file)
        elif action == "check_status":
            return _check_status()
        else:
            return {"success": False, "message": f"Unknown action: {action}"}
    except Exception as e:
        logger.exception("Log watcher failed")
        return {"success": False, "message": str(e)}
