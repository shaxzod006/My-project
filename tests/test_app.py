import re

import pytest

from app import create_app
from app.extensions import db, limiter
from app.models import Role, User

PASSWORD = "Passw0rd-test"


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "t" * 64,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SESSION_COOKIE_SECURE": False,
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
    })
    with app.app_context():
        limiter.reset()
        for role in Role:
            user = User(email=f"{role.value}@example.com", name=role.value, role=role)
            user.set_password(PASSWORD)
            db.session.add(user)
        db.session.commit()
    return app


def token(client, url="/login"):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def login(client, role, password=PASSWORD):
    return client.post("/login", data={
        "email": f"{role}@example.com", "password": password, "csrf_token": token(client)})


def uid(app, role):
    with app.app_context():
        return User.by_email(f"{role}@example.com").id


@pytest.mark.parametrize("role,user,manager,admin", [
    ("user", 200, 403, 403), ("manager", 200, 200, 403), ("admin", 200, 200, 200)])
def test_rbac(app, role, user, manager, admin):
    c = app.test_client()
    assert login(c, role).status_code == 302
    assert [c.get(u).status_code for u in ("/user", "/manager", "/admin/")] == [user, manager, admin]


def test_anonymous_redirected(app):
    for url in ("/dashboard", "/user", "/manager", "/admin/"):
        response = app.test_client().get(url)
        assert response.status_code == 302 and "/login" in response.location


def test_register_hashes_password(app):
    c = app.test_client()
    data = {"name": "Новый", "email": "New@Example.com", "password": PASSWORD,
            "confirm": PASSWORD, "csrf_token": token(c, "/register")}
    assert c.post("/register", data=data).status_code == 302
    with app.app_context():
        user = User.by_email("new@example.com")
        assert user.password_hash.startswith("$argon2id$") and user.role == Role.USER
    data["csrf_token"] = token(c, "/register")
    assert "уже зарегистрирован" in c.post("/register", data=data).get_data(as_text=True)


def test_csrf_required(app):
    c = app.test_client()
    login(c, "admin")
    target = uid(app, "user")
    assert c.post("/logout").status_code == 400
    assert c.post("/user", data={"name": "hack"}).status_code == 400
    assert c.post(f"/admin/users/{target}/toggle").status_code == 400
    assert c.put(f"/admin/users/{target}/role", json={"role": "admin"}).status_code == 400
    assert c.delete(f"/admin/users/{target}").status_code == 400
    assert c.delete(f"/admin/users/{target}", headers={"X-CSRFToken": "bad"}).status_code == 400


def test_admin_actions(app):
    admin, victim = app.test_client(), app.test_client()
    login(admin, "admin")
    login(victim, "user")
    headers = {"X-CSRFToken": token(admin, "/admin/")}
    target, me = uid(app, "user"), uid(app, "admin")
    url = f"/admin/users/{target}/role"
    assert admin.put(url, json={"role": "root"}, headers=headers).status_code == 400
    assert admin.put(url, json=[1], headers=headers).status_code == 400
    assert admin.put(url, json={"role": "manager"}, headers=headers).status_code == 200
    assert victim.get("/dashboard").status_code == 302  # старая сессия отозвана
    assert admin.put(f"/admin/users/{me}/role", json={"role": "user"}, headers=headers).status_code == 403
    assert admin.delete(f"/admin/users/{me}", headers=headers).status_code == 403
    assert admin.delete(f"/admin/users/{target}", headers=headers).status_code == 204


def test_non_admin_cannot_manage(app):
    c = app.test_client()
    login(c, "manager")
    headers = {"X-CSRFToken": token(c, "/dashboard")}
    assert c.delete(f"/admin/users/{uid(app, 'user')}", headers=headers).status_code == 403


def test_logout_revokes_copied_cookie(app):
    c, thief = app.test_client(), app.test_client()
    login(c, "user")
    thief.set_cookie("session", c.get_cookie("session").value)
    assert thief.get("/dashboard").status_code == 200
    assert c.post("/logout", data={"csrf_token": token(c, "/dashboard")}).status_code == 302
    assert c.get("/dashboard").status_code == 302
    assert thief.get("/dashboard").status_code == 302


def test_rate_limit(app):
    c = app.test_client()
    codes = [login(c, "user", "wrong-password").status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_open_redirect_blocked(app):
    for bad in ("https://evil.example", "//evil.example", "/\\evil.example"):
        c = app.test_client()
        response = c.post("/login", query_string={"next": bad}, data={
            "email": "user@example.com", "password": PASSWORD, "csrf_token": token(c)})
        assert response.location == "/dashboard"


def test_cookie_flags(app):
    app.config["SESSION_COOKIE_SECURE"] = True
    cookie = app.test_client().get("/login", base_url="https://localhost").headers["Set-Cookie"]
    assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax"))


class FakeGoogle:
    def __init__(self, info):
        self.info = info

    def authorize_access_token(self):
        return {"userinfo": self.info}


def test_google_callback(app, monkeypatch):
    def use(sub, email, verified=True):
        monkeypatch.setattr("app.auth.google_client", lambda: FakeGoogle(
            {"sub": sub, "email": email, "email_verified": verified, "name": "G"}))
        c = app.test_client()
        return c.get("/auth/google/callback").location

    assert use("1", "g@example.com") == "/dashboard"          # новый пользователь
    assert use("1", "g@example.com") == "/dashboard"          # повторный вход
    assert use("2", "admin@example.com") == "/login"          # нет автопривязки
    assert use("3", "x@example.com", False) == "/login"       # email не подтверждён
    with app.app_context():
        assert User.by_email("admin@example.com").google_sub is None
