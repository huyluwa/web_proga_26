import tempfile
import unittest
from pathlib import Path

from test_support import api_server, send
from transfers import TransferHandler, TransferRepository, TransferService


class SecurityTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.repo = TransferRepository(Path(directory) / "test.sqlite3")
        self.repo.initialize()
        self.port = self.enterContext(api_server(
            TransferHandler, TransferService(self.repo), secure_cookies=True,
            allowed_origins={"https://localhost:8443", "https://localhost:5173"},
            public_prefix="/api",
        ))
        self.user = {"name":"Anna","email":"anna@example.com","age":20,"password":"example-test-password"}

    def test_secure_cookie_and_public_location(self):
        status, headers, _ = send(self.port, "POST", "/auth/register", self.user)
        self.assertEqual((status, headers["Location"]), (201, "/api/users/1"))
        credentials = {key:self.user[key] for key in ("email","password")}
        status, headers, _ = send(self.port, "POST", "/auth/login", credentials)
        cookie = headers["Set-Cookie"]
        self.assertEqual(status, 204)
        self.assertTrue(cookie.startswith("__Host-session="))
        self.assertIn("; Secure", cookie)
        self.assertIn("; HttpOnly", cookie)
        self.assertIn("; SameSite=Strict", cookie)
        self.assertEqual(send(self.port, "GET", "/profile", headers={"Cookie":cookie.split(";",1)[0]})[0], 200)

    def test_origin_allowlist_and_access_control(self):
        status, _, _ = send(self.port, "POST", "/auth/register", self.user,
                            headers={"Origin":"https://other.invalid"})
        self.assertEqual(status, 403)
        status, _, _ = send(self.port, "POST", "/auth/register", self.user,
                            headers={"Origin":"https://localhost:5173"})
        self.assertEqual(status, 201)
        self.assertEqual(send(self.port, "GET", "/users/1")[0], 401)

    def test_punctuation_remains_data_in_parameterized_queries(self):
        literal_name = "O'Connor"
        status, _, result = send(self.port, "POST", "/auth/register", {**self.user, "name":literal_name})
        self.assertEqual((status, result["name"]), (201, literal_name))
        self.assertEqual(self.repo.get(result["id"])["name"], literal_name)
