"""
target_control.py — Deploy and manage target Docker containers.

Usage:
    from tools.target_control import target_control
    target_control(target="mongodb", version="8.2.2", operation="start")
    target_control(operation="stop")
    target_control(operation="restart")
    target_control(operation="logs")
    target_control(target="list")
"""
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

import docker
from docker.errors import DockerException, BuildError, APIError

logger = logging.getLogger(__name__)

TARGET_CONTAINER_NAME = "liveaudit-target-instance"
DEFAULT_IMAGE_TAG = "liveaudit-target:latest"

KNOWN_TARGETS = {
    "mongodb": {
        "image": "mongo",
        "default_port": "27017:27017",
        "description": "MongoDB document database",
    },
    "mysql": {
        "image": "mysql",
        "default_port": "3306:3306",
        "env": {"MYSQL_ROOT_PASSWORD": "liveaudit"},
        "description": "MySQL relational database",
    },
    "postgres": {
        "image": "postgres",
        "default_port": "5432:5432",
        "env": {"POSTGRES_PASSWORD": "liveaudit"},
        "description": "PostgreSQL relational database",
    },
    "redis": {
        "image": "redis",
        "default_port": "6379:6379",
        "description": "Redis in-memory data store",
    },
    "nginx": {
        "image": "nginx",
        "default_port": "80:80",
        "description": "Nginx web server",
    },
    "httpd": {
        "image": "httpd",
        "default_port": "80:80",
        "description": "Apache HTTP server",
    },
    "elasticsearch": {
        "image": "elasticsearch",
        "default_port": "9200:9200",
        "env": {"discovery.type": "single-node"},
        "description": "Elasticsearch search engine",
    },
}


def _get_docker_client():
    try:
        return docker.from_env()
    except DockerException as e:
        raise RuntimeError("Docker daemon not reachable") from e


def _build_target(repo_url: str, image_tag: str) -> dict[str, Any]:
    client = _get_docker_client()
    with tempfile.TemporaryDirectory() as temp_dir:
        ret = os.system(f"git clone --depth 1 {repo_url} {temp_dir}")
        if ret != 0:
            return {"success": False, "message": f"Failed to clone repository: {repo_url}"}
        repo_path = Path(temp_dir)
        subdirs = [x for x in repo_path.iterdir() if x.is_dir() and x.name != ".git"]
        build_path = subdirs[0] if subdirs else repo_path
        if not (build_path / "Dockerfile").exists():
            return {"success": False, "message": "No Dockerfile found in the repository root."}
        try:
            image, _ = client.images.build(path=str(build_path), tag=image_tag, rm=True)
            return {"success": True, "message": f"Built image: {image_tag}", "image_id": image.id}
        except (BuildError, APIError) as e:
            return {"success": False, "message": f"Docker build failed: {e}"}


def _start_target(image_tag: str, ports: str | None) -> dict[str, Any]:
    client = _get_docker_client()
    try:
        client.containers.get(TARGET_CONTAINER_NAME).remove(force=True)
    except docker.errors.NotFound:
        pass
    port_bindings = {}
    if ports:
        try:
            host_port, container_port = ports.split(":")
            port_bindings[f"{container_port}/tcp"] = int(host_port)
        except ValueError:
            return {"success": False, "message": "Invalid port format. Use 'host:container'"}
    try:
        container = client.containers.run(
            image_tag,
            name=TARGET_CONTAINER_NAME,
            ports=port_bindings,
            detach=True,
            restart_policy={"Name": "on-failure", "MaximumRetryCount": 5},
        )
        return {"success": True, "message": f"Started {TARGET_CONTAINER_NAME} ({container.short_id})"}
    except DockerException as e:
        return {"success": False, "message": f"Failed to start container: {e}"}


def _stop_target() -> dict[str, Any]:
    client = _get_docker_client()
    try:
        container = client.containers.get(TARGET_CONTAINER_NAME)
        container.stop()
        container.remove()
        return {"success": True, "message": "Target stopped and removed."}
    except docker.errors.NotFound:
        return {"success": False, "message": "Target container is not running."}
    except Exception as e:
        return {"success": False, "message": f"Error stopping target: {e}"}


def _restart_target() -> dict[str, Any]:
    client = _get_docker_client()
    try:
        client.containers.get(TARGET_CONTAINER_NAME).restart()
        return {"success": True, "message": "Target restarted successfully."}
    except docker.errors.NotFound:
        return {"success": False, "message": "Target container not found."}
    except Exception as e:
        return {"success": False, "message": f"Error restarting target: {e}"}


