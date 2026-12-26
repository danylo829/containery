import struct
import unittest
from unittest.mock import MagicMock, patch

from app.core.db import db
from app.core.decorators import permission
from app.lib.common import (
    format_unix_timestamp,
    glass_background_css,
    is_safe_http_url,
    is_safe_url,
    paginate_and_sort_list,
)
from app.lib.docker import Docker
from app.lib.hosts import extract_docker_error, parse_host_ids
from app.modules.main.container.helpers import is_self_container
from app.modules.settings.models import DockerHost, GlobalSettings
from app.modules.user.models import Permissions, PersonalSettings, Role, User

from tests.base import ContaineryTestCase


class TestCommonUtilities(unittest.TestCase):
    def test_is_safe_url_blocks_open_redirects(self):
        host = 'http://localhost:5000/'
        self.assertTrue(is_safe_url('/dashboard/', host))
        self.assertTrue(is_safe_url('/container/list?page=2', host))
        self.assertFalse(is_safe_url('http://evil.com/phish', host))
        self.assertFalse(is_safe_url('//evil.com', host))
        self.assertFalse(is_safe_url('/\\evil.com', host))
        self.assertFalse(is_safe_url('\\\tevil.com', host))
        self.assertFalse(is_safe_url('', host))
        self.assertFalse(is_safe_url('https://localhost:5000/foo\r\nbar', host))

    def test_glass_background_css_rejects_css_injection(self):
        self.assertFalse(is_safe_http_url("javascript:alert(1)"))
        self.assertFalse(is_safe_http_url("https://example.com/a.jpg\\"))
        self.assertFalse(is_safe_http_url("https://example.com/a.jpg');}body{color:red"))
        self.assertTrue(is_safe_http_url("https://example.com/bg.jpg?a=1&b=2"))

        self.assertEqual(glass_background_css('custom', 'dark', "javascript:alert(1)"), '')
        self.assertEqual(glass_background_css('custom', 'dark', "https://example.com/a.jpg\\"), '')
        css = glass_background_css('custom', 'dark', "https://example.com/bg.jpg?a=1&b=2")
        self.assertIn("https://example.com/bg.jpg?a=1&b=2", css)
        self.assertNotIn("&amp;", css)

    def test_format_unix_timestamp(self):
        self.assertEqual(format_unix_timestamp(0), '1970-01-01 00:00:00')

    def test_paginate_and_sort_numeric_and_caps_per_page(self):
        class FakeReq:
            def __init__(self, args):
                self.args = args

        items = [{'name': 'b', 'size': 10}, {'name': 'a', 'size': 2}, {'name': 'c', 'size': 100}]
        paged, info = paginate_and_sort_list(items, FakeReq({'sort_col': 'size', 'sort_dir': 'asc', 'per_page': '99999'}))
        self.assertEqual([i['size'] for i in paged], [2, 10, 100])
        self.assertLessEqual(info['per_page'], 200)


class TestDockerClient(unittest.TestCase):
    def test_parse_multiplexed_and_raw_tty_logs(self):
        d = Docker()
        raw_tty = b"hello world\nsecond line\n"
        self.assertEqual(d._parse_multiplexed_logs(raw_tty), [{'type': 'stdout', 'message': 'hello world\nsecond line\n'}])

        payload = b"stdout line\n"
        mux = bytes([1, 0, 0, 0]) + struct.pack('>I', len(payload)) + payload
        self.assertEqual(d._parse_multiplexed_logs(mux), [{'type': 'stdout', 'message': 'stdout line\n'}])

        truncated = bytes([1, 0, 0, 0, 0, 0])
        result = d._parse_multiplexed_logs(truncated)
        self.assertIsInstance(result, list)

    def test_encode_id_rejects_traversal_and_crlf(self):
        d = Docker()
        host = MagicMock(scheme='http', url='http://127.0.0.1:2375')
        for bad_id in ('../info', 'abc\r\nHost: evil', '', 'foo/../../bar'):
            resp, code = d.inspect_container(bad_id, host=host)
            self.assertEqual(code, 400, f"Expected 400 for {bad_id!r}, got {code} ({resp})")

    def test_resize_exec_uses_session_exec_id_and_validates_dims(self):
        d = Docker()
        d.exec_sessions['sid1'] = {
            'socket': MagicMock(),
            'exec_id': 'a' * 64,
            'host': MagicMock(scheme='unix', url='unix:///var/run/docker.sock'),
        }
        with patch.object(d, 'perform_request', return_value=(MagicMock(), 200)) as mock_req:
            d.resize_exec('sid1', 80, 24)
            called_path = mock_req.call_args[0][0]
            self.assertIn('a' * 64, called_path)
            self.assertIn('h=24', called_path)
            self.assertIn('w=80', called_path)

        _, code = d.resize_exec('sid1', '80&x=1', 24)
        self.assertEqual(code, 400)


