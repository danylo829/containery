from flask_wtf import FlaskForm
from wtforms import BooleanField, FieldList, FormField, HiddenField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length


class EditProfileForm(FlaskForm):
    name = StringField('Full Name', validators=[Length(max=150)])
    email = StringField('Email', validators=[Length(max=150)])
    current_password = PasswordField('Current', validators=[Length(max=128)])
    new_password = PasswordField('New', validators=[Length(max=128)])
    confirm_new_password = PasswordField('Confirm', validators=[Length(max=128)])
    submit = SubmitField('Save Changes', name='submit_profile')


class PersonalSettingsForm(FlaskForm):
    theme = SelectField(
        'Theme',
        choices=[('light', 'Light'), ('dark', 'Dark'), ('dark_mixed', 'Dark Mixed'), ('system', 'System')],
        default='system',
    )
    glassmorphism = BooleanField('Glassmorphism', default=True)
    glass_background = SelectField(
        'Background',
        choices=[
            ('image:mountains', 'Mountains'),
            ('image:forest',    'Forest'),
            ('image:space',     'Space'),
            ('gradient:aurora',    'Gradient: Aurora'),
            ('gradient:ocean',     'Gradient: Ocean'),
            ('gradient:midnight',  'Gradient: Midnight'),
            ('gradient:peach',     'Gradient: Peach Sky'),
            ('gradient:mist',      'Gradient: Cool Mist'),
            ('none',               'Plain (no background)'),
            ('custom',             'Custom URL'),
        ],
        default='image:mountains',
    )
    glass_background_url = StringField('Custom Background URL', validators=[Length(max=500)])
    submit = SubmitField('Save Changes', name='submit_settings')


class ChangeUserPasswordForm(FlaskForm):
    def __init__(self, password_min_length=8, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.new_password.validators.append(
            Length(
                min=password_min_length,
                max=128,
                message=f"Password must be between {password_min_length} and 128 characters long.",
            )
        )

    new_password = PasswordField('New Password', validators=[DataRequired()])
    confirm_new_password = PasswordField(
        'Confirm New Password',
        validators=[DataRequired(), EqualTo('new_password', message='Passwords must match.')],
    )
    submit = SubmitField('Change Password', name='submit_user_password')


class AddUserRoleForm(FlaskForm):
    role = SelectField('Role', choices=[], validators=[DataRequired()])
    submit = SubmitField('Add', name='Add_role')

    def set_role_choices(self, roles):
        if roles:
            self.role.choices = [(role.id, role.name) for role in roles]
        else:
            self.role.choices = [('', 'No available roles')]
            self.submit.render_kw = {'disabled': 'disabled'}


class AddUserForm(FlaskForm):
    def __init__(self, password_min_length=8, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.password.validators.append(
            Length(
                min=password_min_length,
                max=128,
                message=f"Password must be between {password_min_length} and 128 characters long.",
            )
        )

    username = StringField(
        'Username',
        validators=[DataRequired(), Length(min=1, max=24)],
        render_kw={'autocomplete': 'off'},
    )
    name = StringField(
        'Full Name (optional)',
        validators=[Length(max=150)],
        render_kw={'autocomplete': 'off'},
    )
    email = StringField(
        'Email (optional)',
        validators=[Length(max=150)],
        render_kw={'autocomplete': 'off'},
    )
    password = PasswordField(
        'Password',
        validators=[DataRequired()],
        render_kw={'autocomplete': 'new-password'},
    )
    role = SelectField('Role', choices=[], validators=[DataRequired()])
    submit = SubmitField('Create User', name='create_user')

    def set_role_choices(self, roles):
        self.role.choices = [(role.id, role.name) for role in roles]


class PermissionForm(FlaskForm):
    enabled = BooleanField('Enabled')
    permission_value = HiddenField()


class RoleForm(FlaskForm):
    name = StringField(
        'Role Name',
        validators=[DataRequired(), Length(min=1, max=50)],
        render_kw={'placeholder': 'Role name', 'autocomplete': 'off'},
    )
    permissions = FieldList(FormField(PermissionForm), label='Permissions')
    submit = SubmitField('Save')
