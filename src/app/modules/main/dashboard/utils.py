import time

from flask import session
from packaging import version
import requests

from app.config import Config
from app.modules.settings.models import GlobalSettings

GITHUB_API_URL = "https://api.github.com/repos/danylo829/containery/releases/latest"
CHECK_INTERVAL_MINUTES = 60


def validate_version(ver: str) -> bool:
    if not ver:
        return False
    try:
        version.parse(str(ver))
        return True
    except Exception:
        return False


def fetch_latest_version() -> str:
    try:
        response = requests.get(GITHUB_API_URL, timeout=5)
        if response.status_code == 200:
            tag_name = response.json().get("tag_name", "")
            return str(tag_name).lstrip("v")
    except Exception:
        pass
    return ""


def check_for_update() -> tuple[str, bool]:
    if not validate_version(Config.VERSION):
        return "unknown", False

    latest_version = GlobalSettings.get_setting('latest_version')
    last_checked_ts = GlobalSettings.get_setting('latest_version_checked_at')
    try:
        last_checked = float(last_checked_ts) if last_checked_ts else None
    except (TypeError, ValueError):
        last_checked = None

    now_ts = time.time()
    should_check = not last_checked or (now_ts - last_checked) > CHECK_INTERVAL_MINUTES * 60

    if should_check:
        fetched_version = fetch_latest_version()
        GlobalSettings.set_setting('latest_version_checked_at', str(now_ts))
        if fetched_version and validate_version(fetched_version):
            latest_version = fetched_version
            GlobalSettings.set_setting('latest_version', latest_version)

    show_update_notification = (
        bool(latest_version)
        and validate_version(latest_version)
        and version.parse(Config.VERSION) < version.parse(str(latest_version))
        and not session.get('dismiss_update_notification', False)
    )

    return str(latest_version or "unknown"), bool(show_update_notification)