def _get_logs(lines: int = 100) -> dict[str, Any]:
    client = _get_docker_client()
    try:
        container = client.containers.get(TARGET_CONTAINER_NAME)
        logs = container.logs(tail=lines).decode("utf-8", errors="replace")
        return {"success": True, "logs": logs}
    except docker.errors.NotFound:
        return {"success": False, "message": "Target container not found."}
    except Exception as e:
        return {"success": False, "message": f"Error fetching logs: {e}"}


def _deploy_known_target(target: str, version: str, ports: str | None = None) -> dict[str, Any]:
    target_lower = target.lower()
    if target_lower not in KNOWN_TARGETS:
        available = ", ".join(KNOWN_TARGETS.keys())
        return {"success": False, "message": f"Unknown target: {target}. Available: {available}"}
    config = KNOWN_TARGETS[target_lower]
    image_name = config["image"]
    tag = "latest" if version.lower() == "latest" else version
    image_tag = f"{image_name}:{tag}"
    client = _get_docker_client()
    try:
        client.images.pull(image_name, tag=tag)
    except APIError as e:
        return {"success": False, "message": f"Failed to pull {image_tag}: {e}"}
    try:
        client.containers.get(TARGET_CONTAINER_NAME).stop()
        client.containers.get(TARGET_CONTAINER_NAME).remove()
    except docker.errors.NotFound:
        pass
    except Exception:
        pass
    port_str = ports or config.get("default_port")
    port_bindings = {}
    if port_str:
        try:
            host_port, container_port = port_str.split(":")
            port_bindings[f"{container_port}/tcp"] = int(host_port)
        except ValueError:
            return {"success": False, "message": "Invalid port format. Use 'host:container'"}
    try:
        container = client.containers.run(
            image_tag,
            name=TARGET_CONTAINER_NAME,
            ports=port_bindings,
            environment=config.get("env", {}),
            detach=True,
            restart_policy={"Name": "on-failure", "MaximumRetryCount": 5},
        )
        return {
            "success": True,
            "message": f"Started {target} ({image_tag}) as {TARGET_CONTAINER_NAME}",
            "container_id": container.id,
            "container_short_id": container.short_id,
            "ports": port_str,
            "target": target,
            "version": version,
        }
    except DockerException as e:
        return {"success": False, "message": f"Failed to start container: {e}"}


def _list_targets() -> dict[str, Any]:
    targets = [
        {"name": name, "image": cfg["image"], "default_port": cfg.get("default_port"), "description": cfg.get("description", "")}
        for name, cfg in KNOWN_TARGETS.items()
    ]
    return {"success": True, "targets": targets}


def target_control(
    action: str | None = None,
    repo_url: str | None = None,
    image_tag: str | None = None,
    ports: str | None = None,
    target: str | None = None,
    version: str | None = None,
    operation: str | None = None,
) -> dict[str, Any]:
    """
    Control the target application container.

    New mode (preferred):
        target_control(target="mongodb", version="8.2.2", operation="start")
        target_control(operation="stop")
        target_control(operation="restart")
        target_control(operation="logs")
        target_control(target="list")

    Legacy mode:
        target_control(action="build", repo_url="...", image_tag="...")
        target_control(action="start", image_tag="...", ports="8080:80")
        target_control(action="stop")
    """
    if target is not None or operation is not None:
        op = operation or "start"
        if target and target.lower() == "list":
            return _list_targets()
        if op == "stop":
            return _stop_target()
        elif op == "restart":
            return _restart_target()
        elif op == "logs":
            return _get_logs()
        elif op == "start":
            if not target:
                return {"success": False, "message": "target (-t) is required for start operation"}
            return _deploy_known_target(target, version or "latest", ports)
        else:
            return {"success": False, "message": f"Unknown operation: {op}. Use: start, stop, restart, logs"}

    if action is None:
        return {"success": False, "message": "Either 'action' or 'target'/'operation' parameters required"}

    tag = image_tag or DEFAULT_IMAGE_TAG
    if action == "build":
        if not repo_url:
            return {"success": False, "message": "repo_url is required for build action"}
        return _build_target(repo_url, tag)
    elif action == "start":
        return _start_target(tag, ports)
    elif action == "stop":
        return _stop_target()
    elif action == "restart":
        return _restart_target()
    elif action == "logs":
        return _get_logs()
    else:
        return {"success": False, "message": f"Unknown action: {action}"}