class TestHostsHelpers(unittest.TestCase):
    def test_parse_host_ids_ignores_invalid(self):
        self.assertEqual(parse_host_ids('1, 2, abc, , 3'), [1, 2, 3])
        self.assertEqual(parse_host_ids(None), [])
        self.assertEqual(parse_host_ids(''), [])

    def test_extract_docker_error(self):
        r = MagicMock(text='{"message": "No such container"}')
        self.assertEqual(extract_docker_error(r), 'No such container')
        r2 = MagicMock(text='plain error')
        self.assertEqual(extract_docker_error(r2), 'plain error')


class TestAuthAndRbac(ContaineryTestCase):
    def test_logout_rejects_get_and_allows_post(self):
        user = self.create_admin()
        self.login_as(user)
        resp_get = self.client.get('/auth/logout')
        self.assertEqual(resp_get.status_code, 405)

        token = self.get_csrf_token('/user/profile')
        resp_post = self.client.post('/auth/logout', data={'csrf_token': token})
        self.assertIn(resp_post.status_code, (302, 303))

    def test_login_clears_previous_session(self):
        self.create_admin('admin', 'Password123!')
        with self.client.session_transaction() as sess:
            sess['stale_key'] = 'attacker_value'

        token = self.get_csrf_token('/auth/login')
        resp = self.client.post('/auth/login', data={
            'csrf_token': token,
            'username': 'admin',
            'password': 'Password123!',
        })
        self.assertEqual(resp.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertNotIn('stale_key', sess)

    def test_dashboard_prune_requires_delete_permissions(self):
        self.create_admin()
        low_role = self.create_role('viewer', [Permissions.CONTAINER_VIEW_LIST])
        low_user = self.create_user('viewer', role=low_role)
        self.login_as(low_user)

        token = self.get_csrf_token('/user/profile')
        resp = self.client.post('/dashboard/api/prune', headers={'X-CSRFToken': token, 'Accept': 'application/json'})
        self.assertEqual(resp.status_code, 403)

    def test_permission_decorator_handles_anonymous(self):
        with self.app.test_request_context('/test', headers={'Accept': 'application/json'}):
            @permission(Permissions.USER_VIEW_LIST)
            def view():
                return 'ok'

            body, code = view()
            self.assertEqual(code, 403)

    def test_privilege_escalation_blocked_on_user_and_role(self):
        admin = self.create_admin()
        admin_role = Role.query.filter_by(name='admin').first()

        mgr_role = self.create_role('manager', [
            Permissions.USER_VIEW_LIST,
            Permissions.USER_VIEW_PROFILE,
            Permissions.USER_EDIT,
            Permissions.USER_ADD,
            Permissions.USER_DELETE,
            Permissions.ROLE_VIEW_LIST,
            Permissions.ROLE_VIEW,
            Permissions.ROLE_EDIT,
            Permissions.ROLE_ADD,
        ])
        mgr = self.create_user('manager', role=mgr_role)
        self.login_as(mgr)

        # Cannot reset admin password
        token = self.get_csrf_token(f'/user?id={admin.id}')
        self.client.post(f'/user?id={admin.id}', data={
            'csrf_token': token,
            'new_password': 'HackedPassword123!',
            'confirm_new_password': 'HackedPassword123!',
            'submit_user_password': 'Change Password',
        })
        self.assertTrue(db.session.get(User, admin.id).check_password('Password123!'))

        # Cannot delete self
        resp = self.client.delete(f'/user/delete?id={mgr.id}', headers={'X-CSRFToken': token})
        self.assertEqual(resp.status_code, 400)

        # Cannot delete admin
        resp_admin_del = self.client.delete(f'/user/delete?id={admin.id}', headers={'X-CSRFToken': token})
        self.assertEqual(resp_admin_del.status_code, 403)

        # Cannot assign admin role
        resp_assign = self.client.post(f'/user?id={mgr.id}', data={
            'csrf_token': token,
            'role': str(admin_role.id),
            'Add_role': 'Add',
        })
        self.assertNotIn(admin_role.id, [r.id for r in db.session.get(User, mgr.id).get_roles()])

    def test_personal_settings_default_copy(self):
        d1 = PersonalSettings.get_setting(999, 'container_list_columns', json_format=True)
        if not isinstance(d1, list):
            self.fail('Expected list default for container_list_columns')
        d1.append({'name': 'Injected', 'enabled': True})
        d2 = PersonalSettings.get_setting(999, 'container_list_columns', json_format=True)
        if not isinstance(d2, list):
            self.fail('Expected list default for container_list_columns')
        self.assertNotEqual(len(d1), len(d2))

    def test_csrf_error_returns_400_not_redirect(self):
        self.create_admin()
        resp = self.client.post('/auth/login', data={'username': 'admin', 'password': 'Password123!'})
        self.assertEqual(resp.status_code, 400)


class TestSettingsAndMain(ContaineryTestCase):
    def test_docker_host_url_validation(self):
        admin = self.create_admin()
        self.login_as(admin)
        token = self.get_csrf_token('/settings/docker-hosts')

        for bad_url in ('ftp://example.com', 'unix:///etc/passwd', 'http://user:pass@127.0.0.1:2375', 'file:///etc/shadow'):
            resp = self.client.post(
                '/settings/docker-hosts/test-connection',
                json={'url': bad_url},
                headers={'X-CSRFToken': token},
            )
            self.assertEqual(resp.status_code, 400, f"Expected 400 for {bad_url}")

    def test_settings_update_coerces_int_and_blocks_csrf_field(self):
        admin = self.create_admin()
        self.login_as(admin)
        token = self.get_csrf_token('/settings')

        resp_bad = self.client.post('/settings/update', json={'csrf_token': 'x'}, headers={'X-CSRFToken': token})
        self.assertEqual(resp_bad.status_code, 400)

        resp_ok = self.client.post(
            '/settings/update',
            json={'dashboard_refresh_interval': '12'},
            headers={'X-CSRFToken': token},
        )
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(str(GlobalSettings.get_setting('dashboard_refresh_interval')), '12')

        resp_reset = self.client.post(
            '/settings/reset',
            json={'field_name': 'dashboard_refresh_interval'},
            headers={'X-CSRFToken': token},
        )
        self.assertEqual(resp_reset.status_code, 200)

    def test_container_list_settings_requires_permission(self):
        self.create_admin()
        low_role = self.create_role('empty', [])
        low_user = self.create_user('empty', role=low_role)
        self.login_as(low_user)
        resp = self.client.get('/container/list/settings')
        self.assertEqual(resp.status_code, 403)

    def test_is_self_container_no_short_prefix_false_positive(self):
        self.assertTrue(is_self_container('containery'))
        self.assertFalse(is_self_container('c'))
        self.assertFalse(is_self_container('ab'))

    def test_container_api_blocks_self_stop_and_returns_json(self):
        admin = self.create_admin()
        self.login_as(admin)
        token = self.get_csrf_token('/user/profile')
        resp = self.client.post('/container/api/containery/stop', headers={'X-CSRFToken': token})
        self.assertEqual(resp.status_code, 403)

    def test_docker_host_https_default_port(self):
        h = DockerHost(name='tls', url='https://docker.internal')
        self.assertEqual(h.address, ('docker.internal', 443))
        h2 = DockerHost(name='plain', url='http://docker.internal')
        self.assertEqual(h2.address, ('docker.internal', 80))

    def test_dashboard_html_has_no_unsafe_interval(self):
        admin = self.create_admin()
        self.login_as(admin)
        with patch('app.modules.main.dashboard.utils.check_for_update', return_value=('unknown', False)):
            resp = self.client.get('/dashboard/')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('const intervalSeconds = 5;', html)
        self.assertIn('kpi-grid buttons', html)
        self.assertNotIn('kpi-sub', html)
        self.assertNotIn('kpi-value', html)
        self.assertIn('stat-table', html)
        self.assertNotIn('load-lbl', html)
        self.assertIn('cmd-palette-modal', html)
        self.assertNotIn('cpu-sparkline', html)
        self.assertLess(html.index('System Load'), html.index('kpi-grid'))

    def test_dashboard_usage_includes_disk_and_uptime(self):
        admin = self.create_admin()
        self.login_as(admin)
        resp = self.client.get('/dashboard/api/usage')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        for key in ('cpu', 'ram_percent', 'disk_percent', 'disk_used_gb', 'disk_total_gb', 'uptime_seconds', 'load_average'):
            self.assertIn(key, data)

    def test_container_api_logs_requires_permission_and_returns_json(self):
        self.create_admin()
        viewer_role = self.create_role('no_logs', [])
        viewer = self.create_user('no_logs', role=viewer_role)
        self.login_as(viewer)
        denied = self.client.get('/container/api/abc123def456/logs')
        self.assertEqual(denied.status_code, 403)

        admin = User.query.filter_by(username='admin').first()
        self.login_as(admin)
        fake_host = DockerHost(id=1, name='local', url='unix:///var/run/docker.sock', enabled=True)
        with patch('app.modules.main.container.api.routes.find_on_host', return_value=(fake_host, MagicMock())), \
             patch('app.modules.main.container.api.routes.docker.get_logs', return_value=([{'type': 'stdout', 'message': 'hi\n'}], 200)):
            resp = self.client.get('/container/api/abc123def456/logs?tail=50&stream=stdout')
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload['logs'], 'hi\n')
        self.assertEqual(payload['tail'], '50')
        self.assertEqual(payload['stream'], 'stdout')

    def test_container_info_masks_sensitive_env_vars(self):
        admin = self.create_admin()
        self.login_as(admin)
        fake_host = DockerHost(id=1, name='local', url='unix:///var/run/docker.sock', enabled=True)
        fake_inspect = MagicMock()
        fake_inspect.json.return_value = {
            'Id': 'abcdef1234567890',
            'Name': '/demo',
            'Created': '2026-01-01T00:00:00Z',
            'Image': 'sha256:123',
            'State': {'Status': 'running'},
            'HostConfig': {'RestartPolicy': {'Name': 'always'}},
            'Config': {
                'Image': 'nginx:latest',
                'Env': ['DB_PASSWORD=supersecretvalue', 'APP_MODE=prod'],
                'Labels': {},
            },
            'Mounts': [],
            'NetworkSettings': {'Networks': {}, 'Ports': {}},
        }
        with patch('app.modules.main.container.routes.container.find_on_host', return_value=(fake_host, fake_inspect)):
            resp = self.client.get('/container/abcdef1234567890')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('••••••••', html)
        self.assertIn('secret-toggle-btn', html)
        self.assertIn('copy-id-pill', html)
        self.assertIn('json-icon', html)
        self.assertIn('APP_MODE', html)
        self.assertIn('prod', html)

    def test_container_list_state_filter_and_counts(self):
        admin = self.create_admin()
        self.login_as(admin)
        host = self.create_host('local', 'unix:///var/run/docker.sock', True)
        fake_resp = MagicMock()
        fake_resp.json.return_value = [
            {'Id': '111111111111', 'Names': ['/web'], 'State': 'running', 'Status': 'Up 2m', 'Created': 1700000000, 'Image': 'nginx', 'ImageID': 'sha256:a', 'Labels': {}, 'Ports': []},
            {'Id': '222222222222', 'Names': ['/job'], 'State': 'exited', 'Status': 'Exited (0)', 'Created': 1700000000, 'Image': 'alpine', 'ImageID': 'sha256:b', 'Labels': {}, 'Ports': []},
        ]
        with patch('app.modules.main.container.routes.list.fetch_host_resources', return_value=(fake_resp.json.return_value, [host], [])):
            resp_all = self.client.get('/container/list')
            html_all = resp_all.get_data(as_text=True)
            self.assertEqual(resp_all.status_code, 200)
            self.assertIn('All (2)', html_all)
            self.assertIn('Running (1)', html_all)
            self.assertIn('Stopped (1)', html_all)

            resp_run = self.client.get('/container/list?state=running')
            html_run = resp_run.get_data(as_text=True)
            self.assertIn('web', html_run)
            self.assertNotIn('Exited (0)', html_run)

    def test_image_info_untagged_and_secret_masking(self):
        admin = self.create_admin()
        self.login_as(admin)
        host = self.create_host('local', 'unix:///var/run/docker.sock', True)
        fake_inspect = MagicMock()
        fake_inspect.json.return_value = {
            'Id': 'sha256:abcdef1234567890',
            'Architecture': 'amd64',
            'Os': 'linux',
            'Size': 1048576,
            'RepoTags': [],
            'Config': {'Env': ['API_TOKEN=topsecret'], 'Cmd': ['nginx', '-g', 'daemon off;']},
        }
        with patch('app.modules.main.image.routes.find_on_host', return_value=(host, fake_inspect)):
            resp = self.client.get('/image/sha256:abcdef1234567890')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Unnamed Image', html)
        self.assertIn('copy-id-pill', html)
        self.assertIn('••••••••', html)
        self.assertNotIn('topsecret<', html)

    def test_network_info_renders_bool_pills_and_copy_id(self):
        admin = self.create_admin()
        self.login_as(admin)
        host = self.create_host('local', 'unix:///var/run/docker.sock', True)
        fake_inspect = MagicMock()
        fake_inspect.json.return_value = {
            'Id': 'net1234567890abcdef',
            'Name': 'app-net',
            'Created': '2026-01-01T00:00:00Z',
            'Scope': 'local',
            'Driver': 'bridge',
            'EnableIPv6': False,
            'Internal': True,
            'Attachable': True,
            'Ingress': False,
            'IPAM': {'Config': [{'Subnet': '172.20.0.0/16'}]},
        }
        with patch('app.modules.main.network.routes.find_on_host', return_value=(host, fake_inspect)):
            resp = self.client.get('/network/net1234567890abcdef')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('copy-id-pill', html)
        self.assertIn('bool-pill yes', html)
        self.assertIn('bool-pill no', html)
        self.assertIn('172.20.0.0/16', html)

    def test_container_bulk_actions_and_inspect(self):
        admin = self.create_admin()
        self.login_as(admin)
        host = self.create_host('local', 'unix:///var/run/docker.sock', True)
        token = self.get_csrf_token('/user/profile')

        with patch('app.modules.main.container.api.routes.find_on_host', return_value=(host, MagicMock())), \
             patch('app.modules.main.container.api.routes.docker.stop_container', return_value=(MagicMock(), 204)):
            resp = self.client.post(
                '/container/api/bulk',
                json={'action': 'stop', 'ids': ['containery', 'abc123def456']},
                headers={'X-CSRFToken': token},
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['succeeded'], 1)
        self.assertEqual(data['failed'], 1)

        fake_inspect = MagicMock()
        fake_inspect.json.return_value = {'Id': 'abc123def456', 'Name': '/web'}
        with patch('app.modules.main.container.api.routes.find_on_host', return_value=(host, fake_inspect)):
            insp = self.client.get('/container/api/abc123def456/inspect')
        self.assertEqual(insp.status_code, 200)
        self.assertEqual(insp.get_json()['Name'], '/web')

    def test_pull_image_and_create_volume_network(self):
        admin = self.create_admin()
        self.login_as(admin)
        self.create_host('local', 'unix:///var/run/docker.sock', True)
        token = self.get_csrf_token('/user/profile')

        with patch('app.modules.main.image.api.routes.docker.pull_image', return_value=(MagicMock(), 200)):
            r_img = self.client.post('/image/api/pull', json={'image': 'nginx:alpine'}, headers={'X-CSRFToken': token})
        self.assertEqual(r_img.status_code, 200)

        with patch('app.modules.main.volume.api.routes.docker.create_volume', return_value=(MagicMock(), 201)):
            r_vol = self.client.post('/volume/api/create', json={'name': 'app_data', 'driver': 'local'}, headers={'X-CSRFToken': token})
        self.assertEqual(r_vol.status_code, 201)

        with patch('app.modules.main.network.api.routes.docker.create_network', return_value=(MagicMock(), 201)):
            r_net = self.client.post('/network/api/create', json={'name': 'app_net', 'driver': 'bridge', 'internal': True}, headers={'X-CSRFToken': token})
        self.assertEqual(r_net.status_code, 201)

    def test_run_container_create_and_validation(self):
        admin = self.create_admin()
        self.login_as(admin)
        self.create_host('local', 'unix:///var/run/docker.sock', True)
        token = self.get_csrf_token('/user/profile')

        bad_port = self.client.post(
            '/container/api/create',
            json={'image': 'nginx:alpine', 'ports': '99999:80'},
            headers={'X-CSRFToken': token},
        )
        self.assertEqual(bad_port.status_code, 400)

        fake_nets = MagicMock()
        fake_nets.json.return_value = [{'Name': 'app_net', 'Driver': 'bridge'}, {'Name': 'bridge', 'Driver': 'bridge'}]
        with patch('app.modules.main.container.api.routes.docker.get_networks', return_value=(fake_nets, 200)):
            net_resp = self.client.get('/container/api/networks')
        self.assertEqual(net_resp.status_code, 200)
        self.assertEqual([n['name'] for n in net_resp.get_json()['networks']], ['app_net', 'bridge'])

        fake_create = MagicMock()
        fake_create.json.return_value = {'Id': 'deadbeef1234567890'}
        with patch('app.modules.main.container.api.routes.docker.create_container', return_value=(fake_create, 201)) as mock_create, \
             patch('app.modules.main.container.api.routes.docker.start_container', return_value=(MagicMock(), 204)) as mock_start:
            resp = self.client.post(
                '/container/api/create',
                json={
                    'image': 'nginx:alpine',
                    'name': 'demo-web',
                    'ports': '8080:80, 8443:443/tcp',
                    'env': 'FOO=bar, BAZ=qux',
                    'network': 'app_net',
                    'restart_policy': 'unless-stopped',
                    'start': True,
                },
                headers={'X-CSRFToken': token},
            )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.get_json()['id'], 'deadbeef1234567890')
        mock_create.assert_called_once()
        mock_start.assert_called_once()
        kwargs = mock_create.call_args.kwargs
        self.assertEqual(kwargs['port_bindings'], {'80/tcp': [{'HostPort': '8080'}], '443/tcp': [{'HostPort': '8443'}]})
        self.assertEqual(kwargs['env'], ['FOO=bar', 'BAZ=qux'])
        self.assertEqual(kwargs['network'], 'app_net')

    def test_image_network_volume_bulk_delete(self):
        admin = self.create_admin()
        self.login_as(admin)
        host = self.create_host('local', 'unix:///var/run/docker.sock', True)
        token = self.get_csrf_token('/user/profile')

        for path, inspect_target, delete_target, ids in (
            ('/image/api/bulk', 'app.modules.main.image.api.routes.find_on_host', 'app.modules.main.image.api.routes.docker.delete_image', ['img1', 'img2']),
            ('/network/api/bulk', 'app.modules.main.network.api.routes.find_on_host', 'app.modules.main.network.api.routes.docker.delete_network', ['net1']),
            ('/volume/api/bulk', 'app.modules.main.volume.api.routes.find_on_host', 'app.modules.main.volume.api.routes.docker.delete_volume', ['vol1']),
        ):
            with patch('app.modules.main.helpers.find_on_host', return_value=(host, MagicMock())), \
                 patch(delete_target, return_value=(MagicMock(), 204)):
                resp = self.client.post(path, json={'action': 'delete', 'ids': ids}, headers={'X-CSRFToken': token})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get_json()['succeeded'], len(ids))

    def test_about_page_shows_instance_info_and_shortcuts(self):
        admin = self.create_admin()
        self.login_as(admin)
        self.create_host('local', 'unix:///var/run/docker.sock', True)
        resp = self.client.get('/about')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Instance', html)
        self.assertIn('Keyboard Shortcuts', html)
        self.assertIn('Documentation', html)
        self.assertIn('Report Issue', html)
