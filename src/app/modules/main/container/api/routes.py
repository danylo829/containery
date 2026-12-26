from flask import jsonify, request

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.modules.main.container.helpers import is_self_container
from app.modules.main.helpers import execute_resource_action, prune_across_hosts
from app.modules.user.models import Permissions

from . import api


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
