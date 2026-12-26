from flask import current_app, render_template, request, url_for

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.hosts import extract_docker_error, find_on_host
from app.modules.main.container import container
from app.modules.main.container.helpers import _format_container_details, is_self_container
from app.modules.user.models import Permissions


_MAX_LOG_TAIL = 10000


def _parse_tail(raw: str) -> str:
    if raw == 'all':
        return 'all'
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return '100'
    if value < 0:
        return '100'
    return str(min(value, _MAX_LOG_TAIL))


@container.route('/<id>', methods=['GET'])
@permission(Permissions.CONTAINER_INFO)
def info(id):
    host, response = find_on_host(docker.inspect_container, id)
    if host is None or response is None:
        return render_template('error.html', message='Container not found', code=404), 404

    details = _format_container_details(response.json())
    name = details['general_info']['name'] or 'Unknown Container'
    is_self = is_self_container(id) or is_self_container(details['general_info']['id'])

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Containers", "url": url_for('main.container.get_list')},
        {"name": name, "url": None},
    ]
    return render_template(
        'container/info.html',
        container=details,
        breadcrumbs=breadcrumbs,
        page_title='Container Details',
        is_self=is_self,
        allow_self_exec=current_app.config.get('ALLOW_SELF_EXEC', False),
    )


@container.route('/<id>/logs', methods=['GET'])
@permission(Permissions.CONTAINER_INFO)
def logs(id):
    tail = _parse_tail(request.args.get('tail', '100'))
    stream = request.args.get('stream', 'all')
    if stream not in ('all', 'stdout', 'stderr'):
        stream = 'all'

    host, inspect_resp = find_on_host(docker.inspect_container, id)
    if host is None or inspect_resp is None:
        return render_template('error.html', message='Container not found', code=404), 404

    name = (inspect_resp.json().get('Name') or '').strip('/') or 'Unknown Container'
    response, status_code = docker.get_logs(
        id,
        stdout=stream in ('all', 'stdout'),
        stderr=stream in ('all', 'stderr'),
        tail=tail,
        host=host,
    )
    if status_code not in range(200, 300):
        return render_template('error.html', message=extract_docker_error(response), code=status_code), status_code

    if not isinstance(response, list):
        return render_template('error.html', message=extract_docker_error(response), code=500), 500
    log_text = ''.join(log['message'] for log in response)
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Containers", "url": url_for('main.container.get_list')},
        {"name": name, "url": url_for('main.container.info', id=id)},
        {"name": "Logs", "url": None},
    ]
    return render_template(
        'container/logs.html',
        tail=tail,
        stream=stream,
        log_text=log_text,
        breadcrumbs=breadcrumbs,
        page_title='Container Logs',
    )


@container.route('/<id>/processes', methods=['GET'])
@permission(Permissions.CONTAINER_INFO)
def processes(id):
    host, inspect_resp = find_on_host(docker.inspect_container, id)
    if host is None or inspect_resp is None:
        return render_template('error.html', message='Container not found', code=404), 404

    name = (inspect_resp.json().get('Name') or '').strip('/') or 'Unknown Container'
    response, status_code = docker.get_processes(id, host=host)
    if status_code not in range(200, 300):
        message = f'Container {name} is not running' if status_code == 409 else extract_docker_error(response)
        return render_template('error.html', message=message, code=status_code), status_code

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Containers", "url": url_for('main.container.get_list')},
        {"name": name, "url": url_for('main.container.info', id=id)},
        {"name": "Processes", "url": None},
    ]
    return render_template(
        'container/processes.html',
        processes=response.json(),
        breadcrumbs=breadcrumbs,
        page_title=f'{name} processes',
    )


@container.route('/<id>/terminal', methods=['GET'])
@permission(Permissions.CONTAINER_EXEC)
def terminal(id):
    is_self = is_self_container(id)
    if is_self and not current_app.config.get('ALLOW_SELF_EXEC', False):
        return render_template(
            'error.html',
            message='Executing commands on the Containery container itself is disabled',
            code=403,
        ), 403

    host, inspect_resp = find_on_host(docker.inspect_container, id)
    name = (inspect_resp.json().get('Name') or '').strip('/') if (host and inspect_resp) else 'Unknown Container'

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Containers", "url": url_for('main.container.get_list')},
        {"name": name, "url": url_for('main.container.info', id=id)},
        {"name": "Terminal", "url": None},
    ]
    return render_template(
        'container/terminal.html',
        container_id=id,
        breadcrumbs=breadcrumbs,
        page_title='Container terminal',
    )
