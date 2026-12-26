from flask import jsonify, render_template, request
from flask_login import current_user


def _render_error(code: int, message: str):
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'error': message, 'message': message}), code
    template = 'error.html' if current_user.is_authenticated else 'error_unauthenticated.html'
    return render_template(template, code=code, message=message), code


def page_not_found(e):
    return _render_error(404, 'Page not found.')


def internal_server_error(e):
    return _render_error(500, 'Internal server error.')


def bad_request(e):
    return _render_error(400, 'Bad request.')


def csrf_error(e):
    return _render_error(400, 'Invalid or missing CSRF token.')
