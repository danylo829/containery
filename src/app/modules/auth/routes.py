from collections import defaultdict, deque
import time

from flask import flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from app.core.db import db
from app.lib.common import is_safe_url
from app.modules.settings.models import GlobalSettings
from app.modules.user.models import User

from . import auth
from .forms import AdminSetupForm, LoginForm
from .helpers import create_admin_role

_DUMMY_PASSWORD_HASH = generate_password_hash('__dummy_timing_mitigation__')
_LOGIN_MAX_ATTEMPTS = 10
_LOGIN_WINDOW_SECONDS = 300
_failed_logins = defaultdict(deque)


def _rate_limit_key(username: str) -> tuple[str, str]:
    return (request.remote_addr or 'unknown', username.lower())


def _is_rate_limited(key) -> bool:
    now = time.monotonic()
    attempts = _failed_logins[key]
    while attempts and now - attempts[0] > _LOGIN_WINDOW_SECONDS:
        attempts.popleft()
    return len(attempts) >= _LOGIN_MAX_ATTEMPTS


def _record_failed_login(key):
    _failed_logins[key].append(time.monotonic())


def _clear_failed_logins(key):
    _failed_logins.pop(key, None)


@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard.index'))
    if not User.query.first():
        return redirect(url_for('auth.install'))

    form = LoginForm()
    next_page = request.args.get('next')

    if form.validate_on_submit():
        username = str(form.username.data).strip()
        password = form.password.data
        key = _rate_limit_key(username)

        if _is_rate_limited(key):
            flash('Too many failed login attempts. Please wait and try again.', 'error')
            return render_template('login.html', form=form, next=next_page), 429

        user = User.query.filter_by(username=username).first()
        if user is None:
            check_password_hash(_DUMMY_PASSWORD_HASH, password)
            valid = False
        else:
            valid = user.check_password(password)

        if valid:
            _clear_failed_logins(key)
            session.clear()
            login_user(user)
            session.permanent = True

            if next_page and is_safe_url(next_page, request.host_url):
                return redirect(next_page)
            return redirect(url_for('main.dashboard.index'))

        _record_failed_login(key)
        flash('Invalid username or password', 'error')

    return render_template('login.html', form=form, next=next_page)


@auth.route('/install', methods=['GET', 'POST'])
def install():
    if User.query.first():
        return redirect(url_for('auth.login'))

    password_min_length = int(GlobalSettings.get_setting('password_min_length'))
    form = AdminSetupForm(min_length=password_min_length)

    if form.validate_on_submit():
        username = str(form.username.data).strip()
        password = str(form.password.data)

        if len(password) < password_min_length:
            return redirect(url_for('auth.install'))

        try:
            if User.query.first():
                return redirect(url_for('auth.login'))

            user = User.create_user(
                username=username,
                password=password,
                name=str(form.name.data).strip() if form.name.data else None,
                email=str(form.email.data).strip() if form.email.data else None,
                commit=False,
            )
            if not isinstance(user, User):
                db.session.rollback()
                flash('User creation failed. Please try again.', 'error')
                return redirect(url_for('auth.install'))

            admin_role = create_admin_role(commit=False)
            db.session.flush()
            user.assign_role(admin_role, commit=False)
            db.session.commit()

            flash('Admin user created successfully.', 'success')
            return redirect(url_for('auth.login'))
        except Exception:
            db.session.rollback()
            flash('Failed to complete installation. Please try again.', 'error')

    return render_template('install.html', form=form)


@auth.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('auth.login'))
