from flask import jsonify

from app.lib.hosts import extract_docker_error, fetch_from_hosts, find_on_host, parse_host_ids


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
