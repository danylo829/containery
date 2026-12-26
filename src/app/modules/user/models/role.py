import time

from app.core.db import db


class Role(db.Model):
    __tablename__ = 'usr_role'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    created_at = db.Column(db.Integer, default=lambda: int(time.time()), nullable=False)

    user_roles = db.relationship('UserRole', back_populates='role', cascade='all, delete-orphan')
    permissions = db.relationship('RolePermission', back_populates='role', cascade='all, delete-orphan')

    def is_admin_role(self) -> bool:
        return self.id == 1 or self.name == 'admin'

    @classmethod
    def create_role(cls, name, commit=True):
        name = name.strip() if isinstance(name, str) else ''
        if not name:
            raise ValueError("Role name cannot be empty.")
        if len(name) > 50:
            raise ValueError("Role name must be 50 characters or less.")
        if cls.query.filter_by(name=name).first():
            raise ValueError(f"Role '{name}' already exists.")
        try:
            role = cls(name=name)
            db.session.add(role)
            if commit:
                db.session.commit()
            else:
                db.session.flush()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to create role: {e}") from e
        return role

    @classmethod
    def delete_role(cls, id):
        if not isinstance(id, int) or id <= 0:
            raise ValueError("Invalid role ID provided.")
        role = cls.query.filter_by(id=id).first()
        if not role:
            raise LookupError(f"Role with ID '{id}' not found.")
        if role.is_admin_role():
            raise PermissionError("The admin role cannot be deleted.")
        try:
            db.session.delete(role)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to delete role: {e}") from e

    @classmethod
    def get_roles(cls):
        return cls.query.all()

    @classmethod
    def get_role(cls, id):
        if not isinstance(id, int) or id <= 0:
            raise ValueError("Invalid role ID provided.")
        role = cls.query.filter_by(id=id).first()
        if not role:
            raise LookupError(f"Role with ID '{id}' not found.")
        return role

    def rename(self, name, commit=True):
        name = name.strip() if isinstance(name, str) else ''
        if not name:
            raise ValueError("Invalid role name.")
        if len(name) > 50:
            raise ValueError("Role name must be 50 characters or less.")
        existing = Role.query.filter_by(name=name).first()
        if existing and existing.id != self.id:
            raise ValueError(f"Role '{name}' already exists.")
        try:
            self.name = name
            if commit:
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to rename role: {e}") from e

    def get_user_count(self):
        if not self.id:
            raise ValueError("The role must have a valid ID.")
        return UserRole.query.filter_by(role_id=self.id).count()

    def get_permissions(self):
        return [p.permission for p in self.permissions]

    def get_permissions_values(self):
        return self.get_permissions()

    def add_permission(self, permission, commit=True):
        if not isinstance(permission, int):
            raise ValueError("Permission must be an integer value from Permissions.")
        if any(rp.permission == permission for rp in self.permissions):
            return
        try:
            new_permission = RolePermission(role_id=self.id, permission=permission)
            db.session.add(new_permission)
            if commit:
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to add permission: {e}") from e

    def remove_permission(self, permission, commit=True):
        if not isinstance(permission, int):
            raise ValueError("Permission must be an integer value from Permissions.")
        role_permission = RolePermission.query.filter_by(role_id=self.id, permission=permission).first()
        if not role_permission:
            return
        try:
            db.session.delete(role_permission)
            if commit:
                db.session.commit()
        except Exception as e:
            db.session.rollback()
            raise RuntimeError(f"Failed to remove permission: {e}") from e


class RolePermission(db.Model):
    __tablename__ = 'usr_role_permission'
    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey('usr_role.id'), nullable=False)
    permission = db.Column(db.Integer, nullable=False)
    role = db.relationship('Role', back_populates='permissions')


class UserRole(db.Model):
    __tablename__ = 'usr_user_role'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('usr_user.id'), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey('usr_role.id'), nullable=False)
    user = db.relationship('User', back_populates='user_roles')
    role = db.relationship('Role', back_populates='user_roles')
