from flask import jsonify, request
from flask_login import current_user

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.lib.hosts import extract_docker_error, find_on_host
from app.modules.main.container.helpers import is_self_container, parse_log_tail
from app.modules.main.helpers import execute_resource_action, prune_across_hosts, resolve_target_host
from app.modules.user.models import Permissions

from . import api


_MAX_BULK_ITEMS = 100
_BULK_ACTIONS = {
    'start': (Permissions.CONTAINER_START, 'start_container', False),
    'stop': (Permissions.CONTAINER_STOP, 'stop_container', True),
    'restart': (Permissions.CONTAINER_RESTART, 'restart_container', True),
    'delete': (Permissions.CONTAINER_DELETE, 'delete_container', True),
}


def _parse_port_bindings(raw_ports: str) -> tuple[dict, str | None]:
    if not raw_ports or not raw_ports.strip():
        return {}, None
    bindings = {}
    for entry in raw_ports.split(','):
        entry = entry.strip()
        if not entry:
            continue
        if ':' not in entry:
            return {}, f"Invalid port mapping '{entry}' (use host:container)."
        host_port, container_part = entry.split(':', 1)
        proto = 'tcp'
        if '/' in container_part:
            container_port, proto = container_part.split('/', 1)
            proto = proto.lower()
            if proto not in ('tcp', 'udp'):
                return {}, f"Invalid protocol '{proto}'."
        else:
            container_port = container_part
        try:
            hp = int(host_port.strip())
            cp = int(container_port.strip())
        except ValueError:
            return {}, f"Invalid port number in '{entry}'."
        if not (1 <= hp <= 65535 and 1 <= cp <= 65535):
            return {}, f"Port out of range in '{entry}'."
        bindings[f'{cp}/{proto}'] = [{'HostPort': str(hp)}]
    return bindings, None


def _parse_env_list(raw_env: str) -> list[str]:
    if not raw_env or not raw_env.strip():
        return []
    return [line.strip() for line in raw_env.replace(',', '\n').splitlines() if line.strip() and '=' in line]


@api.route('/networks', methods=['GET'])
@permission(Permissions.CONTAINER_START)
def list_networks():
    host = resolve_target_host(request.args.get('host_id'))
    if not host:
        return jsonify({'networks': []}), 200
    response, status_code = docker.get_networks(host=host)
    if status_code not in range(200, 300) or not hasattr(response, 'json'):
        return jsonify({'networks': []}), 200
    raw = response.json() or []
    networks = sorted(
        [{'name': n.get('Name', ''), 'driver': n.get('Driver', '')} for n in raw if n.get('Name')],
        key=lambda item: item['name'].lower(),
    )
    return jsonify({'networks': networks}), 200


@api.route('/create', methods=['POST'])
@permission(Permissions.CONTAINER_START)
def create():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    image = str(data.get('image') or '').strip()
    name = str(data.get('name') or '').strip() or None
    restart_policy = str(data.get('restart_policy') or 'no').strip()
    network = str(data.get('network') or '').strip() or None
    should_start = bool(data.get('start', True))

    if not image:
        return jsonify({'message': 'Image is required.'}), 400

    port_bindings, port_err = _parse_port_bindings(str(data.get('ports') or ''))
    if port_err:
        return jsonify({'message': port_err}), 400

    env_list = _parse_env_list(str(data.get('env') or ''))
    host = resolve_target_host(data.get('host_id'))
    if not host:
        return jsonify({'message': 'Docker host not found.'}), 404

    response, status_code = docker.create_container(
        image=image,
        name=name,
        port_bindings=port_bindings,
        env=env_list,
        restart_policy=restart_policy,
        network=network,
        host=host,
    )
    if status_code not in range(200, 300):
        return jsonify({'message': extract_docker_error(response, 'Failed to create container.')}), status_code

    cid = response.json().get('Id', '') if hasattr(response, 'json') else ''
    if should_start and cid:
        start_resp, start_code = docker.start_container(cid, host=host)
        if start_code not in range(200, 300):
            return jsonify({
                'message': f"Container created but failed to start: {extract_docker_error(start_resp)}",
                'id': cid,
            }), start_code

    label = name or cid[:12] or image
    action_word = 'started' if should_start else 'created'
    return jsonify({'message': f"Container '{label}' {action_word} on {host.name}.", 'id': cid}), 201


def _block_self_response():
    return jsonify({'message': 'Cannot perform this action on Containery itself.'}), 403


