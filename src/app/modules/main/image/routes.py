from flask import render_template, request, url_for

from app.core.decorators import permission
from app.core.extensions import docker
from app.lib.common import format_docker_timestamp, format_unix_timestamp, paginate_and_sort_list
from app.lib.hosts import extract_docker_error, find_on_host
from app.modules.main.helpers import fetch_host_resources
from app.modules.user.models import Permissions

from . import image


def _format_image_details(image_id: str, details: dict) -> dict:
    config = details.get("Config") or {}
    general_info = {
        "id": image_id,
        "architecture": details.get("Architecture", "unknown"),
        "docker_version": details.get("DockerVersion", "unknown"),
        "os": details.get("Os", "unknown"),
        "created_at": format_docker_timestamp(details.get("Created", "")),
        "size": round((details.get("Size") or 0) / 1024 / 1024, 2),
        "author": details.get("Author", ""),
        "comment": details.get("Comment", ""),
    }
    return {
        'general_info': general_info,
        'env_vars': config.get("Env") or [],
        'labels': config.get("Labels") or {},
        'repo_tags': details.get("RepoTags") or [],
        'entrypoint': config.get("Entrypoint") or [],
        'cmd': config.get("Cmd") or [],
    }


def image_info(image_id):
    host, response = find_on_host(docker.inspect_image, image_id)
    if host is None or response is None:
        return "Image not found", 404
    return _format_image_details(image_id, response.json()), 200


@image.route('/list', methods=['GET'])
@permission(Permissions.IMAGE_VIEW_LIST)
def get_list():
    images, docker_hosts, selected_docker_hosts_ids = fetch_host_resources(
        docker.get_images,
        lambda resp: resp.json(),
        host_ids_raw=request.args.get('docker_host', ''),
    )

    rows = [
        {
            'id': img.get('Id', 'unknown'),
            'created': format_unix_timestamp(img.get('Created', 0)),
            'repo_tags': ', '.join(img.get('RepoTags') or []) if img.get('RepoTags') else 'N/A',
            'size': round((img.get('Size') or 0) / 1024 / 1024, 2),
        }
        for img in images
    ]

    rows, pagination = paginate_and_sort_list(
        rows, request,
        search_fields=['repo_tags', 'id'],
        default_sort='repo_tags',
        reverse=True,
    )

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Images", "url": None},
    ]
    return render_template(
        'image/table.html',
        rows=rows,
        breadcrumbs=breadcrumbs,
        page_title='Images List',
        docker_hosts=docker_hosts,
        selected_docker_hosts_ids=selected_docker_hosts_ids,
        pagination=pagination,
    )


@image.route('/<id>', methods=['GET'])
@permission(Permissions.IMAGE_INFO)
def info(id):
    response, status_code = image_info(id)
    if status_code not in range(200, 300) or not isinstance(response, dict):
        return render_template('error.html', message=extract_docker_error(response), code=status_code), status_code

    tags = response.get('repo_tags') or []
    name = tags[0] if tags else 'Unnamed Image'
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Images", "url": url_for('main.image.get_list')},
        {"name": name, "url": None},
    ]
    return render_template('image/info.html', image=response, breadcrumbs=breadcrumbs, page_title='Image Details')
