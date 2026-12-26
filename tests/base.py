import os
import re
import unittest

os.environ['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
os.environ['SECRET_KEY'] = 'test-secret-key'
os.environ['WTF_CSRF_SECRET_KEY'] = 'test-csrf-secret-key'

from app import ApplicationFactory
from app.core.db import db
from app.modules.user.models import Permissions, Role, User
from app.modules.settings.models import DockerHost


_CSRF_RE = re.compile(
    r'name="csrf_token"[^>]*value="([^"]+)"'
    r'|content="([^"]+)"[^>]*name="csrf-token"'
    r'|name="csrf-token"[^>]*content="([^"]+)"'
)

_SHARED_APP = None


def _get_shared_app():
    global _SHARED_APP
    if _SHARED_APP is None:
        factory = ApplicationFactory()
        app = factory.create_app()
        app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
            WTF_CSRF_ENABLED=True,
            SECRET_KEY='test-secret-key',
            WTF_CSRF_SECRET_KEY='test-csrf-secret-key',
        )
        _SHARED_APP = app
    return _SHARED_APP


def extract_csrf_token(html: str) -> str:
    match = _CSRF_RE.search(html)
    if not match:
        return ''
    return match.group(1) or match.group(2) or match.group(3) or ''


class ContaineryTestCase(unittest.TestCase):
    def setUp(self):
        self.app = _get_shared_app()
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.drop_all()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def create_role(self, name, permissions=()):
        role = Role.create_role(name)
        for perm in permissions:
            role.add_permission(int(perm))
        return role

    def create_user(self, username, password='Password123!', role=None):
        user = User.create_user(username=username, password=password, name=username, email=f'{username}@example.com')
        if role is not None:
            user.assign_role(role)
        return user

    def create_admin(self, username='admin', password='Password123!'):
        role = Role.query.filter_by(name='admin').first() or self.create_role('admin', list(Permissions))
        return self.create_user(username, password, role=role)

    def create_host(self, name='local', url='unix:///var/run/docker.sock', enabled=True):
        return DockerHost.add(name=name, url=url, enabled=enabled)

    def get_csrf_token(self, path='/auth/login'):
        resp = self.client.get(path)
        return extract_csrf_token(resp.get_data(as_text=True))

    def login_as(self, user):
        from flask import g
        g.pop('_login_user', None)
        with self.client.session_transaction() as sess:
            sess['_user_id'] = str(user.id)
            sess['_fresh'] = True
