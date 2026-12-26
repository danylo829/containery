from functools import wraps
from flask import render_template, jsonify, request
from flask_login import current_user


def permission(*required_permissions):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or not all(
                current_user.has_permission(p) for p in required_permissions
            ):
                message = 'You do not have the necessary permission.'
                code = 403
                if request.accept_mimetypes.best == 'application/json':
                    return jsonify({'error': 'Forbidden', 'message': message}), code
                return render_template('error.html', message=message, code=code), code

            return f(*args, **kwargs)
        return decorated_function
    return decorator
