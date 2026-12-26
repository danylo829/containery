from flask import request

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.modules.main.helpers import execute_resource_action, prune_across_hosts
from app.modules.user.models import Permissions

from . import api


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
