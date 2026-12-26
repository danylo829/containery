import posixpath
from urllib.parse import urlparse

from app.core.db import db


def validate_docker_host_url(url: str) -> tuple[bool, str]:
    if not isinstance(url, str):
        return False, 'URL must be a string.'
    url = url.strip()
    if not url or any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in url):
        return False, 'Invalid Docker host URL.'

    if url.startswith('unix://'):
        sock_path = url[len('unix://'):]
        if not sock_path.startswith('/') or '..' in sock_path.split('/'):
            return False, 'Unix socket path must be absolute without traversal.'
        normalized = posixpath.normpath(sock_path)
        if not normalized.endswith('.sock') and not normalized.startswith(('/var/run/', '/run/')):
            return False, 'Unix socket must be a .sock file under /var/run/ or /run/.'
        return True, ''

    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        return False, 'Docker host URL must use http://, https://, or unix://.'
    if not parsed.hostname:
        return False, 'Docker host URL must include a hostname.'
    if parsed.username or parsed.password:
        return False, 'Credentials in Docker host URL are not allowed.'
    return True, ''


class DockerHost(db.Model):
    __tablename__ = 'stg_docker_hosts'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), unique=True, nullable=False)
    url = db.Column(db.String(255), unique=True, nullable=False)
    enabled = db.Column(db.Boolean, default=True)

    @property
    def scheme(self):
        if self.url.startswith('unix://'):
            return 'unix'
        return urlparse(self.url).scheme

    @property
    def address(self):
        if self.scheme == 'unix':
            return self.url.replace('unix://', '', 1)
        parsed = urlparse(self.url)
        default_port = 443 if parsed.scheme == 'https' else 80
        return (parsed.hostname, parsed.port or default_port)

    @classmethod
    def add(cls, name, url, enabled=True):
        try:
            host = cls(name=name, url=url, enabled=enabled)
            db.session.add(host)
            db.session.commit()
            return host
        except Exception:
            db.session.rollback()
            raise

    def delete(self):
        try:
            db.session.delete(self)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    def edit(self, name=None, url=None, enabled=None):
        try:
            if name is not None:
                self.name = name
            if url is not None:
                self.url = url
            if enabled is not None:
                self.enabled = bool(enabled)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    @classmethod
    def migrate(cls, url):
        if cls.query.first() is None:
            if url.startswith('/'):
                url = f'unix://{url}'
            cls.add(name='Default', url=url)


class GlobalSettings(db.Model):
    __tablename__ = 'stg_global_settings'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(150), unique=True, nullable=False)
    value = db.Column(db.String(150), nullable=False)

    defaults = {
        'dashboard_refresh_interval': 5,
        'session_timeout': 1800,
        'password_min_length': 8,
        'latest_version': '',
        'latest_version_checked_at': '',
    }

    @classmethod
    def get_setting(cls, key):
        if key not in cls.defaults:
            raise KeyError(f"The setting '{key}' is not defined in defaults.")

        try:
            setting = cls.query.filter_by(key=key).first()
            return setting.value if setting else cls.defaults[key]
        except Exception as e:
            raise RuntimeError(f"Database error while retrieving setting '{key}': {e}") from e

    @classmethod
    def set_setting(cls, key, value):
        if key not in cls.defaults:
            raise KeyError(f"The setting '{key}' is not defined in defaults.")

        try:
            setting = cls.query.filter_by(key=key).first()
            if setting:
                setting.value = str(value)
            else:
                setting = cls(key=key, value=str(value))
                db.session.add(setting)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Database error while setting '{key}': {e}") from e

    @classmethod
    def delete_setting(cls, key):
        if key not in cls.defaults:
            raise KeyError(f"The setting '{key}' is not defined in defaults.")

        try:
            setting = cls.query.filter_by(key=key).first()
            if setting:
                db.session.delete(setting)
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Database error while deleting setting '{key}': {e}") from e
