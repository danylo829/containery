from flask import request

from app.core.decorators import permission
from app.core.extensions import docker
from app.modules.main.helpers import execute_resource_action, prune_across_hosts
from app.modules.user.models import Permissions

from . import api


@api.route('/<id>/delete', methods=['DELETE'])
@permission(Permissions.NETWORK_DELETE)
def delete(id):
    return execute_resource_action(docker.inspect_network, docker.delete_network, id, 'Network', 'deleted')


@api.route('/prune', methods=['POST'])
@permission(Permissions.NETWORK_DELETE)
def prune():
    def summarize(results):
        deleted = sum(len(r.get('NetworksDeleted') or []) for r in results)
        if deleted == 0:
            return 'Nothing to prune'
        return f'Deleted {deleted} networks'

    return prune_across_hosts(docker.prune_networks, summarize, host_ids_raw=request.args.get('docker_host', ''))
