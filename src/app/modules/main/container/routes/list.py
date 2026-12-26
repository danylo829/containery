from urllib.parse import urlparse

from flask import current_app, jsonify, render_template, request, url_for
from flask_login import current_user

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import format_unix_timestamp, paginate_and_sort_list
from app.modules.main.container import container
from app.modules.main.container.helpers import is_self_container
from app.modules.main.helpers import fetch_host_resources
from app.modules.user.models import Permissions, PersonalSettings


def _build_container_row(item: dict, host_map: dict, request_hostname: str) -> dict:
    c_host = host_map.get(item.get('Host'))
    host_ip = request_hostname if (c_host and c_host.scheme == 'unix') else (c_host.address[0] if c_host else 'localhost')
    ports = [
        {
            'text': f"{port.get('PrivatePort', 'Unknown')} -> {port.get('PublicPort', 'Unknown')}",
            'url': f"http://{host_ip}:{port.get('PublicPort')}",
        }
        for port in (item.get('Ports') or [])
        if all(k in port for k in ('PrivatePort', 'PublicPort', 'IP')) and port.get('IP') != '::'
    ]
    names = item.get('Names') or []
    cid = item.get('Id', 'Unknown')
    return {
        'id': cid,
        'is_self': is_self_container(cid),
        'name': names[0].strip('/') if names else 'Unknown',
        'status': item.get('Status', 'Unknown'),
        'created': format_unix_timestamp(item.get('Created', 0)),
        'state': item.get('State', 'Unknown'),
        'image': item.get('Image', 'Unknown'),
        'imageID': item.get('ImageID', 'Unknown'),
        'ports': ports,
    }


def _matches_compose_filter(labels: dict, selected_composes: list[str]) -> bool:
    if not selected_composes:
        return True
    compose_project = labels.get('com.docker.compose.project')
    if 'none' in selected_composes and not compose_project:
        return True
    return bool(compose_project and compose_project in selected_composes)


@container.route('/list', methods=['GET'])
@permission(Permissions.CONTAINER_VIEW_LIST)
def get_list():
    raw_compose = request.args.get('compose', '')
    selected_composes = [c.strip() for c in raw_compose.split(',') if c.strip()] if raw_compose else []

    containers, docker_hosts, selected_docker_hosts_ids = fetch_host_resources(
        docker.get_containers,
        lambda resp: resp.json(),
        host_ids_raw=request.args.get('docker_host', ''),
    )
    host_map = {h.id: h for h in docker_hosts}
    request_hostname = urlparse(request.host_url).hostname or 'localhost'

    container_columns_setting = PersonalSettings.get_setting(current_user.id, 'container_list_columns', json_format=True)
    container_quick_actions_setting = PersonalSettings.get_setting(current_user.id, 'container_list_quick_actions', json_format=True)

    rows = []
    composes = set()
    for item in containers:
        labels = item.get('Labels') or {}
        project = labels.get('com.docker.compose.project')
        if project:
            composes.add(project)
        if not _matches_compose_filter(labels, selected_composes):
            continue
        rows.append(_build_container_row(item, host_map, request_hostname))

    state_counts = {
        'all': len(rows),
        'running': sum(1 for r in rows if r['state'] == 'running'),
        'stopped': sum(1 for r in rows if r['state'] != 'running'),
    }
    selected_state = request.args.get('state', 'all').strip().lower()
    if selected_state == 'running':
        rows = [r for r in rows if r['state'] == 'running']
    elif selected_state == 'stopped':
        rows = [r for r in rows if r['state'] != 'running']
    else:
        selected_state = 'all'

    rows, pagination = paginate_and_sort_list(
        rows, request,
        search_fields=['name', 'id', 'image', 'state', 'status'],
        default_sort='name',
        reverse=True,
    )

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Containers", "url": None},
    ]
    return render_template(
        'container/table.html',
        rows=rows,
        composes=composes,
        selected_composes=selected_composes,
        selected_state=selected_state,
        state_counts=state_counts,
        docker_hosts=docker_hosts,
        selected_docker_hosts_ids=selected_docker_hosts_ids,
        container_columns_setting=container_columns_setting,
        container_quick_actions_setting=container_quick_actions_setting,
        allow_self_exec=current_app.config.get('ALLOW_SELF_EXEC', False),
        breadcrumbs=breadcrumbs,
        page_title='Container List',
        pagination=pagination,
    )


@container.route('/list/settings', methods=['GET', 'POST'])
@permission(Permissions.CONTAINER_VIEW_LIST)
def column_settings():
    if request.method == 'GET':
        container_list_columns = PersonalSettings.get_setting(current_user.id, 'container_list_columns', json_format=True)
        container_list_quick_actions = PersonalSettings.get_setting(current_user.id, 'container_list_quick_actions', json_format=True)
        return render_template(
            'container/list_settings.html',
            container_list_columns=container_list_columns,
            container_list_quick_actions=container_list_quick_actions,
        )

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "Invalid data format"}), 400

    columns = data.get('columns')
    quick_actions = data.get('quick_actions')

    if columns is not None and not isinstance(columns, list):
        return jsonify({"success": False, "error": "Invalid columns format"}), 400
    if quick_actions is not None and not isinstance(quick_actions, list):
        return jsonify({"success": False, "error": "Invalid quick actions format"}), 400

    PersonalSettings.set_setting(
        current_user.id,
        'container_list_columns',
        columns if columns is not None else PersonalSettings.defaults['container_list_columns']['default'],
        json_format=True,
    )
    PersonalSettings.set_setting(
        current_user.id,
        'container_list_quick_actions',
        quick_actions if quick_actions is not None else PersonalSettings.defaults['container_list_quick_actions']['default'],
        json_format=True,
    )
    return jsonify({"success": True})
