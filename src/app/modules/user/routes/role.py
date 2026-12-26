from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.core.db import db
from app.core.decorators import permission
from app.lib.common import paginate_and_sort_list
from app.modules.user import user
from app.modules.user.forms import RoleForm
from app.modules.user.models import Permissions, Role, User


_CATEGORY_ORDER = ('CONTAINER', 'IMAGE', 'NETWORK', 'VOLUME', 'USER', 'ROLE', 'GLOBAL')


def _group_permissions_by_category(form):
    categories = {}
    for permission_form, perm in zip(form.permissions, Permissions):
        category = perm.name.split('_', 1)[0]
        categories.setdefault(category, []).append((permission_form, perm))
    return {cat: categories[cat] for cat in _CATEGORY_ORDER if cat in categories}


def _extract_selected_permissions(form) -> tuple[list[int], str | None]:
    valid = Permissions.valid_values()
    selected = []
    for entry in form.permissions.data:
        if not entry.get('enabled'):
            continue
        try:
            perm_val = int(entry['permission_value'])
        except (KeyError, TypeError, ValueError):
            return [], 'Invalid permission value.'
        if perm_val not in valid:
            return [], 'Unknown permission requested.'
        if not current_user.is_admin() and not current_user.has_permission(perm_val):
            return [], 'Cannot grant permissions you do not hold.'
        selected.append(perm_val)
    return selected, None


@user.route('/role/list', methods=['GET'])
@permission(Permissions.ROLE_VIEW_LIST)
def get_role_list():
    roles = Role.get_roles()
    roles, pagination = paginate_and_sort_list(
        roles, request,
        search_fields=['name'],
        default_sort='name',
        reverse=False,
    )
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": "Roles", "url": None},
    ]
    return render_template(
        'user/table_role.html',
        breadcrumbs=breadcrumbs,
        page_title='Roles',
        roles=roles,
        pagination=pagination,
    )


@user.route('/role', methods=['GET', 'POST'])
@permission(Permissions.ROLE_VIEW)
def view_role():
    form = RoleForm()
    role_id = request.args.get('id', type=int)

    try:
        role = Role.get_role(id=role_id)
    except (ValueError, LookupError) as e:
        flash(str(e), 'error')
        return redirect(url_for('user.get_role_list'))

    if form.validate_on_submit():
        if role.is_admin_role():
            flash("Can't edit super admin role.", 'error')
            return redirect(url_for('user.get_role_list'))
        if not current_user.has_permission(Permissions.ROLE_EDIT):
            flash("You don't have permission to edit roles.", 'error')
            return redirect(url_for('user.view_role', id=role_id))

        selected_permissions, error = _extract_selected_permissions(form)
        if error:
            flash(error, 'error')
            return redirect(url_for('user.view_role', id=role_id))

        name = str(form.name.data).strip()
        try:
            role.rename(name, commit=False)
            current_perms = set(role.get_permissions())
            selected_set = set(selected_permissions)

            for perm in selected_set - current_perms:
                role.add_permission(permission=perm, commit=False)
            for perm in current_perms - selected_set:
                role.remove_permission(permission=perm, commit=False)

            db.session.commit()
            flash(f"Role '{name}' updated successfully", 'success')
        except ValueError as ve:
            db.session.rollback()
            flash(str(ve), 'error')
        except Exception:
            db.session.rollback()
            flash('Failed to update role.', 'error')

        return redirect(url_for('user.view_role', id=role_id))

    if not form.permissions.entries:
        current_perms = set(role.get_permissions())
        for perm in Permissions:
            form.permissions.append_entry({
                'enabled': perm.value in current_perms,
                'permission_value': perm.value,
            })

    form.name.data = role.name
    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": "Roles", "url": url_for('user.get_role_list')},
        {"name": role.name, "url": None},
    ]
    return render_template(
        'user/role.html',
        breadcrumbs=breadcrumbs,
        page_title='View Role',
        role=role,
        form=form,
        categories=_group_permissions_by_category(form),
    )


@user.route('/role/add', methods=['GET', 'POST'])
@permission(Permissions.ROLE_ADD)
def add_role():
    form = RoleForm()

    if not form.permissions.entries:
        for perm in Permissions:
            form.permissions.append_entry({
                'enabled': False,
                'permission_value': perm.value,
            })

    if form.validate_on_submit():
        selected_permissions, error = _extract_selected_permissions(form)
        if error:
            flash(error, 'error')
        else:
            name = str(form.name.data).strip()
            try:
                role = Role.create_role(name, commit=False)
                for perm in selected_permissions:
                    role.add_permission(permission=perm, commit=False)
                db.session.commit()
                flash(f"Role '{name}' created successfully", 'success')
                return redirect(url_for('user.get_role_list'))
            except ValueError as ve:
                db.session.rollback()
                flash(str(ve), 'error')
            except Exception:
                db.session.rollback()
                flash('Failed to create role.', 'error')
    elif request.method == 'POST':
        flash('Form validation failed.', 'error')

    breadcrumbs = [
        {"name": "Dashboard", "url": url_for('main.dashboard.index')},
        {"name": "Users", "url": url_for('user.get_list')},
        {"name": "Roles", "url": url_for('user.get_role_list')},
        {"name": "Add", "url": None},
    ]
    return render_template(
        'user/role.html',
        breadcrumbs=breadcrumbs,
        page_title='Add role',
        form=form,
        categories=_group_permissions_by_category(form),
    )


@user.route('/role/remove', methods=['DELETE'])
@permission(Permissions.ROLE_EDIT)
def remove_role():
    user_id = request.form.get('user_id', type=int)
    role_id = request.form.get('role_id', type=int)
    if not user_id or not role_id:
        return jsonify({'message': 'Valid user_id and role_id are required.'}), 400

    target_user = db.session.get(User, user_id)
    if not target_user:
        return jsonify({'message': 'User not found.'}), 404

    try:
        role = Role.get_role(role_id)
        if role.is_admin_role() and not current_user.is_admin():
            return jsonify({'message': 'Only administrators can remove the admin role.'}), 403
        target_user.remove_role(role)
        return jsonify({'success': True}), 200
    except PermissionError as pe:
        return jsonify({'message': str(pe)}), 403
    except ValueError as ve:
        return jsonify({'message': str(ve)}), 400
    except LookupError as le:
        return jsonify({'message': str(le)}), 404
    except RuntimeError:
        return jsonify({'message': 'Failed to remove role.'}), 500


@user.route('/role/delete', methods=['DELETE'])
@permission(Permissions.ROLE_EDIT)
def delete_role():
    role_id = request.args.get('id', type=int)
    if not role_id:
        return jsonify({'message': 'Role ID is required.'}), 400

    try:
        Role.delete_role(role_id)
        return jsonify({'success': True}), 200
    except PermissionError as pe:
        return jsonify({'message': str(pe)}), 403
    except ValueError as ve:
        return jsonify({'message': str(ve)}), 400
    except LookupError as le:
        return jsonify({'message': str(le)}), 404
    except RuntimeError:
        return jsonify({'message': 'Failed to delete role.'}), 500
