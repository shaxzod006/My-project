import click
from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError

from config import Config

from .extensions import csrf, db, limiter, login_manager, oauth
from .models import Role, User


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if len(app.config["SECRET_KEY"] or "") < 32:
        raise RuntimeError("Задайте SECRET_KEY (не короче 32 символов) в файле .env")

    from pathlib import Path

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)  # проверяет все POST, PUT, PATCH и DELETE
    limiter.init_app(app)
    oauth.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Сначала войдите в систему."
    login_manager.login_message_category = "info"
    login_manager.session_protection = "strong"

    if app.config["GOOGLE_CLIENT_ID"] and app.config["GOOGLE_CLIENT_SECRET"]:
        oauth.register(
            name="google",
            client_id=app.config["GOOGLE_CLIENT_ID"],
            client_secret=app.config["GOOGLE_CLIENT_SECRET"],
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
            overwrite=True,
        )

    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .main import bp as main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)

    register_hooks(app)
    register_cli(app)

    with app.app_context():
        db.create_all()

    return app


@login_manager.user_loader
def load_user(session_id):
    """session_id имеет вид "<id>:<session_version>"."""
    try:
        user_id, version = map(int, session_id.split(":"))
    except ValueError:
        return None
    user = db.session.get(User, user_id)
    if user is None or not user.active or user.session_version != version:
        return None
    return user


def wants_json():
    return request.is_json or request.headers.get("Accept", "").startswith("application/json")


def error_response(code, message):
    if wants_json():
        return jsonify(error=message), code
    return render_template("error.html", code=code, message=message), code


@login_manager.unauthorized_handler
def unauthorized():
    from flask import flash, redirect, url_for

    if wants_json():
        return jsonify(error="Требуется вход"), 401
    flash(login_manager.login_message, "info")
    return redirect(url_for("auth.login", next=request.path))


def register_hooks(app):
    @app.errorhandler(CSRFError)
    def handle_csrf(error):
        return error_response(
            400, "CSRF-токен отсутствует или недействителен. Обновите страницу и повторите."
        )

    messages = {
        403: "Недостаточно прав для этого действия.",
        404: "Страница не найдена.",
        405: "Метод не поддерживается.",
        413: "Слишком большой запрос.",
        429: "Слишком много попыток. Подождите и повторите позже.",
    }
    for code, message in messages.items():
        app.register_error_handler(
            code, lambda e, c=code, m=message: error_response(c, m)
        )

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'self'; "
            "frame-ancestors 'none'; form-action 'self' https://accounts.google.com"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        # Чтобы кнопка "Назад" после выхода не показывала личные страницы
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def inject_roles():
        return {"Role": Role, "current_user": current_user}


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--email", prompt="Email администратора")
    @click.option("--password", prompt="Пароль", hide_input=True, confirmation_prompt=True)
    def create_admin(email, password):
        """Создать администратора или выдать роль admin существующему пользователю."""
        from email_validator import EmailNotValidError, validate_email

        from .forms import password_problem

        try:
            validate_email(email, check_deliverability=False)
        except EmailNotValidError as exc:
            raise click.ClickException(f"Неверный email: {exc}")

        user = User.by_email(email)
        if user:
            user.role = Role.ADMIN
            user.active = True
            user.session_version += 1
            click.echo("Пользователь уже есть: назначена роль admin, пароль не изменён.")
        else:
            problem = password_problem(password)
            if problem:
                raise click.ClickException(problem)
            user = User(email=User.normalize_email(email), name="Администратор", role=Role.ADMIN)
            user.set_password(password)
            db.session.add(user)
            click.echo("Администратор создан.")
        db.session.commit()
