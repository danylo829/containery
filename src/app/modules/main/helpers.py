from flask import jsonify, request

from app.lib.hosts import extract_docker_error, fetch_from_hosts, find_on_host, parse_host_ids
from app.modules.settings.models import DockerHost


_MAX_BULK_ITEMS = 100


def execute_bulk_delete(inspect_fn, delete_fn, resource_label: str):
    """Bulk delete resources across enabled hosts from JSON {'ids': [...]}."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    ids = data.get('ids')
    if not isinstance(ids, list) or not ids or len(ids) > _MAX_BULK_ITEMS:
        return jsonify({'message': f'Provide between 1 and {_MAX_BULK_ITEMS} {resource_label.lower()} IDs.'}), 400

    succeeded = 0
    failed = 0
    for rid in ids:
        if not isinstance(rid, str) or not rid.strip():
            failed += 1
            continue
        host, _ = find_on_host(inspect_fn, rid)
        if host is None:
            failed += 1
            continue
        _, status_code = delete_fn(rid, host=host)
        if status_code in range(200, 300):
            succeeded += 1
        else:
            failed += 1

    msg = f'Delete completed: {succeeded} succeeded'
    if failed:
        msg += f', {failed} failed/skipped'
    return jsonify({'message': msg, 'succeeded': succeeded, 'failed': failed}), 200


def resolve_target_host(host_id=None):
    """Return an enabled DockerHost matching host_id, or the first enabled host."""
    if host_id is not None and str(host_id).strip() != '':
        try:
            hid = int(host_id)
        except (TypeError, ValueError):
            return None
        return DockerHost.query.filter_by(id=hid, enabled=True).first()
    return DockerHost.query.filter_by(enabled=True).first()


def fetch_host_resources(fetch_fn, extract_items_fn, host_ids_raw=None):
    """Fetch list resources across enabled hosts and collect items plus healthy hosts."""
    selected_ids = parse_host_ids(host_ids_raw)
    items = []
    successful_hosts = []

    for host, response, status_code in fetch_from_hosts(fetch_fn, host_ids=selected_ids or None):
        if status_code not in range(200, 300):
            continue
        data = extract_items_fn(response) or []
        for entry in data:
            if isinstance(entry, dict):
                entry['Host'] = host.id
        items.extend(data)
        successful_hosts.append(host)

    return items, successful_hosts, selected_ids


def execute_resource_action(inspect_fn, action_fn, resource_id, resource_label, action_label):
    """Find a resource across hosts, invoke action_fn, and return a JSON response."""
    host, _ = find_on_host(inspect_fn, resource_id)
    if host is None:
        return jsonify({'message': f'{resource_label} not found.'}), 404

    response, status_code = action_fn(resource_id, host=host)
    if status_code in range(200, 300):
        return jsonify({'message': f'{resource_label} {action_label} successfully.'}), 200

    return jsonify({'message': extract_docker_error(response, f'Failed to {action_label} {resource_label.lower()}.')}), status_code


def prune_across_hosts(prune_fn, summarize_fn, host_ids_raw=None):
    """Run prune_fn across enabled hosts (optionally filtered by host IDs) and return JSON."""
    selected_ids = parse_host_ids(host_ids_raw)
    results = []
    for _, response, status_code in fetch_from_hosts(prune_fn, host_ids=selected_ids or None):
        if status_code in range(200, 300) and hasattr(response, 'json'):
            results.append(response.json() or {})

    return jsonify({'message': summarize_fn(results)}), 200
