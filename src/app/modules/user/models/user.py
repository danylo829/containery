import copy
import json
from time import time

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.core.db import db
from .helpers import merge_named_list
from .role import Role, UserRole


class User(UserMixin, db.Model):
    __tablename__ = 'usr_user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.Integer, default=lambda: int(time()), nullable=False)
    name = db.Column(db.String(150), nullable=True)
    email = db.Column(db.String(150), nullable=True)

    personal_settings = db.relationship('PersonalSettings', backref='user', cascade="all, delete-orphan")
    user_roles = db.relationship('UserRole', back_populates='user', cascade='all, delete-orphan')

    def is_admin(self) -> bool:
        if self.id == 1:
            return True
        return any(ur.role and ur.role.is_admin_role() for ur in self.user_roles)

    def update_password(self, new_password, commit=True):
        try:
            self.password_hash = generate_password_hash(new_password)
            if commit:
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to update password: {e}") from e

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @classmethod
    def create_user(cls, username, password, name=None, email=None, commit=True):
        if cls.query.filter_by(username=username).first():
            return "Username already exists"

        try:
            user = cls(
                username=username,
                password_hash=generate_password_hash(password),
                name=name,
                email=email,
            )
            db.session.add(user)
            if commit:
                db.session.commit()
            else:
                db.session.flush()
            return user
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to create user: {e}") from e

    def has_permission(self, permission):
        if not isinstance(permission, int):
            raise ValueError("Permission must be an integer value from Permissions.")
        for user_role in self.user_roles:
            if user_role.role and user_role.role.is_admin_role():
                return True
            for role_permission in user_role.role.permissions:
                if role_permission.permission == permission:
                    return True
        return False

    def get_roles(self):
        return [user_role.role for user_role in self.user_roles]

    def get_roles_str(self):
        return ', '.join([role.role.name for role in self.user_roles])

    def assign_role(self, role, commit=True):
        if not isinstance(role, Role):
            raise ValueError("Role must be an instance of the Role model.")
        if any(user_role.role_id == role.id for user_role in self.user_roles):
            raise ValueError(f"Role '{role.name}' is already assigned to the user.")
        try:
            new_user_role = UserRole(user_id=self.id, role_id=role.id)
            db.session.add(new_user_role)
            if commit:
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to assign role: {e}") from e

    def remove_role(self, role):
        if not isinstance(role, Role):
            raise ValueError(f"Expected a Role instance, got {type(role)}")
        if self.id == 1 and role.is_admin_role():
            raise PermissionError("Cannot remove the 'admin' role from the main admin.")
        user_role = UserRole.query.filter_by(user_id=self.id, role_id=role.id).first()
        if not user_role:
            raise LookupError(f"Role '{role.name}' not assigned to the user.")
        try:
            db.session.delete(user_role)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to remove role: {e}") from e

    @classmethod
    def delete_user(cls, id):
        if not isinstance(id, int) or id <= 0:
            raise ValueError("Invalid user ID provided.")
        if id == 1:
            raise PermissionError("The admin user cannot be deleted.")
        user = cls.query.filter_by(id=id).first()
        if not user:
            raise LookupError(f"User with ID '{id}' not found.")
        try:
            db.session.delete(user)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to delete user: {e}") from e


class PersonalSettings(db.Model):
    __tablename__ = 'usr_personal_settings'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('usr_user.id'), nullable=False)
    key = db.Column(db.String(150), nullable=False)
    value = db.Column(db.String(150), nullable=False)

    defaults = {
        'theme': {
            'options': ['light', 'dark', 'dark_mixed', 'system'],
            'default': 'system',
        },
        'container_list_columns': {
            'default': [
                {'name': 'Name',           'enabled': True},
                {'name': 'Status',         'enabled': True},
                {'name': 'Image',          'enabled': True},
                {'name': 'Quick actions',  'enabled': True},
                {'name': 'Ports',          'enabled': False},
                {'name': 'Created',        'enabled': False},
                {'name': 'State',          'enabled': False},
            ]
        },
        'container_list_quick_actions': {
            'default': [
                {'name': 'Start',     'enabled': False},
                {'name': 'Stop',      'enabled': False},
                {'name': 'Restart',   'enabled': False},
                {'name': 'Delete',    'enabled': False},
                {'name': 'Processes', 'enabled': True},
                {'name': 'Logs',      'enabled': True},
                {'name': 'Terminal',  'enabled': True},
            ]
        },
        'glassmorphism': {
            'default': 'false',
        },
        'glass_background': {
            'default': 'image:mountains',
        },
        'glass_background_url': {
            'default': '',
        },
    }

    @classmethod
    def get_setting(cls, user_id, key, json_format=False):
        setting = cls.query.filter_by(user_id=user_id, key=key).first()
        if not setting:
            default_config = cls.defaults.get(key)
            if default_config:
                return copy.deepcopy(default_config['default'])
            return None
        if json_format:
            return json.loads(setting.value)
        return setting.value

    @classmethod
    def set_setting(cls, user_id, key, value, json_format=False):
        if json_format:
            value = json.dumps(value)
        try:
            setting = cls.query.filter_by(user_id=user_id, key=key).first()
            if setting:
                setting.value = value
            else:
                setting = cls(user_id=user_id, key=key, value=value)
                db.session.add(setting)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to save personal setting '{key}': {e}") from e

    @classmethod
    def migrate(cls):
        """Normalize list-type settings for all users against current defaults."""
        list_setting_keys = [
            'container_list_columns',
            'container_list_quick_actions',
        ]
        default_cache = {
            key: cls.defaults[key]['default'] for key in list_setting_keys
        }
        user_ids = [row[0] for row in db.session.query(User.id).all()]
        for uid in user_ids:
            for key in list_setting_keys:
                default_list = default_cache[key]
                current_list = cls.get_setting(uid, key, json_format=True)
                if not isinstance(current_list, list):
                    continue
                merged = merge_named_list(current_list, default_list)
                cls.set_setting(uid, key, merged, json_format=True)
