from datetime import datetime, timezone
from enum import Enum

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask_login import UserMixin
from sqlalchemy import select

from .extensions import db

hasher = PasswordHasher()  # Argon2id
# Нужен, чтобы вход с несуществующим email занимал столько же времени
DUMMY_HASH = hasher.hash("dummy-password-for-timing")


class Role(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    USER = "user"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255))  # NULL у входящих только через Google
    google_sub = db.Column(db.String(255), unique=True)
    role = db.Column(
        db.Enum(Role, values_callable=lambda roles: [r.value for r in roles]),
        nullable=False,
        default=Role.USER,
    )
    active = db.Column(db.Boolean, nullable=False, default=True)
    # Увеличивается при выходе, смене роли и блокировке: старые куки перестают работать
    session_version = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = {"sqlite_autoincrement": True}  # id удалённого не переиспользуется

    def get_id(self):
        return f"{self.id}:{self.session_version}"

    @property
    def is_active(self):
        return self.active

    @staticmethod
    def normalize_email(email):
        return email.strip().lower()

    @classmethod
    def by_email(cls, email):
        return db.session.scalar(select(cls).where(cls.email == cls.normalize_email(email)))

    def set_password(self, password):
        self.password_hash = hasher.hash(password)

    @staticmethod
    def verify(user, password):
        stored = user.password_hash if user and user.password_hash else DUMMY_HASH
        try:
            hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
        return bool(user and user.password_hash)
