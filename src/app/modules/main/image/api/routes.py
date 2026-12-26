import json

from flask import jsonify, request

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.lib.hosts import extract_docker_error
from app.modules.main.helpers import execute_bulk_delete, execute_resource_action, prune_across_hosts, resolve_target_host
from app.modules.user.models import Permissions

from . import api


@api.route('/pull', methods=['POST'])
@permission(Permissions.IMAGE_DELETE)
def pull():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    image_ref = str(data.get('image') or '').strip()
    if not image_ref:
        return jsonify({'message': 'Image reference is required.'}), 400

    host = resolve_target_host(data.get('host_id'))
    if not host:
        return jsonify({'message': 'Docker host not found.'}), 404

    response, status_code = docker.pull_image(image_ref, host=host)
    if status_code in range(200, 300):
        return jsonify({'message': f"Pulled image '{image_ref}' on {host.name}."}), 200
    return jsonify({'message': extract_docker_error(response, 'Failed to pull image.')}), status_code


@api.route('/bulk', methods=['POST'])
@permission(Permissions.IMAGE_DELETE)
def bulk():
    return execute_bulk_delete(docker.inspect_image, docker.delete_image, 'Image')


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
