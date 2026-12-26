from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.core.db import db
from app.core.decorators import permission
from app.lib.common import is_safe_http_url, paginate_and_sort_list
from app.modules.settings.models import GlobalSettings
from app.modules.user import user
from app.modules.user.forms import (
    AddUserForm,
    AddUserRoleForm,
    ChangeUserPasswordForm,
    EditProfileForm,
    PersonalSettingsForm,
)
from app.modules.user.models import Permissions, PersonalSettings, Role, User


@user.route('/profile', methods=['GET', 'POST'])
def profile():
    password_min_length = int(GlobalSettings.get_setting('password_min_length'))
    profile_form = EditProfileForm()
    settings_form = PersonalSettingsForm()

    if profile_form.submit.data and profile_form.validate_on_submit():
        new_password = profile_form.new_password.data
        if new_password:
            if not current_user.check_password(profile_form.current_password.data):
                flash('Current password is incorrect.', 'error')
                return redirect(url_for('user.profile'))
            if new_password != profile_form.confirm_new_password.data:
                flash('New passwords do not match.', 'error')
                return redirect(url_for('user.profile'))
            if len(new_password) < password_min_length:
                flash(f'Password must be at least {password_min_length} characters long.', 'error')
                return redirect(url_for('user.profile'))
            current_user.update_password(new_password, commit=False)
            flash('Password updated successfully!', 'success')

        current_user.name = profile_form.name.data
        current_user.email = profile_form.email.data
        db.session.commit()

        flash('Profile updated successfully!', 'success')
        return redirect(url_for('user.profile'))

    if settings_form.submit.data and settings_form.validate_on_submit():
        custom_url = (settings_form.glass_background_url.data or '').strip()
        if custom_url and not is_safe_http_url(custom_url):
            flash('Custom background URL must be a valid http:// or https:// URL.', 'error')
            return redirect(url_for('user.profile'))

        PersonalSettings.set_setting(current_user.id, 'theme', settings_form.theme.data)
        PersonalSettings.set_setting(current_user.id, 'glassmorphism', 'true' if settings_form.glassmorphism.data else 'false')
        if 'glass_background' in request.form:
            PersonalSettings.set_setting(current_user.id, 'glass_background', settings_form.glass_background.data)
        if 'glass_background_url' in request.form:
            PersonalSettings.set_setting(current_user.id, 'glass_background_url', custom_url)

        flash('Settings updated successfully!', 'success')
        return redirect(url_for('user.profile'))

    if request.method == 'GET':
        profile_form.name.data = current_user.name
        profile_form.email.data = current_user.email
        settings_form.theme.data = PersonalSettings.get_setting(current_user.id, 'theme')
        settings_form.glassmorphism.data = PersonalSettings.get_setting(current_user.id, 'glassmorphism') == 'true'
        settings_form.glass_background.data = PersonalSettings.get_setting(current_user.id, 'glass_background') or 'image:mountains'
        settings_form.glass_background_url.data = PersonalSettings.get_setting(current_user.id, 'glass_background_url') or ''

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": current_user.username, "url": None},
    ]
    return render_template(
        'user/profile.html',
        breadcrumbs=breadcrumbs,
        page_title='Profile',
        profile_form=profile_form,
        settings_form=settings_form,
    )


@user.route('/list', methods=['GET'])
@permission(Permissions.USER_VIEW_LIST)
def get_list():
    users = User.query.all()
    users, pagination = paginate_and_sort_list(
        users, request,
        search_fields=['username'],
        default_sort='username',
        reverse=False,
    )
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": None},
    ]
    return render_template(
        'user/table.html',
        breadcrumbs=breadcrumbs,
        page_title='Users info',
        users=users,
        pagination=pagination,
    )


