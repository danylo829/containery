from datetime import datetime, timezone
from hashlib import sha256
import math
from urllib.parse import urljoin, urlparse


_MAX_PER_PAGE = 200
_FORBIDDEN_CSS_URL_CHARS = ("'", '"', '\\', '(', ')', '<', '>', ';', '\r', '\n')
_SENSITIVE_ENV_TOKENS = ('PASS', 'SECRET', 'TOKEN', 'KEY', 'AUTH', 'CREDENTIAL', 'PRIVATE')


def is_sensitive_env_key(key: str) -> bool:
    upper = (key or '').upper()
    return any(tok in upper for tok in _SENSITIVE_ENV_TOKENS)


def format_docker_timestamp(timestamp):
    if not timestamp:
        return "unknown"
    dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return dt.strftime("%H:%M %d-%m-%Y")


def format_unix_timestamp(timestamp):
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def stable_hash(value):
    return int(sha256(value.encode()).hexdigest(), 16) % (10**8)


def is_safe_url(target: str, host_url: str) -> bool:
    if not isinstance(target, str) or not target:
        return False
    if target != target.strip() or '\\' in target:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in target):
        return False
    ref_url = urlparse(host_url)
    test_url = urlparse(urljoin(host_url, target))
    return test_url.scheme in ('http', 'https') and ref_url.netloc == test_url.netloc


def is_safe_http_url(url: str) -> bool:
    if not isinstance(url, str) or not url:
        return False
    if url != url.strip() or any(ch in url for ch in _FORBIDDEN_CSS_URL_CHARS):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)


def bytes_to_human_readable(num_bytes):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB', 'PB']:
        if num_bytes < 1024.0:
            return f"{num_bytes:.2f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} PB"


_GRADIENTS = {
    #              light variant                                    dark variant
    'aurora':   ('linear-gradient(135deg,#c9d6ff,#e2e2e2)',         'linear-gradient(135deg,#0f0c29,#302b63,#24243e)'),
    'ocean':    ('linear-gradient(135deg,#b2d8f7,#d6eaf8,#e8f5fe)', 'linear-gradient(135deg,#0f2027,#203a43,#2c5364)'),
    'midnight': ('linear-gradient(135deg,#e0e0e0,#f5f5f5)',         'linear-gradient(135deg,#232526,#414345)'),
    'peach':    ('linear-gradient(135deg,#ffecd2,#fcb69f)',         'linear-gradient(135deg,#3a1c71,#d76d77,#ffaf7b)'),
    'mist':     ('linear-gradient(135deg,#e0eafc,#cfdef3)',         'linear-gradient(135deg,#1a2a3a,#2d4a6e,#3a6186)'),
}

_IMAGES = {
    'mountains': '/static/images/wallpaper.jpg',
    'forest':    '/static/images/forest.jpg',
    'space':     '/static/images/space.jpg',
}


def glass_background_css(bg: str, theme: str, custom_url: str = '') -> str:
    """Return CSS rule text setting body.glass background."""
    if not bg:
        return ''

    if bg.startswith('image:'):
        path = _IMAGES.get(bg[len('image:'):])
        if path:
            return f"body.glass{{background-image:url('{path}')}}"

    if bg.startswith('gradient:'):
        pair = _GRADIENTS.get(bg[len('gradient:'):])
        if pair:
            light, dark = pair
            if theme in ('dark', 'dark_mixed'):
                return f"body.glass{{background-image:{dark}}}"
            if theme == 'light':
                return f"body.glass{{background-image:{light}}}"
            return (
                f"body.glass{{background-image:{light}}}"
                f"@media(prefers-color-scheme:dark){{body.glass{{background-image:{dark}}}}}"
            )

    if bg == 'custom' and is_safe_http_url(custom_url):
        return f"body.glass{{background-image:url('{custom_url}')}}"

    return ''


def _parse_int_arg(raw, default: int, minimum: int = 1, maximum=None) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    if val < minimum:
        return default
    if maximum is not None and val > maximum:
        return maximum
    return val


def _get_field(item, field: str):
    return item.get(field) if isinstance(item, dict) else getattr(item, field, None)


def _filter_items(items, search_val: str, search_fields):
    if not search_val or not search_fields:
        return items
    return [
        item for item in items
        if any(
            (val := _get_field(item, field)) is not None and search_val in str(val).lower()
            for field in search_fields
        )
    ]


def _sort_items(items, sort_col: str, reverse: bool):
    if not sort_col:
        return items

    def sort_key(item):
        val = _get_field(item, sort_col)
        if val is None:
            return (2, 0, '')
        if isinstance(val, bool):
            return (0, int(val), '')
        if isinstance(val, (int, float)):
            return (0, val, '')
        return (1, 0, str(val).lower())

    return sorted(items, key=sort_key, reverse=reverse)


def paginate_and_sort_list(items, request, search_fields=None, default_sort=None, reverse=False):
    """Sort, filter, and paginate a list of dicts or objects from request args."""
    search_val = request.args.get('search', '').lower()
    sort_col = request.args.get('sort_col', default_sort)
    sort_dir = request.args.get('sort_dir', 'desc' if reverse else 'asc')

    page = _parse_int_arg(request.args.get('page', 1), default=1)
    per_page = _parse_int_arg(request.args.get('per_page', 15), default=15, maximum=_MAX_PER_PAGE)

    items = _filter_items(items, search_val, search_fields)
    items = _sort_items(items, sort_col, sort_dir == 'desc')

    total_items = len(items)
    total_pages = max(1, math.ceil(total_items / per_page))
    page = min(page, total_pages)

    start = (page - 1) * per_page
    paginated_items = items[start:start + per_page]

    pagination_info = {
        'page': page,
        'per_page': per_page,
        'total_pages': total_pages,
        'total_items': total_items,
        'search': search_val,
        'sort_col': sort_col,
        'sort_dir': sort_dir,
    }
    return paginated_items, pagination_info
