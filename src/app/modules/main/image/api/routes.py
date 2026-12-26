import json

from flask import request

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.modules.main.helpers import execute_resource_action, prune_across_hosts
from app.modules.user.models import Permissions

from . import api


@api.route('/<id>/delete', methods=['DELETE'])
@permission(Permissions.IMAGE_DELETE)
def delete(id):
    return execute_resource_action(docker.inspect_image, docker.delete_image, id, 'Image', 'deleted')


@api.route('/prune', methods=['POST'])
@permission(Permissions.IMAGE_DELETE)
def prune():
    params = {"filters": json.dumps({"dangling": ["false"]})}

    def summarize(results):
        deleted = sum(len(r.get('ImagesDeleted') or []) for r in results)
        reclaimed = sum(r.get('SpaceReclaimed', 0) for r in results)
        if deleted == 0:
            return 'Nothing to prune'
        return f'Deleted {deleted} images, reclaimed {bytes_to_human_readable(reclaimed)}'

    return prune_across_hosts(
        lambda host: docker.prune_images(params=params, host=host),
        summarize,
        host_ids_raw=request.args.get('docker_host', ''),
    )