@user.route('', methods=['GET', 'POST'])
@permission(Permissions.USER_VIEW_PROFILE)
def view_profile():
    user_id = request.args.get('id', type=int)
    target_user = db.session.get(User, user_id) if user_id else None
    if not target_user:
        return render_template('error.html', message='No such user.', code=404), 404

    password_min_length = int(GlobalSettings.get_setting('password_min_length'))
    password_form = ChangeUserPasswordForm(password_min_length=password_min_length)
    role_form = AddUserRoleForm()

    all_roles = Role.get_roles()
    user_roles = target_user.get_roles()
    available_roles = [
        r for r in all_roles
        if r not in user_roles and (current_user.is_admin() or not r.is_admin_role())
    ]
    role_form.set_role_choices(available_roles)

    if request.method == 'POST':
        if not current_user.has_permission(Permissions.USER_EDIT):
            flash('You cannot edit users.', 'error')
            return redirect(url_for('user.view_profile', id=user_id))
        if target_user.is_admin() and not current_user.is_admin():
            flash('Only administrators can modify admin accounts.', 'error')
            return redirect(url_for('user.view_profile', id=user_id))

    if password_form.submit.data and password_form.validate_on_submit():
        target_user.update_password(password_form.new_password.data)
        flash('Password changed successfully!', 'success')
        return redirect(url_for('user.view_profile', id=user_id))

    if role_form.submit.data and role_form.validate_on_submit():
        try:
            role = Role.get_role(int(role_form.role.data))
            if role.is_admin_role() and not current_user.is_admin():
                flash('Only administrators can assign the admin role.', 'error')
            else:
                target_user.assign_role(role)
                flash(f"Role '{role.name}' assigned successfully.", 'success')
        except (ValueError, LookupError):
            flash('Unable to assign the selected role.', 'error')
        return redirect(url_for('user.view_profile', id=user_id))

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": target_user.username, "url": None},
    ]
    return render_template(
        'user/view_profile.html',
        breadcrumbs=breadcrumbs,
        page_title='View Profile',
        password_form=password_form,
        role_form=role_form,
        user=target_user,
    )


@user.route('/add', methods=['GET', 'POST'])
@permission(Permissions.USER_ADD)
def add():
    password_min_length = int(GlobalSettings.get_setting('password_min_length'))
    add_user_form = AddUserForm(password_min_length=password_min_length)

    selectable_roles = [r for r in Role.get_roles() if current_user.is_admin() or not r.is_admin_role()]
    add_user_form.set_role_choices(selectable_roles)

    if add_user_form.submit.data and add_user_form.validate_on_submit():
        try:
            role = Role.get_role(int(add_user_form.role.data))
        except (ValueError, LookupError):
            flash('Invalid role selected.', 'error')
            return redirect(url_for('user.add'))

        if role.is_admin_role() and not current_user.is_admin():
            flash('Only administrators can assign the admin role.', 'error')
            return redirect(url_for('user.add'))

        username = str(add_user_form.username.data).strip()
        if not username:
            flash('Username is required.', 'error')
            return redirect(url_for('user.add'))

        try:
            new_user = User.create_user(
                username=username,
                password=add_user_form.password.data,
                name=str(add_user_form.name.data).strip() if add_user_form.name.data else None,
                email=str(add_user_form.email.data).strip() if add_user_form.email.data else None,
                commit=False,
            )
            if not isinstance(new_user, User):
                flash(new_user, 'error')
                return redirect(url_for('user.add'))
            new_user.assign_role(role, commit=False)
            db.session.commit()
        except RuntimeError:
            db.session.rollback()
            flash('Failed to create user.', 'error')
            return redirect(url_for('user.add'))

        flash('User added successfully!', 'success')
        return redirect(url_for('user.get_list'))

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": "Add", "url": None},
    ]
    return render_template(
        'user/add.html',
        breadcrumbs=breadcrumbs,
        page_title='Add user',
        add_user_form=add_user_form,
    )


@user.route('/delete', methods=['DELETE'])
@permission(Permissions.USER_DELETE)
def delete():
    user_id = request.args.get('id', type=int)
    if not user_id:
        return jsonify({'message': 'Invalid user ID provided.'}), 400
    if user_id == current_user.id:
        return jsonify({'message': 'You cannot delete your own account.'}), 400

    target_user = db.session.get(User, user_id)
    if not target_user:
        return jsonify({'message': f"User with ID '{user_id}' not found."}), 404
    if target_user.is_admin() and not current_user.is_admin():
        return jsonify({'message': 'Only administrators can delete admin accounts.'}), 403

    try:
        User.delete_user(user_id)
        return jsonify({'message': 'User deleted successfully.'}), 200
    except PermissionError as pe:
        return jsonify({'message': str(pe)}), 403
    except ValueError as ve:
        return jsonify({'message': str(ve)}), 400
    except LookupError as le:
        return jsonify({'message': str(le)}), 404
    except RuntimeError:
        return jsonify({'message': 'Failed to delete user.'}), 500
