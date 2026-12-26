from functools import lru_cache
import os
import socket

from app.core.extensions import docker
from app.lib.common import format_docker_timestamp, is_sensitive_env_key
from app.lib.hosts import find_on_host


_MAX_LOG_TAIL = 10000


def parse_log_tail(raw) -> str:
    if raw == 'all':
        return 'all'
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return '100'
    if value < 0:
        return '100'
    return str(min(value, _MAX_LOG_TAIL))


def _find_container(container_id):
    return find_on_host(docker.inspect_container, container_id)


def _format_container_details(details: dict) -> dict:
    config = details.get("Config") or {}
    state = details.get("State") or {}
    host_config = details.get("HostConfig") or {}
    restart_policy = host_config.get("RestartPolicy") or {}
    network_settings = details.get("NetworkSettings") or {}
    networks = network_settings.get("Networks") or {}
    mounts = details.get("Mounts") or []

    general_info = {
        "id": details.get("Id", ""),
        "name": (details.get("Name") or "").strip("/"),
        "status": state.get("Status", "unknown"),
        "created_at": format_docker_timestamp(details.get("Created")),
        "restart_policy": restart_policy.get("Name", ""),
    }
    image = {
        "id": details.get("Image", ""),
        "name": config.get("Image", ""),
    }
    return {
        'general_info': general_info,
        'image': image,
        'env_vars': config.get("Env") or [],
        'labels': config.get("Labels") or {},
        'volumes': [
            {
                'host_path': mount.get('Source', ''),
                'container_path': mount.get('Destination', ''),
            }
            for mount in mounts
        ],
        'network_info': [
            {
                'id': net_data.get('NetworkID', ''),
                'network_name': net_name,
                'self_ip': net_data.get('IPAddress', ''),
                'exposed_ports': network_settings.get('Ports') or {},
            }
            for net_name, net_data in networks.items()
        ],
    }


def container_info(container_id):
    host, response = _find_container(container_id)
    if host is None or response is None:
        return "Container not found", 404
    return _format_container_details(response.json()), 200


def container_name(container_id):
    response, status_code = container_info(container_id)
    if status_code in range(200, 300) and isinstance(response, dict):
        info = response.get('general_info')
        if isinstance(info, dict):
            return info.get('name', "Unknown Container")
    return "Unknown Container"


def get_container_host(container_id):
    host, _ = _find_container(container_id)
    return host


@lru_cache(maxsize=1)
def _local_self_identifiers() -> frozenset[str]:
    self_ids = {'containery'}

    try:
        hn = socket.gethostname().strip().lower()
        if hn:
            self_ids.add(hn)
    except OSError:
        pass

    env_hn = os.getenv('HOSTNAME', '').strip().lower()
    if env_hn:
        self_ids.add(env_hn)

    try:
        if os.path.exists('/etc/hostname'):
            with open('/etc/hostname', 'r', encoding='utf-8') as f:
                h = f.read().strip().lower()
                if h:
                    self_ids.add(h)
    except OSError:
        pass

    try:
        if os.path.exists('/proc/self/mountinfo'):
            with open('/proc/self/mountinfo', 'r', encoding='utf-8') as f:
                for line in f:
                    if '/docker/containers/' in line:
                        c_full = line.split('/docker/containers/', 1)[1].split('/', 1)[0].strip().lower()
                        if c_full:
                            self_ids.add(c_full)
    except OSError:
        pass

    return frozenset(self_ids)


def is_self_container(container_id) -> bool:
    """Check in O(1) whether container_id refers to this Containery container."""
    if not container_id:
        return False

    cid_str = str(container_id).strip().lower().lstrip('/')
    if not cid_str:
        return False

    self_ids = _local_self_identifiers()
    if cid_str in self_ids:
        return True

    if len(cid_str) < 12:
        return False

    return any(
        len(sid) >= 12 and (cid_str.startswith(sid) or sid.startswith(cid_str))
        for sid in self_ids
    )
