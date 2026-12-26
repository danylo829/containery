from app.modules.user.models import Permissions, Role


def create_admin_role(commit=True):
    """Get or create the admin role with all permissions."""
    admin_role = Role.query.filter_by(name='admin').first()
    if not admin_role:
        admin_role = Role.create_role('admin', commit=False)
    existing = {p.permission for p in admin_role.permissions}
    for perm in Permissions:
        if perm.value not in existing:
            admin_role.add_permission(perm.value, commit=False)
    if commit:
        from app.core.db import db
        db.session.commit()
    return admin_role
