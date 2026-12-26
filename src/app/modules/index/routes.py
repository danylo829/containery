import platform

from flask import redirect, render_template, session, url_for
from flask_login import login_required

from app.config import Config
from app.modules.settings.models import DockerHost
from app.modules.user.models import User

from . import index


@index.route('/', methods=['GET'])
def root():
    if User.query.first():
        return redirect(url_for('auth.login'))
    return redirect(url_for('auth.install'))


@index.route('/ping', methods=['GET'])
def ping():
    return "pong", 200


@index.route('/toggle-sidebar', methods=['POST'])
@login_required
def toggle_sidebar():
    if session.get('sidebar_state') == 'closed':
        session['sidebar_state'] = 'open'
    else:
        session['sidebar_state'] = 'closed'

    return {'sidebar_state': session['sidebar_state']}, 200


@index.route('/about', methods=['GET'])
@login_required
def about():
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "About", "url": None},
    ]
    return render_template(
        'about.html',
        page_title='About',
        breadcrumbs=breadcrumbs,
        version=Config.VERSION,
        python_version=platform.python_version(),
        hosts_count=DockerHost.query.filter_by(enabled=True).count(),
        users_count=User.query.count(),
    )
