from concurrent.futures import ThreadPoolExecutor

from flask import render_template, request

from app.config import Config
from app.core.extensions import docker
from app.lib.hosts import extract_docker_error, fetch_from_hosts
from app.modules.settings.models import DockerHost

import app.modules.main.dashboard.utils as utils
from . import dashboard


@dashboard.route('/', methods=['GET'])
def index():
    hosts_data = []
    for host, response, status_code in fetch_from_hosts(docker.info):
        if status_code in range(200, 300):
            hosts_data.append({
                'id': host.id,
                'name': host.name,
                'info': response.json(),
                'status': 'online',
            })
        else:
            hosts_data.append({
                'id': host.id,
                'name': host.name,
                'error': extract_docker_error(response, 'Host unreachable'),
                'status': 'offline',
            })

    hosts_data.sort(key=lambda h: h['name'].lower())
    latest_version, show_update_notification = utils.check_for_update()

    return render_template(
        'dashboard.html',
        hosts_data=hosts_data,
        page_title='Dashboard',
        show_update_notification=show_update_notification,
        latest_version=latest_version,
        installed_version=Config.VERSION.lstrip('v'),
    )


@dashboard.route('/info', methods=['GET'])
def info():
    host_id = request.args.get('host_id', type=int)
    if host_id is not None:
        docker_host = DockerHost.query.filter_by(id=host_id, enabled=True).first()
    else:
        docker_host = DockerHost.query.filter_by(enabled=True).first()

    if not docker_host:
        return render_template('error.html', message='Docker host not found.', code=404), 404

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_info = executor.submit(docker.info, host=docker_host)
        future_df = executor.submit(docker.df, host=docker_host)
        response, status_code = future_info.result()
        response_df, status_code_df = future_df.result()

    if status_code not in range(200, 300):
        return render_template('error.html', message=extract_docker_error(response), code=status_code), status_code

    df_data = response_df.json() if status_code_df in range(200, 300) else {}
    breadcrumbs = [
        {'name': 'Dashboard', 'url': '/'},
        {'name': 'Info', 'url': ''},
    ]
    return render_template('info.html', page_title='Dashboard', info=response.json(), df=df_data, breadcrumbs=breadcrumbs)
