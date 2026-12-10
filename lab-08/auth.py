import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from http.cookies import CookieError, SimpleCookie

from handler import RequestError, UserHandler
from repository import DuplicateEmail, UserRepository
from service import EmailInUse, UserService, ValidationError, validate_user


SESSION_SECONDS = 3600
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
AUTH_MIGRATION = (
    """CREATE TABLE accounts (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        salt BLOB NOT NULL,
        password_hash BLOB NOT NULL
    )""",
    """CREATE TABLE sessions (
        token_hash BLOB PRIMARY KEY NOT NULL,
        user_id INTEGER NOT NULL REFERENCES accounts(user_id) ON DELETE CASCADE,
        expires_at INTEGER NOT NULL
    )""",
    "CREATE INDEX sessions_user_idx ON sessions(user_id)",
    "CREATE INDEX sessions_expiry_idx ON sessions(expires_at)",
)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


def token_hash(token):
    return hashlib.sha256(token.encode("ascii")).digest()


class AuthRepository(UserRepository):
    migrations = ((1, AUTH_MIGRATION),)

    @contextmanager
    def connect(self):
        with super().connect() as db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def initialize(self):
        super().initialize()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > self.migrations[-1][0]:
                raise RuntimeError("The database schema belongs to a later lab.")
            for number, statements in self.migrations:
                if number > version:
                    for statement in statements:
                        db.execute(statement)
                    db.execute(f"PRAGMA user_version = {number}")

    def register(self, user, salt, digest):
        try:
            with self.connect() as db:
                cursor = db.execute(
                    "INSERT INTO users (name, email, age) VALUES (?, ?, ?)",
                    (user["name"], user["email"], user["age"]),
                )
                db.execute(
                    "INSERT INTO accounts (user_id, salt, password_hash) VALUES (?, ?, ?)", (cursor.lastrowid, salt, digest)
                )
                return {"id": cursor.lastrowid, **user}
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise DuplicateEmail from exc
            raise

    def credentials(self, email):
        with self.connect() as db:
            return db.execute(
                """SELECT a.user_id, a.salt, a.password_hash FROM accounts a
                   JOIN users u ON u.id = a.user_id WHERE u.email = ?""",
                (email,),
            ).fetchone()

    def add_session(self, digest, user_id, now):
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            try:
                db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest, user_id, now + SESSION_SECONDS))
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    return False
                raise
            return True

    def session_user(self, digest, now):
        with self.connect() as db:
            row = db.execute(
                "SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (digest, now),
            ).fetchone()
            return row["user_id"] if row is not None else None

    def delete_session(self, digest):
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest,))


class AuthService(UserService):
    def register(self, data):
        if not isinstance(data, dict):
            raise ValidationError({"body": "Ожидается JSON-объект."})
        password = data.get("password")
        if not isinstance(password, str) or not 12 <= len(password) <= 128 or not password.isprintable():
            raise ValidationError({"password": "Укажите от 12 до 128 печатных символов."})
        user = validate_user({key: value for key, value in data.items() if key != "password"})
        salt = secrets.token_bytes(16)
        try:
            return self.repository.register(user, salt, password_hash(password, salt))
        except DuplicateEmail as exc:
            raise EmailInUse from exc

    def login(self, data):
        if not isinstance(data, dict) or set(data) != {"email", "password"}:
            raise ValidationError({"body": "Укажите email и password."})
        email, password = data["email"], data["password"]
        if not isinstance(email, str) or not isinstance(password, str) or not 12 <= len(password) <= 128 or not password.isprintable():
            raise ValidationError({"body": "Проверьте тип email и формат пароля."})
        row = self.repository.credentials(email.strip().lower())
        salt = row["salt"] if row is not None else bytes(16)
        digest = password_hash(password, salt)
        saved = row["password_hash"] if row is not None else bytes(32)
        if not secrets.compare_digest(saved, digest) or row is None:
            return None
        token = secrets.token_urlsafe(32)
        if self.repository.add_session(token_hash(token), row["user_id"], int(time.time())):
            return token
        return None

    def identify(self, token):
        if token and TOKEN_PATTERN.fullmatch(token):
            return self.repository.session_user(token_hash(token), int(time.time()))
        return None

    def logout(self, token):
        if token and TOKEN_PATTERN.fullmatch(token):
            self.repository.delete_session(token_hash(token))


class AuthHandler(UserHandler):
    def __init__(self, *args, service, secure_cookies=False, allowed_origins=(), public_prefix=""):
        self.secure_cookies = secure_cookies
        self.allowed_origins = allowed_origins
        self.public_prefix = public_prefix
        super().__init__(*args, service=service)

    @property
    def cookie_name(self):
        return "__Host-session" if self.secure_cookies else "session"

    def session_cookie(self, token, lifetime):
        secure = "; Secure" if self.secure_cookies else ""
        return f"{self.cookie_name}={token}; Path=/; Max-Age={lifetime}; HttpOnly; SameSite=Strict{secure}"

    def read_session(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.cookie_name)
        except CookieError:
            return None
        return cookie.value if cookie else None

    def require_session(self):
        user_id = self.service.identify(self.read_session())
        if user_id is None:
            raise RequestError(401, "unauthenticated", "Войдите в аккаунт.")
        return user_id

    def check_origin(self):
        origin = self.headers.get("Origin")
        if self.command in {"POST", "PUT", "DELETE"} and origin is not None and origin not in self.allowed_origins:
            raise RequestError(403, "origin_forbidden", "Источник запроса не разрешён.")

    def dispatch(self):
        path = self.path.partition("?")[0]
        method = self.command
        self.check_origin()
        if path == "/":
            self.require_method(method, ("GET", "HEAD"))
            return 200, {"message": "Users API", "openapi": f"{self.public_prefix}/openapi.json"}, None
        if path in {"/auth/register", "/users"} and method == "POST":
            user = self.service.register(self.read_json())
            return 201, user, {"Location": f"{self.public_prefix}/users/{user['id']}"}
        if path == "/auth/register":
            self.require_method(method, ("POST",))
        if path == "/auth/login":
            self.require_method(method, ("POST",))
            token = self.service.login(self.read_json())
            if token is None:
                raise RequestError(401, "invalid_credentials", "Неверный email или пароль.")
            return 204, None, {"Set-Cookie": self.session_cookie(token, SESSION_SECONDS), "Cache-Control": "no-store"}
        if path == "/auth/logout":
            self.require_method(method, ("POST",))
            self.service.logout(self.read_session())
            return 204, None, {"Set-Cookie": self.session_cookie("", 0), "Cache-Control": "no-store"}
        if path in {"/profile", "/users"}:
            self.require_method(method, ("GET", "HEAD"))
            profile = self.service.get(self.require_session())
            return 200, [profile] if path == "/users" else profile, {"Cache-Control": "no-store"}
        match = re.fullmatch(r"/users/([^/]+)", path)
        if match:
            self.require_method(method, ("GET", "HEAD", "PUT", "DELETE"))
            user_id = self.require_session()
            raw_id = match.group(1)
            if not re.fullmatch(r"[0-9]{1,19}", raw_id) or not 1 <= int(raw_id) <= 2**63 - 1:
                raise RequestError(400, "invalid_id", "Некорректный ID пользователя.")
            if int(raw_id) != user_id:
                raise RequestError(403, "forbidden", "Профиль доступен только владельцу.")
            status, body, headers = super().dispatch()
            return status, body, {**(headers or {}), "Cache-Control": "no-store"}
        return super().dispatch()
