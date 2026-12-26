from flask import render_template, request, url_for

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import format_docker_timestamp, paginate_and_sort_list
from app.lib.hosts import find_on_host
from app.modules.main.helpers import fetch_host_resources
from app.modules.user.models import Permissions

from . import volume


@volume.route('/list', methods=['GET'])
@permission(Permissions.VOLUME_VIEW_LIST)
def get_list():
    volumes, docker_hosts, selected_docker_hosts_ids = fetch_host_resources(
        docker.get_volumes,
        lambda resp: resp.json().get('Volumes') or [],
        host_ids_raw=request.args.get('docker_host', ''),
    )

    rows = [
        {
            'name': vol.get('Name', ''),
            'mountpoint': vol.get('Mountpoint', ''),
        }
        for vol in volumes
    ]

    rows, pagination = paginate_and_sort_list(
        rows, request,
        search_fields=['name', 'mountpoint'],
        default_sort='name',
        reverse=True,
    )

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Volumes", "url": None},
    ]
    return render_template(
        'volume/table.html',
        rows=rows,
        breadcrumbs=breadcrumbs,
        page_title='Volumes List',
        docker_hosts=docker_hosts,
        selected_docker_hosts_ids=selected_docker_hosts_ids,
        pagination=pagination,
    )


@volume.route('/<name>', methods=['GET'])
@permission(Permissions.VOLUME_INFO)
def info(name):
    host, response = find_on_host(docker.inspect_volume, name)
    if host is None or response is None:
        return render_template('error.html', message='Volume not found', code=404), 404

    vol = response.json()
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Volumes", "url": url_for('main.volume.get_list')},
        {"name": vol.get('Name', name), "url": None},
    ]
    return render_template(
        'volume/info.html',
        volume=vol,
        breadcrumbs=breadcrumbs,
        page_title='Volume Details',
        format_docker_timestamp=format_docker_timestamp,
    )
