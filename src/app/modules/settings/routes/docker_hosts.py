from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.core.db import db
from app.core.decorators import permission
from app.core.extensions import docker
from app.modules.settings import settings
from app.modules.settings.forms import DockerHostForm
from app.modules.settings.models import DockerHost, validate_docker_host_url
from app.modules.user.models import Permissions


@settings.route('/docker-hosts', methods=['GET'])
@permission(Permissions.GLOBAL_SETTINGS_VIEW)
def list_docker_hosts():
    hosts = DockerHost.query.order_by(DockerHost.name.asc()).all()
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Settings", "url": url_for('settings.get_list')},
        {"name": "Docker Hosts", "url": None},
    ]
    return render_template(
        'settings/docker_hosts/list.html',
        breadcrumbs=breadcrumbs,
        page_title='Docker hosts',
        hosts=hosts,
    )


@settings.route('/docker-hosts/add', methods=['GET', 'POST'])
@permission(Permissions.GLOBAL_SETTINGS_VIEW)
def add_docker_host():
    form = DockerHostForm()

    if request.method == 'POST' and not current_user.has_permission(Permissions.GLOBAL_SETTINGS_EDIT):
        return render_template('error.html', message='You do not have the necessary permission.', code=403), 403

    if form.validate_on_submit():
        name = form.name.data.strip()
        url = form.url.data.strip()
        is_valid, err_msg = validate_docker_host_url(url)

        if not is_valid:
            flash(err_msg, 'error')
        elif DockerHost.query.filter_by(name=name).first():
            flash('A host with this name already exists.', 'error')
        elif DockerHost.query.filter_by(url=url).first():
            flash('A host with this URL already exists.', 'error')
        else:
            try:
                DockerHost.add(name=name, url=url, enabled=bool(form.enabled.data))
                flash('Docker host added successfully!', 'success')
                return redirect(url_for('settings.list_docker_hosts'))
            except Exception:
                db.session.rollback()
                flash('Error adding docker host.', 'error')

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Settings", "url": url_for('settings.get_list')},
        {"name": "Docker Hosts", "url": url_for('settings.list_docker_hosts')},
        {"name": "Add", "url": None},
    ]
    return render_template(
        'settings/docker_hosts/add.html',
        breadcrumbs=breadcrumbs,
        page_title='Add docker host',
        form=form,
    )


@settings.route('/docker-hosts/delete/<int:host_id>', methods=['POST'])
@permission(Permissions.GLOBAL_SETTINGS_EDIT)
def delete_docker_host(host_id):
    host = db.get_or_404(DockerHost, host_id)
    try:
        host.delete()
        return jsonify({'message': 'Docker host deleted successfully.'}), 200
    except Exception:
        return jsonify({'message': 'Failed to delete docker host.'}), 500


@settings.route('/docker-hosts/edit/<int:host_id>', methods=['POST'])
@permission(Permissions.GLOBAL_SETTINGS_EDIT)
def edit_docker_host(host_id):
    host = db.get_or_404(DockerHost, host_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    name = data.get('name')
    url = data.get('url')
    enabled = data.get('enabled')

    if name is not None:
        name = str(name).strip()
        if not name or len(name) > 150:
            return jsonify({'message': 'Invalid host name.'}), 400
        existing = DockerHost.query.filter_by(name=name).first()
        if existing and existing.id != host.id:
            return jsonify({'message': 'A host with this name already exists.'}), 400

    if url is not None:
        url = str(url).strip()
        is_valid, err_msg = validate_docker_host_url(url)
        if not is_valid:
            return jsonify({'message': err_msg}), 400
        existing = DockerHost.query.filter_by(url=url).first()
        if existing and existing.id != host.id:
            return jsonify({'message': 'A host with this URL already exists.'}), 400

    try:
        host.edit(name=name, url=url, enabled=enabled)
        return jsonify({'message': 'Docker host updated successfully.'}), 200
    except Exception:
        return jsonify({'message': 'Failed to update docker host.'}), 500


@settings.route('/docker-hosts/check/<int:host_id>', methods=['GET'])
@permission(Permissions.GLOBAL_SETTINGS_VIEW)
def check_docker_host(host_id):
    host = db.get_or_404(DockerHost, host_id)
    try:
        response, status = docker.info(host)
        if status == 200:
            return jsonify({'message': 'Docker host is reachable.', 'version': response.json().get('ServerVersion')}), 200
        return jsonify({'message': 'Docker host is not reachable.'}), 500
    except Exception:
        return jsonify({'message': 'Error checking docker host connection.'}), 500


@settings.route('/docker-hosts/test-connection', methods=['POST'])
@permission(Permissions.GLOBAL_SETTINGS_EDIT)
def test_docker_host_connection():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request body.'}), 400

    url = str(data.get('url') or '').strip()
    if not url:
        return jsonify({'message': 'URL is required.'}), 400

    is_valid, err_msg = validate_docker_host_url(url)
    if not is_valid:
        return jsonify({'message': err_msg}), 400

    host = DockerHost(url=url)
    try:
        response, status = docker.info(host)
        if status == 200:
            return jsonify({'message': 'Connection successful.', 'version': response.json().get('ServerVersion')}), 200
        return jsonify({'message': 'Connection failed.'}), 500
    except Exception:
        return jsonify({'message': 'Error checking connection.'}), 500
