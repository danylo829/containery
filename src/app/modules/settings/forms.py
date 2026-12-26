from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange


class GlobalSettingsForm(FlaskForm):
    dashboard_refresh_interval = IntegerField(
        'Dashboard refresh interval',
        validators=[DataRequired(), NumberRange(min=1, max=60)],
        default=5,
    )
    session_timeout = IntegerField(
        'Session timeout',
        validators=[DataRequired(), NumberRange(min=60)],
        default=1800,
    )
    password_min_length = IntegerField(
        'Password minimum length',
        validators=[DataRequired(), NumberRange(min=6, max=50)],
        default=8,
    )
    submit = SubmitField('Save')


class DockerHostForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired(), Length(max=150)])
    url = StringField('URL', validators=[DataRequired(), Length(max=255)])
    enabled = BooleanField('Enabled', default=True)
    submit = SubmitField('Add Host')
