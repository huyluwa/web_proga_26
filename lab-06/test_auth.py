import tempfile
import unittest
from pathlib import Path

from auth import AuthHandler, AuthRepository, AuthService
from repository import UserRepository
from test_support import api_server, send


PASSWORD = "example-test-password"


class AuthTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"
        self.repo = AuthRepository(self.path)
        self.repo.initialize()
        self.service = AuthService(self.repo)
        self.port = self.enterContext(api_server(AuthHandler, self.service))
        self.anna = {"name": "Anna", "email": "anna@example.com", "age": 20, "password": PASSWORD}

    def request(self, method, path, data=None, **headers):
        return send(self.port, method, path, data, headers=headers)

    def login(self):
        status, headers, body = self.request(
            "POST", "/auth/login", {"email": self.anna["email"], "password": PASSWORD}
        )
        self.assertEqual((status, body), (204, None))
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        return headers["Set-Cookie"].split(";", 1)[0]

    def test_create_login_read_update_delete_and_invalidate_session(self):
        self.assertEqual(self.request("GET", "/profile")[0], 401)
        status, headers, created = self.request("POST", "/auth/register", self.anna)
        self.assertEqual(status, 201)
        self.assertNotIn("password", created)
        profile_path = headers["Location"]
        session = self.login()
        self.assertEqual(self.request("GET", "/profile", Cookie=session)[2], created)
        status, _, _ = self.request("PUT", profile_path, {"name":"Ann","email":"anna@example.com","age":21}, Cookie=session)
        self.assertEqual(status, 200)
        self.assertEqual(self.request("DELETE", profile_path, Cookie=session)[0], 204)
        self.assertEqual(self.request("GET", "/profile", Cookie=session)[0], 401)

    def test_expiry_logout_and_private_profiles(self):
        self.request("POST", "/auth/register", self.anna)
        status, headers, _ = self.request("POST", "/users", {**self.anna, "email": "bob@example.com"})
        self.assertEqual(status, 201)
        other_path = headers["Location"]
        cookie = self.login()
        self.assertEqual(self.request("GET", other_path, Cookie=cookie)[0], 403)
        self.assertEqual(self.request("DELETE", other_path, Cookie=cookie)[0], 403)
        status, _, users = self.request("GET", "/users", Cookie=cookie)
        self.assertEqual((status, len(users), users[0]["email"]), (200, 1, self.anna["email"]))
        with self.repo.connect() as db:
            db.execute("UPDATE sessions SET expires_at = 0")
        self.assertEqual(self.request("GET", "/profile", Cookie=cookie)[0], 401)
        cookie = self.login()
        self.assertEqual(self.request("POST", "/auth/logout", Cookie=cookie)[0], 204)
        self.assertEqual(self.request("GET", "/profile", Cookie=cookie)[0], 401)

    def test_incorrect_password_duplicate_email_and_foreign_origin(self):
        self.assertEqual(self.request("POST", "/auth/register", self.anna)[0], 201)
        self.assertEqual(self.request("POST", "/auth/register", self.anna)[0], 409)
        wrong = {"email": self.anna["email"], "password": "incorrect-password"}
        self.assertEqual(self.request("POST", "/auth/login", wrong)[0], 401)
        self.assertEqual(self.request("POST", "/auth/login", wrong, Origin="https://other.invalid")[0], 403)

    def test_migration_preserves_existing_users(self):
        previous = UserRepository(self.path.with_name("previous.sqlite3"))
        previous.initialize()
        existing = previous.create({"name":"Before","email":"before@example.com","age":20})
        migrated = AuthRepository(previous.path)
        migrated.initialize()
        migrated.initialize()
        with migrated.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, 1)
        self.assertEqual(migrated.get(existing["id"]), existing)

    def test_password_and_session_tokens_are_not_stored_in_plaintext(self):
        self.request("POST", "/auth/register", self.anna)
        token = self.login().split("=", 1)[1]
        with self.repo.connect() as db:
            account = db.execute("SELECT salt, password_hash FROM accounts").fetchone()
            stored_token = db.execute("SELECT token_hash FROM sessions").fetchone()[0]
        self.assertEqual((len(account["salt"]), len(account["password_hash"]), len(stored_token)), (16, 32, 32))
        self.assertNotEqual(account["password_hash"], PASSWORD.encode())
        self.assertNotEqual(stored_token, token.encode())