@api.route('/<id>/restart', methods=['POST'])
@permission(Permissions.CONTAINER_RESTART)
def restart(id):
    if is_self_container(id):
        return _block_self_response()
    return execute_resource_action(docker.inspect_container, docker.restart_container, id, 'Container', 'restarted')


@api.route('/<id>/start', methods=['POST'])
@permission(Permissions.CONTAINER_START)
def start(id):
    return execute_resource_action(docker.inspect_container, docker.start_container, id, 'Container', 'started')


@api.route('/<id>/stop', methods=['POST'])
@permission(Permissions.CONTAINER_STOP)
def stop(id):
    if is_self_container(id):
        return _block_self_response()
    return execute_resource_action(docker.inspect_container, docker.stop_container, id, 'Container', 'stopped')


@api.route('/<id>/delete', methods=['DELETE'])
@permission(Permissions.CONTAINER_DELETE)
def delete(id):
    if is_self_container(id):
        return _block_self_response()
    return execute_resource_action(docker.inspect_container, docker.delete_container, id, 'Container', 'deleted')


@api.route('/bulk', methods=['POST'])
def bulk():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    action = str(data.get('action') or '').strip().lower()
    ids = data.get('ids')
    if action not in _BULK_ACTIONS:
        return jsonify({'message': 'Unsupported bulk action.'}), 400
    if not isinstance(ids, list) or not ids or len(ids) > _MAX_BULK_ITEMS:
        return jsonify({'message': f'Provide between 1 and {_MAX_BULK_ITEMS} container IDs.'}), 400

    required_perm, method_name, block_self = _BULK_ACTIONS[action]
    action_fn = getattr(docker, method_name)
    if not current_user.is_authenticated or not current_user.has_permission(required_perm):
        return jsonify({'message': 'You do not have the necessary permission.'}), 403

    succeeded = 0
    failed = 0
    for cid in ids:
        if not isinstance(cid, str) or not cid.strip():
            failed += 1
            continue
        if block_self and is_self_container(cid):
            failed += 1
            continue
        host, _ = find_on_host(docker.inspect_container, cid)
        if host is None:
            failed += 1
            continue
        _, status_code = action_fn(cid, host=host)
        if status_code in range(200, 300):
            succeeded += 1
        else:
            failed += 1

    msg = f'{action.capitalize()} completed: {succeeded} succeeded'
    if failed:
        msg += f', {failed} failed/skipped'
    return jsonify({'message': msg, 'succeeded': succeeded, 'failed': failed}), 200


@api.route('/<id>/inspect', methods=['GET'])
@permission(Permissions.CONTAINER_INFO)
def inspect(id):
    host, response = find_on_host(docker.inspect_container, id)
    if host is None or response is None:
        return jsonify({'message': 'Container not found.'}), 404
    return jsonify(response.json()), 200


@api.route('/<id>/logs', methods=['GET'])
@permission(Permissions.CONTAINER_INFO)
def logs(id):
    tail = parse_log_tail(request.args.get('tail', '100'))
    stream = request.args.get('stream', 'all')
    if stream not in ('all', 'stdout', 'stderr'):
        stream = 'all'

    host, _ = find_on_host(docker.inspect_container, id)
    if host is None:
        return jsonify({'message': 'Container not found.'}), 404

    response, status_code = docker.get_logs(
        id,
        stdout=stream in ('all', 'stdout'),
        stderr=stream in ('all', 'stderr'),
        tail=tail,
        host=host,
    )
    if status_code not in range(200, 300):
        return jsonify({'message': extract_docker_error(response)}), status_code
    if not isinstance(response, list):
        return jsonify({'message': extract_docker_error(response)}), 500

    log_text = ''.join(log['message'] for log in response)
    return jsonify({'logs': log_text, 'tail': tail, 'stream': stream}), 200


@api.route('/prune', methods=['POST'])
@permission(Permissions.CONTAINER_DELETE)
def prune():
    def summarize(results):
        deleted = sum(len(r.get('ContainersDeleted') or []) for r in results)
        reclaimed = sum(r.get('SpaceReclaimed', 0) for r in results)
        if deleted == 0:
            return 'Nothing to prune'
        return f'Deleted {deleted} containers, reclaimed {bytes_to_human_readable(reclaimed)}'

    return prune_across_hosts(docker.prune_containers, summarize, host_ids_raw=request.args.get('docker_host', ''))
