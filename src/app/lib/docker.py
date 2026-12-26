import codecs
import json
import logging
import re
import socket
import struct
from urllib.parse import quote, quote_plus

import requests
import requests_unixsocket


logger = logging.getLogger(__name__)

_EXEC_ID_RE = re.compile(r'^[a-fA-F0-9]{12,128}$')
_MAX_EXEC_HEADER_BYTES = 65536
_HANDSHAKE_TIMEOUT = 15
_SESSION_TIMEOUT = 3600
_MIN_DIM = 1
_MAX_DIM = 1000


def _encode_id(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    if not text or '\r' in text or '\n' in text or '..' in text:
        return None
    return quote(text, safe='')


def _validate_exec_id(exec_id) -> bool:
    return isinstance(exec_id, str) and bool(_EXEC_ID_RE.match(exec_id))


def _demux_frames(buffer: bytes):
    """Yield decoded (stream_type, payload) frames and return remaining bytes."""
    frames = []
    offset = 0
    while len(buffer) - offset >= 8:
        stream_type = buffer[offset]
        size = struct.unpack('>I', buffer[offset + 4:offset + 8])[0]
        if len(buffer) - offset < 8 + size:
            break
        payload = buffer[offset + 8:offset + 8 + size]
        frames.append((stream_type, payload))
        offset += 8 + size
    return frames, buffer[offset:]


class Docker:
    def __init__(self):
        self.exec_sessions = {}

    def _decode_chunked_data(self, state, data: bytes) -> bytes:
        """Decode HTTP chunked payload bytes from a streaming connection."""
        if not data:
            return b""

        state['buffer'] += data
        out = bytearray()

        while True:
            if state['chunk_size'] is None:
                line_end = state['buffer'].find(b"\r\n")
                if line_end == -1:
                    break

                size_line = state['buffer'][:line_end].split(b";", 1)[0].strip()
                state['buffer'] = state['buffer'][line_end + 2:]

                try:
                    state['chunk_size'] = int(size_line, 16)
                except ValueError:
                    out.extend(state['buffer'])
                    state['buffer'] = b""
                    state['chunk_size'] = None
                    break

                if state['chunk_size'] == 0:
                    state['chunk_size'] = None
                    if state['buffer'].startswith(b"\r\n"):
                        state['buffer'] = state['buffer'][2:]
                    continue

            chunk_size = state['chunk_size']
            if len(state['buffer']) < chunk_size + 2:
                break

            out.extend(state['buffer'][:chunk_size])
            state['buffer'] = state['buffer'][chunk_size:]

            if state['buffer'].startswith(b"\r\n"):
                state['buffer'] = state['buffer'][2:]

            state['chunk_size'] = None

        return bytes(out)

    # GENERAL

    def perform_request(self, path: str, method='GET', payload=None, params=None, host=None, timeout=30) -> tuple:
        if not host:
            return "Host not provided", 500

        base_url = host.url.rstrip('/')
        if host.scheme == 'unix':
            session = requests_unixsocket.Session()
            socket_path = base_url.replace('unix://', '', 1)
            url = f"http+unix://{quote_plus(socket_path)}{path}"
        else:
            session = requests.Session()
            url = base_url + path

        try:
            with session:
                if method == 'GET':
                    response = session.get(url, params=params, timeout=timeout, allow_redirects=False)
                elif method == 'DELETE':
                    response = session.delete(url, params=params, timeout=timeout, allow_redirects=False)
                elif method == 'POST':
                    response = session.post(url, json=payload, params=params, timeout=timeout, allow_redirects=False)
                else:
                    return f"Unsupported HTTP method: {method}", 400
                return response, response.status_code
        except requests.RequestException:
            logger.exception("Docker request failed: %s %s", method, path)
            return "Docker host request failed", 500

    # EXEC

    def create_exec(self, endpoint, payload, host=None):
        """Create an exec instance and return its ID."""
        response, status_code = self.perform_request(endpoint, method='POST', payload=payload, host=host)
        if status_code in range(200, 300):
            return response.json().get("Id")
        return None

    def _open_exec_socket(self, host, exec_id, console_size=None, tty=True):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(_HANDSHAKE_TIMEOUT)
        try:
            sock.connect(host.address)
            start_payload = {"Detach": False, "Tty": tty}
            if console_size:
                start_payload["ConsoleSize"] = console_size

            body = json.dumps(start_payload).encode('utf-8')
            http_request = (
                f"POST /exec/{exec_id}/start HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Type: application/json\r\n"
                f"Connection: Upgrade\r\n"
                f"Upgrade: tcp\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"\r\n"
            ).encode('utf-8') + body
            sock.sendall(http_request)
            return sock
        except OSError:
            sock.close()
            raise

    def _read_exec_headers(self, sock):
        response_data = b""
        while b"\r\n\r\n" not in response_data:
            if len(response_data) >= _MAX_EXEC_HEADER_BYTES:
                return None, None, b""
            chunk = sock.recv(4096)
            if not chunk:
                break
            response_data += chunk

        if b"\r\n\r\n" not in response_data:
            return None, None, b""

        header_bytes, initial_body = response_data.split(b"\r\n\r\n", 1)
        header_text = header_bytes.decode('iso-8859-1', errors='replace')
        header_lines = header_text.split("\r\n")

        status_code = 500
        if header_lines:
            status_parts = header_lines[0].split(" ", 2)
            if len(status_parts) > 1 and status_parts[1].isdigit():
                status_code = int(status_parts[1])

        is_chunked = 'transfer-encoding: chunked' in header_text.lower()
        return status_code, is_chunked, initial_body

    def start_exec_session(self, exec_id, sid, socketio, host, console_size=None, tty=True):
        """Start an exec session and stream IO over SocketIO."""
        try:
            if not host or not host.enabled:
                socketio.emit('output', {'data': "Error: host not available"}, to=sid)
                return

            if host.scheme != 'unix':
                socketio.emit('output', {'data': "Exec over TCP/HTTPS not implemented"}, to=sid)
                return

            if not _validate_exec_id(exec_id):
                socketio.emit('output', {'data': "Error: invalid exec session ID"}, to=sid)
                return

            sock = self._open_exec_socket(host, exec_id, console_size=console_size, tty=tty)
            status_code, is_chunked, initial_body = self._read_exec_headers(sock)
            if status_code is None:
                socketio.emit('output', {'data': "Error: invalid exec response from Docker daemon"}, to=sid)
                sock.close()
                return

            if status_code not in (101, 200):
                socketio.emit('output', {'data': f"Error: Docker exec start failed ({status_code})"}, to=sid)
                sock.close()
                return

            self.cleanup_session(sid)
            self.exec_sessions[sid] = {
                'socket': sock,
                'exec_id': exec_id,
                'host': host,
            }

            try:
                self._stream_exec_output(sock, sid, socketio, initial_body, is_chunked, tty)
            finally:
                self.cleanup_session(sid)

        except OSError:
            logger.exception("Exec session failed for sid=%s", sid)
            socketio.emit('output', {'data': "Error starting exec session"}, to=sid)
            self.cleanup_session(sid)

    def _stream_exec_output(self, sock, sid, socketio, initial_body, is_chunked, tty):
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        sock.settimeout(_SESSION_TIMEOUT)
        chunked_state = {'buffer': b'', 'chunk_size': None}
        demux_buffer = b""

        def emit_chunk(raw_chunk):
            nonlocal demux_buffer
            if not raw_chunk:
                return
            if tty:
                decoded = decoder.decode(raw_chunk)
                if decoded:
                    socketio.emit('output', {'data': decoded}, to=sid)
                return
            demux_buffer += raw_chunk
            frames, demux_buffer = _demux_frames(demux_buffer)
            for _, payload in frames:
                decoded = decoder.decode(payload)
                if decoded:
                    socketio.emit('output', {'data': decoded}, to=sid)

        pending = self._decode_chunked_data(chunked_state, initial_body) if is_chunked else initial_body
        emit_chunk(pending)

        while sid in self.exec_sessions:
            chunk = sock.recv(4096)
            if not chunk:
                break
            if is_chunked:
                chunk = self._decode_chunked_data(chunked_state, chunk)
            emit_chunk(chunk)

        final_data = decoder.decode(b'', final=True)
        if final_data:
            socketio.emit('output', {'data': final_data}, to=sid)

    def handle_command(self, command, sid):
        """Handle input from client."""
        try:
            session = self.exec_sessions.get(sid)
            if not session:
                return "No active session\r\n"
            session['socket'].sendall(command.encode())
        except OSError:
            return "Error sending command"

    def resize_exec(self, sid, cols, rows):
        """Resize the TTY for an active exec session using the stored exec_id."""
        session = self.exec_sessions.get(sid)
        if not session:
            return None, 404
        try:
            cols_int = int(cols)
            rows_int = int(rows)
        except (TypeError, ValueError):
            return "Invalid terminal dimensions", 400
        if not (_MIN_DIM <= cols_int <= _MAX_DIM and _MIN_DIM <= rows_int <= _MAX_DIM):
            return "Invalid terminal dimensions", 400

        exec_id = session['exec_id']
        if not _validate_exec_id(exec_id):
            return "Invalid exec session ID", 400
        return self.perform_request(f'/exec/{exec_id}/resize?h={rows_int}&w={cols_int}', method='POST', host=session['host'])

    def cleanup_session(self, sid):
        """Clean up session resources."""
        session = self.exec_sessions.pop(sid, None)
        if session:
            try:
                session['socket'].close()
            except OSError:
                pass

    # SYSTEM

    def info(self, host=None):
        return self.perform_request('/info', host=host)

    def df(self, host=None):
        return self.perform_request('/system/df', host=host)

    # CONTAINER

    def get_containers(self, host=None):
        return self.perform_request('/containers/json?all=true', host=host)

    def inspect_container(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}/json', host=host)

    def get_processes(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}/top', host=host)

    def get_logs(self, container_id, stdout=True, stderr=True, tail='all', host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        safe_tail = str(tail) if str(tail) == 'all' or str(tail).isdigit() else '100'
        path = f'/containers/{encoded}/logs?stdout={str(stdout).lower()}&stderr={str(stderr).lower()}&tail={safe_tail}'
        response, status_code = self.perform_request(path, host=host)
        if hasattr(response, 'content') and status_code in range(200, 300):
            return self._parse_multiplexed_logs(response.content), status_code
        return response, status_code

    def _parse_multiplexed_logs(self, data: bytes):
        if not data:
            return []
        is_multiplexed = (
            len(data) >= 8
            and data[0] in (0, 1, 2)
            and data[1:4] == b'\x00\x00\x00'
            and 8 + struct.unpack('>I', data[4:8])[0] <= len(data)
        )
        if not is_multiplexed:
            return [{'type': 'stdout', 'message': data.decode('utf-8', errors='replace')}]

        frames, _ = _demux_frames(data)
        messages = []
        for stream_type, payload in frames:
            message_type = 'stdout' if stream_type == 1 else ('stderr' if stream_type == 2 else 'unknown')
            messages.append({'type': message_type, 'message': payload.decode('utf-8', errors='replace')})
        return messages

    def restart_container(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}/restart', method='POST', host=host)

    def start_container(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}/start', method='POST', host=host)

    def stop_container(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}/stop', method='POST', host=host)

    def delete_container(self, container_id, host=None):
        encoded = _encode_id(container_id)
        if not encoded:
            return "Invalid container ID", 400
        return self.perform_request(f'/containers/{encoded}', method='DELETE', host=host)

    def create_container(self, image, name=None, port_bindings=None, env=None, restart_policy='no', network=None, host=None):
        if not isinstance(image, str) or not image.strip() or any(ch.isspace() or ord(ch) < 32 for ch in image):
            return "Invalid image reference", 400

        params = None
        if name:
            if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]*$', name):
                return "Invalid container name", 400
            params = {'name': name}

        policy_name = restart_policy if restart_policy in ('no', 'always', 'unless-stopped', 'on-failure') else 'no'
        host_config: dict[str, object] = {'RestartPolicy': {'Name': policy_name}}
        if network:
            if not isinstance(network, str) or any(ch.isspace() or ord(ch) < 32 for ch in network):
                return "Invalid network name", 400
            host_config['NetworkMode'] = network.strip()

        payload: dict[str, object] = {'Image': image.strip(), 'HostConfig': host_config}

        if env:
            payload['Env'] = env
        if port_bindings:
            payload['ExposedPorts'] = {c_port: {} for c_port in port_bindings}
            host_config['PortBindings'] = port_bindings

        return self.perform_request('/containers/create', method='POST', payload=payload, params=params, host=host)

    def prune_containers(self, filters=None, host=None):
        params = {'filters': json.dumps(filters)} if filters else None
        return self.perform_request('/containers/prune', method='POST', params=params, host=host)

    # IMAGE

    def get_images(self, host=None):
        return self.perform_request('/images/json', host=host)

    def inspect_image(self, image_id, host=None):
        encoded = _encode_id(image_id)
        if not encoded:
            return "Invalid image ID", 400
        return self.perform_request(f'/images/{encoded}/json', host=host)

    def delete_image(self, image_id, host=None):
        encoded = _encode_id(image_id)
        if not encoded:
            return "Invalid image ID", 400
        return self.perform_request(f'/images/{encoded}', method='DELETE', host=host)

    def prune_images(self, params=None, host=None):
        return self.perform_request('/images/prune', method='POST', params=params, host=host)

    def pull_image(self, image_ref, host=None):
        if not isinstance(image_ref, str) or not image_ref.strip() or any(ch.isspace() or ord(ch) < 32 for ch in image_ref):
            return "Invalid image reference", 400
        return self.perform_request(
            '/images/create',
            method='POST',
            params={'fromImage': image_ref.strip()},
            host=host,
            timeout=180,
        )

    def prune_build_cache(self, host=None):
        return self.perform_request('/build/prune', method='POST', host=host)

    # VOLUME

    def get_volumes(self, host=None):
        return self.perform_request('/volumes', host=host)

    def inspect_volume(self, volume_id, host=None):
        encoded = _encode_id(volume_id)
        if not encoded:
            return "Invalid volume ID", 400
        return self.perform_request(f'/volumes/{encoded}', host=host)

    def create_volume(self, name, driver='local', host=None):
        if not isinstance(name, str) or not name.strip() or any(ch.isspace() or ord(ch) < 32 for ch in name):
            return "Invalid volume name", 400
        return self.perform_request(
            '/volumes/create',
            method='POST',
            payload={'Name': name.strip(), 'Driver': (driver or 'local').strip()},
            host=host,
        )

    def delete_volume(self, volume_id, host=None):
        encoded = _encode_id(volume_id)
        if not encoded:
            return "Invalid volume ID", 400
        return self.perform_request(f'/volumes/{encoded}', method='DELETE', host=host)

    def prune_volumes(self, host=None):
        return self.perform_request('/volumes/prune', method='POST', host=host)

    # NETWORK

    def get_networks(self, host=None):
        return self.perform_request('/networks', host=host)

    def inspect_network(self, network_id, host=None):
        encoded = _encode_id(network_id)
        if not encoded:
            return "Invalid network ID", 400
        return self.perform_request(f'/networks/{encoded}', host=host)

    def create_network(self, name, driver='bridge', internal=False, host=None):
        if not isinstance(name, str) or not name.strip() or any(ch.isspace() or ord(ch) < 32 for ch in name):
            return "Invalid network name", 400
        return self.perform_request(
            '/networks/create',
            method='POST',
            payload={
                'Name': name.strip(),
                'Driver': (driver or 'bridge').strip(),
                'Internal': bool(internal),
            },
            host=host,
        )

    def delete_network(self, network_id, host=None):
        encoded = _encode_id(network_id)
        if not encoded:
            return "Invalid network ID", 400
        return self.perform_request(f'/networks/{encoded}', method='DELETE', host=host)

    def prune_networks(self, host=None):
        return self.perform_request('/networks/prune', method='POST', host=host)
