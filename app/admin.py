from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select

from .decorators import role_required
from .extensions import db
from .forms import ActionForm
from .models import Role, User

bp = Blueprint("admin", __name__, url_prefix="/admin")


def other_user(user_id):
    """Пользователь, над которым можно выполнить действие (не вы сами)."""
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        # Заодно гарантирует, что в системе останется хотя бы один admin
        abort(403)
    return user


@bp.route("/")
@role_required(Role.ADMIN)
def panel():
    users = db.session.scalars(select(User).order_by(User.id)).all()
    return render_template("admin.html", users=users, form=ActionForm())


@bp.route("/users/<int:user_id>/role", methods=["PUT"])
@role_required(Role.ADMIN)
def set_role(user_id):
    user = other_user(user_id)
    data = request.get_json(silent=True)
    value = data.get("role") if isinstance(data, dict) else None
    if value not in [r.value for r in Role]:
        return jsonify(error="Недопустимая роль"), 400
    user.role = Role(value)
    user.session_version += 1
    db.session.commit()
    return jsonify(id=user.id, role=user.role.value)


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@role_required(Role.ADMIN)
def toggle_active(user_id):
    user = other_user(user_id)
    user.active = not user.active
    user.session_version += 1
    db.session.commit()
    flash(f"{user.email}: {'разблокирован' if user.active else 'заблокирован'}.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/users/<int:user_id>", methods=["DELETE"])
@role_required(Role.ADMIN)
def delete_user(user_id):
    db.session.delete(other_user(user_id))
    db.session.commit()
    return "", 204
