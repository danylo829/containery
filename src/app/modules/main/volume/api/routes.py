from flask import jsonify, request

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.lib.hosts import extract_docker_error
from app.modules.main.helpers import execute_bulk_delete, execute_resource_action, prune_across_hosts, resolve_target_host
from app.modules.user.models import Permissions

from . import api


@api.route('/create', methods=['POST'])
@permission(Permissions.VOLUME_DELETE)
def create():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    name = str(data.get('name') or '').strip()
    driver = str(data.get('driver') or 'local').strip()
    if not name:
        return jsonify({'message': 'Volume name is required.'}), 400

    host = resolve_target_host(data.get('host_id'))
    if not host:
        return jsonify({'message': 'Docker host not found.'}), 404

    response, status_code = docker.create_volume(name, driver=driver, host=host)
    if status_code in range(200, 300):
        return jsonify({'message': f"Created volume '{name}' on {host.name}."}), 201
    return jsonify({'message': extract_docker_error(response, 'Failed to create volume.')}), status_code


@api.route('/bulk', methods=['POST'])
@permission(Permissions.VOLUME_DELETE)
def bulk():
    return execute_bulk_delete(docker.inspect_volume, docker.delete_volume, 'Volume')


@api.route('/<id>/delete', methods=['DELETE'])
@permission(Permissions.VOLUME_DELETE)
def delete(id):
    return execute_resource_action(docker.inspect_volume, docker.delete_volume, id, 'Volume', 'deleted')


@api.route('/prune', methods=['POST'])
@permission(Permissions.VOLUME_DELETE)
def prune():
    def summarize(results):
        deleted = sum(len(r.get('VolumesDeleted') or []) for r in results)
        reclaimed = sum(r.get('SpaceReclaimed', 0) for r in results)
        if deleted == 0:
            return 'Nothing to prune'
        return f'Deleted {deleted} volumes, reclaimed {bytes_to_human_readable(reclaimed)}'

    return prune_across_hosts(docker.prune_volumes, summarize, host_ids_raw=request.args.get('docker_host', ''))
