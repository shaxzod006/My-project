from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from .decorators import role_required
from .extensions import db
from .forms import ProfileForm
from .models import Role, User

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    return redirect(url_for("main.dashboard" if current_user.is_authenticated else "auth.login"))


@bp.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@bp.route("/user", methods=["GET", "POST"])
@role_required(Role.USER, Role.MANAGER, Role.ADMIN)
def user_area():
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        current_user.name = form.name.data
        db.session.commit()
        flash("Профиль сохранён.", "success")
        return redirect(url_for("main.user_area"))
    return render_template("user.html", form=form)


@bp.route("/manager")
@role_required(Role.MANAGER, Role.ADMIN)
def manager_area():
    users = db.session.scalars(select(User).where(User.role == Role.USER).order_by(User.id)).all()
    return render_template("manager.html", users=users)
