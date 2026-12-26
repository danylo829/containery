from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.core.decorators import permission
from app.modules.settings import settings
from app.modules.settings.forms import GlobalSettingsForm
from app.modules.settings.models import GlobalSettings
from app.modules.user.models import Permissions


@settings.route('', methods=['GET', 'POST'])
@permission(Permissions.GLOBAL_SETTINGS_VIEW)
def get_list():
    form = GlobalSettingsForm()

    if request.method == 'POST' and not current_user.has_permission(Permissions.GLOBAL_SETTINGS_EDIT):
        return render_template('error.html', message='You do not have the necessary permission.', code=403), 403

    if request.method == 'GET':
        for field_name, field in form._fields.items():
            if field_name in GlobalSettings.defaults:
                field.data = GlobalSettings.get_setting(field_name)

    if form.validate_on_submit():
        for field_name, field in form._fields.items():
            if field_name in GlobalSettings.defaults:
                try:
                    GlobalSettings.set_setting(field_name, field.data)
                except (ValueError, KeyError, RuntimeError):
                    flash(f"Failed to update {field_name}.", "error")

        flash("Settings have been saved successfully!", "success")
        return redirect(url_for('settings.get_list'))

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Settings", "url": None},
    ]
    return render_template(
        'settings/table.html',
        breadcrumbs=breadcrumbs,
        page_title='Global settings',
        form=form,
    )


@settings.route('/update', methods=['POST'])
@permission(Permissions.GLOBAL_SETTINGS_EDIT)
def update_setting():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or len(data) != 1:
        return jsonify({'error': "Invalid request data"}), 400

    field_name = next(iter(data))
    field_value = data[field_name]

    if field_name not in GlobalSettings.defaults:
        return jsonify({'error': f"Field '{field_name}' not found"}), 400

    form = GlobalSettingsForm()
    if field_name not in form._fields:
        return jsonify({'error': f"Field '{field_name}' is not editable"}), 400

    field = form[field_name]
    field.process_formdata([] if field_value is None else [str(field_value)])

    if not field.validate(form):
        return jsonify({'error': field.errors[0]}), 400

    try:
        GlobalSettings.set_setting(field_name, field.data)
        return jsonify({'message': f"{field.label.text} updated successfully"}), 200
    except Exception:
        return jsonify({'error': "An unexpected error occurred"}), 500


@settings.route('/reset', methods=['POST'])
@permission(Permissions.GLOBAL_SETTINGS_EDIT)
def reset_setting():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': "Invalid request data."}), 400

    field_name = data.get('field_name')
    if not field_name:
        return jsonify({'error': "Field name is required."}), 400

    try:
        GlobalSettings.delete_setting(field_name)
        return jsonify({'message': f"Setting '{field_name}' reset to default."}), 200
    except KeyError:
        return jsonify({'error': f"Setting '{field_name}' is not a valid setting key."}), 400
    except Exception:
        return jsonify({'error': "An unexpected error occurred."}), 500
