from flask import render_template, request, url_for

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import format_docker_timestamp, paginate_and_sort_list
from app.lib.hosts import extract_docker_error, find_on_host
from app.modules.main.helpers import fetch_host_resources
from app.modules.user.models import Permissions

from . import network


def _first_ipam_pair(net: dict) -> tuple[str, str]:
    configs = (net.get('IPAM') or {}).get('Config') or []
    if not configs:
        return 'N/A', 'N/A'
    first = configs[0] or {}
    return first.get('Subnet') or 'N/A', first.get('Gateway') or 'N/A'


def network_info(network_id):
    host, response = find_on_host(docker.inspect_network, network_id)
    if host is None or response is None:
        return "Network not found", 404

    details = response.json()
    configs = (details.get('IPAM') or {}).get('Config') or []
    return {
        'Name': details.get("Name", ""),
        'Id': details.get("Id", ""),
        'Created': format_docker_timestamp(details.get("Created")),
        'Scope': details.get("Scope", ""),
        'Driver': details.get("Driver", ""),
        'EnableIPv6': details.get("EnableIPv6", False),
        'Internal': details.get("Internal", False),
        'Attachable': details.get("Attachable", False),
        'Ingress': details.get("Ingress", False),
        'Containers': details.get("Containers") or {},
        'Labels': details.get("Labels") or {},
        'IPAM': [(c.get('Subnet'), c.get('Gateway')) for c in configs if isinstance(c, dict)],
    }, 200


@network.route('/list', methods=['GET'])
@permission(Permissions.NETWORK_VIEW_LIST)
def get_list():
    networks, docker_hosts, selected_docker_hosts_ids = fetch_host_resources(
        docker.get_networks,
        lambda resp: resp.json(),
        host_ids_raw=request.args.get('docker_host', ''),
    )

    rows = []
    for net in networks:
        subnet, gateway = _first_ipam_pair(net)
        rows.append({
            'id': net.get('Id', ''),
            'name': net.get('Name', ''),
            'driver': net.get('Driver', ''),
            'subnet': subnet,
            'gateway': gateway,
        })

    rows, pagination = paginate_and_sort_list(
        rows, request,
        search_fields=['name', 'id', 'driver', 'subnet', 'gateway'],
        default_sort='name',
        reverse=True,
    )

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Networks", "url": None},
    ]
    return render_template(
        'network/table.html',
        rows=rows,
        breadcrumbs=breadcrumbs,
        page_title='Networks List',
        docker_hosts=docker_hosts,
        selected_docker_hosts_ids=selected_docker_hosts_ids,
        pagination=pagination,
    )


@network.route('/<id>', methods=['GET'])
@permission(Permissions.NETWORK_INFO)
def info(id):
    response, status_code = network_info(id)
    if status_code not in range(200, 300) or not isinstance(response, dict):
        return render_template('error.html', message=extract_docker_error(response), code=status_code), status_code

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Networks", "url": url_for('main.network.get_list')},
        {"name": response['Name'], "url": None},
    ]
    return render_template('network/info.html', network=response, breadcrumbs=breadcrumbs, page_title='Network Details')
