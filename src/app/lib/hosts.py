from concurrent.futures import ThreadPoolExecutor, as_completed
import json

from app.modules.settings.models import DockerHost


_MAX_HOST_WORKERS = 8


def parse_host_ids(raw) -> list[int]:
    """Parse a comma-separated list of host IDs, ignoring invalid entries."""
    if not raw:
        return []
    ids = []
    for part in str(raw).split(','):
        part = part.strip()
        if not part:
            continue
        try:
            ids.append(int(part))
        except ValueError:
            continue
    return ids


def get_enabled_hosts(host_ids=None):
    hosts = DockerHost.query.filter_by(enabled=True).all()
    if host_ids:
        allowed = set(host_ids)
        return [h for h in hosts if h.id in allowed]
    return hosts


def extract_docker_error(response, default: str = 'Request failed') -> str:
    if response is None:
        return default
    text = response.text if hasattr(response, 'text') else str(response)
    if not text:
        return default
    try:
        data = json.loads(text)
        if isinstance(data, dict) and data.get('message'):
            return str(data['message'])
    except (ValueError, TypeError):
        pass
    return text


def fetch_from_hosts(fetch_fn, host_ids=None):
    """Run fetch_fn(host=host) across enabled hosts with bounded concurrency.

    Returns a list of (host, response, status_code) tuples for each host.
    """
    hosts = get_enabled_hosts(host_ids)
    if not hosts:
        return []

    results = []
    workers = min(_MAX_HOST_WORKERS, len(hosts))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(fetch_fn, host=host): host for host in hosts}
        for future in as_completed(futures):
            host = futures[future]
            try:
                response, status_code = future.result()
            except Exception:
                response, status_code = 'Host request failed', 500
            results.append((host, response, status_code))
    return results


def find_on_host(inspect_fn, resource_id):
    """Fan out inspect_fn(resource_id, host=host) across all enabled hosts.

    Returns (host, response) for the first host that responds with HTTP 200,
    or (None, None) if no host has the resource.
    """
    docker_hosts = get_enabled_hosts()
    if not docker_hosts:
        return None, None

    found_host = None
    found_response = None
    workers = min(_MAX_HOST_WORKERS, len(docker_hosts))

    executor = ThreadPoolExecutor(max_workers=workers)
    futures = {executor.submit(inspect_fn, resource_id, host=host): host for host in docker_hosts}
    try:
        for future in as_completed(futures):
            try:
                resp, code = future.result()
            except Exception:
                continue
            if code == 200:
                found_host = futures[future]
                found_response = resp
                break
    finally:
        executor.shutdown(wait=False)

    return found_host, found_response
