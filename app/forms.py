from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError


def password_problem(password):
    if not 10 <= len(password) <= 128:
        return "Пароль должен быть от 10 до 128 символов."
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Пароль должен содержать буквы и цифры."
    return None


def strong_password(form, field):
    problem = password_problem(field.data or "")
    if problem:
        raise ValidationError(problem)


def strip(value):
    return value.strip() if value else value


EMAIL_RULES = [
    DataRequired("Введите email."),
    Length(max=254, message="Слишком длинный email."),
    Email("Неверный формат email."),
]
NAME_RULES = [DataRequired("Введите имя."), Length(2, 80, "Имя от 2 до 80 символов.")]


class RegisterForm(FlaskForm):
    name = StringField("Имя", validators=NAME_RULES, filters=[strip])
    email = StringField("Email", validators=EMAIL_RULES, filters=[strip])
    password = PasswordField("Пароль", validators=[DataRequired("Введите пароль."), strong_password])
    confirm = PasswordField(
        "Повторите пароль",
        validators=[DataRequired("Повторите пароль."), EqualTo("password", "Пароли не совпадают.")],
    )
    submit = SubmitField("Зарегистрироваться")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=EMAIL_RULES, filters=[strip])
    password = PasswordField(
        "Пароль", validators=[DataRequired("Введите пароль."), Length(max=128)]
    )
    submit = SubmitField("Войти")


class ProfileForm(FlaskForm):
    name = StringField("Имя", validators=NAME_RULES, filters=[strip])
    submit = SubmitField("Сохранить")


class ActionForm(FlaskForm):
    """Пустая форма: только CSRF-токен."""
