from urllib.parse import urlsplit

from authlib.integrations.base_client import OAuthError
from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)
from flask_limiter.util import get_remote_address
from flask_login import current_user, login_required, login_user, logout_user
from requests import RequestException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .extensions import db, limiter, oauth
from .forms import ActionForm, LoginForm, RegisterForm
from .models import User, hasher

bp = Blueprint("auth", __name__)


def safe_next(target):
    """Разрешает только внутренние пути (защита от открытого редиректа)."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return None
    if "\\" in target or any(ord(c) < 32 for c in target):
        return None
    parts = urlsplit(target)
    return None if parts.scheme or parts.netloc else target


def start_session(user):
    session.clear()  # против фиксации сессии
    session.permanent = True
    login_user(user)


def email_key():
    return User.normalize_email(request.form.get("email", ""))[:254]


def failed_login(response):
    return response.status_code != 302  # успешный вход = редирект, его не считаем


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(email=User.normalize_email(form.email.data), name=form.name.data)
        user.set_password(form.password.data)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.email.errors.append("Этот email уже зарегистрирован.")
        else:
            flash("Регистрация прошла успешно. Войдите.", "success")
            return redirect(url_for("auth.login"))
    return render_template("register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
# 5 неудач на пару IP+email, 20 на IP и 30 на один email с любых адресов
@limiter.limit("5 per 15 minutes", methods=["POST"], deduct_when=failed_login,
               key_func=lambda: f"{get_remote_address()}|{email_key()}")
@limiter.limit("20 per 15 minutes", methods=["POST"], deduct_when=failed_login)
@limiter.limit("30 per hour", methods=["POST"], deduct_when=failed_login, key_func=email_key)
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.by_email(form.email.data)
        if User.verify(user, form.password.data) and user.active:
            if hasher.check_needs_rehash(user.password_hash):
                user.set_password(form.password.data)
                db.session.commit()
            start_session(user)
            return redirect(safe_next(request.args.get("next")) or url_for("main.dashboard"))
        flash("Неверный email или пароль.", "error")
    return render_template("login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # Отзывает все сессии пользователя, включая скопированные куки
    current_user.session_version += 1
    db.session.commit()
    logout_user()
    session.clear()
    flash("Вы вышли из системы.", "success")
    return redirect(url_for("auth.login"))


def google_client():
    if not (current_app.config["GOOGLE_CLIENT_ID"] and current_app.config["GOOGLE_CLIENT_SECRET"]):
        return None
    return oauth.google


def google_redirect():
    client = google_client()
    if client is None:
        flash("Вход через Google не настроен: заполните GOOGLE_CLIENT_ID и "
              "GOOGLE_CLIENT_SECRET в .env и перезапустите сайт.", "error")
        return redirect(url_for("main.dashboard" if current_user.is_authenticated else "auth.login"))
    try:
        # state, nonce и PKCE Authlib создаёт и проверяет сам
        return client.authorize_redirect(current_app.config["GOOGLE_REDIRECT_URI"])
    except RequestException:
        flash("Не удалось связаться с Google. Проверьте интернет.", "error")
        return redirect(url_for("auth.login"))


@bp.route("/auth/google")
@limiter.limit("20 per minute")
def google_login():
    session.pop("link_user", None)
    return google_redirect()


@bp.route("/auth/google/link", methods=["POST"])
@login_required
def google_link():
    ActionForm().validate_on_submit()  # сам токен уже проверен CSRFProtect
    session["link_user"] = current_user.id
    return google_redirect()


@bp.route("/auth/google/callback")
@limiter.limit("20 per minute")
def google_callback():
    client = google_client()
    link_user = session.pop("link_user", None)
    if client is None:
        return redirect(url_for("auth.login"))
    try:
        token = client.authorize_access_token()
    except (OAuthError, RequestException, ValueError):
        current_app.logger.warning("Ошибка Google OAuth", exc_info=True)
        flash("Не удалось войти через Google. Попробуйте ещё раз.", "error")
        return redirect(url_for("auth.login"))

    info = token.get("userinfo") or {}
    sub, email = info.get("sub"), info.get("email")
    if not sub or not email or info.get("email_verified") is not True:
        flash("Google не подтвердил ваш email.", "error")
        return redirect(url_for("auth.login"))

    owner = db.session.scalar(select(User).where(User.google_sub == sub))

    if link_user is not None:  # привязка из личного кабинета
        if not current_user.is_authenticated or current_user.id != link_user:
            return redirect(url_for("auth.login"))
        if owner and owner.id != current_user.id:
            flash("Этот Google-аккаунт уже привязан к другому пользователю.", "error")
        else:
            current_user.google_sub = sub
            db.session.commit()
            flash("Google-аккаунт привязан.", "success")
        return redirect(url_for("main.dashboard"))

    if owner is None:
        if User.by_email(email):
            # Автопривязка по email опасна: чужой мог заранее зарегистрировать ваш адрес
            flash("Аккаунт с этим email уже есть. Войдите по паролю и привяжите "
                  "Google в личном кабинете.", "error")
            return redirect(url_for("auth.login"))
        name = (info.get("name") or email.split("@")[0]).strip()[:80]
        owner = User(email=User.normalize_email(email), name=name, google_sub=sub)
        db.session.add(owner)
        db.session.commit()

    if not owner.active:
        flash("Учётная запись заблокирована.", "error")
        return redirect(url_for("auth.login"))
    start_session(owner)
    return redirect(url_for("main.dashboard"))
