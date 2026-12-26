import json
import time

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
    load_average = psutil.getloadavg()

    try:
        du = psutil.disk_usage('/')
        disk_percent = du.percent
        disk_used_gb = round(du.used / (1024 ** 3), 2)
        disk_total_gb = round(du.total / (1024 ** 3), 2)
    except OSError:
        disk_percent = 0.0
        disk_used_gb = 0.0
        disk_total_gb = 0.0

    try:
        uptime_seconds = max(0, int(time.time() - psutil.boot_time()))
    except OSError:
        uptime_seconds = 0

    return jsonify(
        cpu=cpu_usage,
        ram_percent=vm.percent,
        ram_absolute=round(vm.used / (1024 ** 3), 2),
        ram_total=round(vm.total / (1024 ** 3), 2),
        disk_percent=disk_percent,
        disk_used_gb=disk_used_gb,
        disk_total_gb=disk_total_gb,
        uptime_seconds=uptime_seconds,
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
