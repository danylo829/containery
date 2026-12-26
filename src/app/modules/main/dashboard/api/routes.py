import json

from flask import jsonify, session
import psutil

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import bytes_to_human_readable
from app.lib.hosts import fetch_from_hosts
from app.modules.user.models import Permissions

from . import api


@api.route('/usage', methods=['GET'])
def get_usage():
    cpu_usage = psutil.cpu_percent(interval=None)
    vm = psutil.virtual_memory()
    ram_usage_percent = vm.percent
    ram_usage_absolute = round(vm.used / 1024 / 1024 / 1024, 2)
    ram_total = round(vm.total / 1024 / 1024 / 1024, 2)
    load_average = psutil.getloadavg()

    return jsonify(
        cpu=cpu_usage,
        ram_percent=ram_usage_percent,
        ram_absolute=ram_usage_absolute,
        ram_total=ram_total,
        load_average=load_average,
    )


@api.route('/dismiss-update-notification', methods=['POST'])
def dismiss_update_notification():
    session['dismiss_update_notification'] = True
    return jsonify({'success': True}), 200


@api.route('/prune', methods=['POST'])
@permission(
    Permissions.CONTAINER_DELETE,
    Permissions.IMAGE_DELETE,
    Permissions.VOLUME_DELETE,
    Permissions.NETWORK_DELETE,
)
def prune():
    params = {"filters": json.dumps({"dangling": ["false"]})}
    prune_ops = [
        ('containers', lambda host: docker.prune_containers(host=host), 'SpaceReclaimed'),
        ('images', lambda host: docker.prune_images(params=params, host=host), 'SpaceReclaimed'),
        ('volumes', lambda host: docker.prune_volumes(host=host), 'SpaceReclaimed'),
        ('networks', lambda host: docker.prune_networks(host=host), None),
        ('build_cache', lambda host: docker.prune_build_cache(host=host), 'SpaceReclaimed'),
    ]

    reclaimed_space = 0
    for label, op, space_key in prune_ops:
        for _, response, status_code in fetch_from_hosts(op):
            if status_code not in range(200, 300):
                return jsonify({'message': f'Failed to prune {label}'}), status_code
            if space_key and hasattr(response, 'json'):
                reclaimed_space += response.json().get(space_key, 0)

    return jsonify({'message': f"Reclaimed {bytes_to_human_readable(reclaimed_space)} of disk space."}), 200
