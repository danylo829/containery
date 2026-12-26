import shlex
from functools import wraps

from flask import current_app, request
from flask_login import current_user
from flask_socketio import emit

from app.core.extensions import docker, socketio
from app.lib.docker import _encode_id
from app.modules.main.container.helpers import get_container_host, is_self_container
from app.modules.user.models import Permissions


def socket_permission(perm):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated or not current_user.has_permission(perm):
                emit('output', {'data': 'Unauthorized: Access denied.\r\n'})
                return
            return f(*args, **kwargs)
        return decorated
    return decorator


@socketio.on('connect')
def handle_connect():
    if not current_user.is_authenticated:
        return False
    return True


@socketio.on('start_session')
@socket_permission(Permissions.CONTAINER_EXEC)
def handle_start_session(data):
    if not isinstance(data, dict):
        emit('output', {'data': 'Invalid session data.\r\n'})
        return

    container_id = data.get('container_id')
    command = data.get('command')
    user = data.get('user', '')
    console_size = data.get('consoleSize')
    sid = request.sid

    encoded_id = _encode_id(container_id)
    if not encoded_id or not command:
        emit('output', {'data': 'Invalid session data.\r\n'})
        return

    if is_self_container(container_id) and not current_app.config.get('ALLOW_SELF_EXEC', False):
        emit('output', {'data': 'Error: Executing commands on the Containery container itself is disabled.\r\n'})
        return

    host = get_container_host(container_id)
    if host is None:
        emit('output', {'data': 'Could not find a host for this container.\r\n'})
        return

    try:
        cmd_list = shlex.split(command) if isinstance(command, str) else command
    except ValueError:
        emit('output', {'data': 'Invalid command syntax.\r\n'})
        return

    if not isinstance(cmd_list, list) or not cmd_list:
        emit('output', {'data': 'Invalid command.\r\n'})
        return

    interactive = bool(data.get('interactive', True))
    tty = bool(data.get('tty', True))
    payload = {
        "AttachStdin": interactive,
        "AttachStdout": True,
        "AttachStderr": True,
        "Tty": tty,
        "Cmd": cmd_list,
    }
    if user and isinstance(user, str):
        payload["User"] = user

    exec_id = docker.create_exec(f"/containers/{encoded_id}/exec", payload=payload, host=host)
    if exec_id is None:
        emit('output', {'data': 'Could not create exec session. Check if container is running.\r\n'})
        return

    emit('exec_id', {'execId': exec_id}, to=sid)
    socketio.start_background_task(
        target=docker.start_exec_session,
        exec_id=exec_id,
        sid=sid,
        socketio=socketio,
        host=host,
        console_size=console_size,
        tty=tty,
    )


@socketio.on('input')
@socket_permission(Permissions.CONTAINER_EXEC)
def handle_command(data):
    if not isinstance(data, dict):
        return
    command = data.get('command')
    if not command or not isinstance(command, str):
        return
    response = docker.handle_command(command, request.sid)
    if response:
        emit('output', {'data': response})


@socketio.on('resize_session')
@socket_permission(Permissions.CONTAINER_EXEC)
def handle_resize_session(data):
    if not isinstance(data, dict):
        return
    cols = data.get('cols')
    rows = data.get('rows')
    if cols is None or rows is None:
        return
    docker.resize_exec(request.sid, cols, rows)


@socketio.on('disconnect')
def handle_disconnect():
    docker.cleanup_session(request.sid)
