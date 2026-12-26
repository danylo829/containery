from os import getenv
import secrets


def env_bool(name: str, default: bool = False) -> bool:
    raw = getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on', 't')


class Config:
    SECRET_KEY = getenv('SECRET_KEY', secrets.token_hex(32))
    WTF_CSRF_SECRET_KEY = getenv('WTF_CSRF_SECRET_KEY', getenv('CSRF_SECRET_KEY', secrets.token_hex(32)))
    SQLALCHEMY_DATABASE_URI = getenv('SQLALCHEMY_DATABASE_URI', 'sqlite:////containery_data/containery.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = env_bool('SQLALCHEMY_TRACK_MODIFICATIONS', False)
    DEBUG = env_bool('DEBUG', False)
    DOCKER_SOCKET_PATH = getenv('DOCKER_SOCKET_PATH', '/var/run/docker.sock')
    VERSION = getenv('CONTAINERY_VERSION', '0.1.0-dev')
    ALLOW_SELF_EXEC = env_bool('ALLOW_SELF_EXEC', env_bool('CONTAINERY_ALLOW_SELF_EXEC', False))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', False)
