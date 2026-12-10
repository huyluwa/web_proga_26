import tempfile
import unittest
from pathlib import Path

from handler import UserHandler
from repository import UserRepository
from service import UserService
from test_support import api_server, send


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.repo = UserRepository(Path(directory) / "test.sqlite3")
        self.repo.initialize()
        self.port = self.enterContext(api_server(UserHandler, UserService(self.repo)))
        self.user = {"name": "Anna", "email": "anna@example.com", "age": 20}

    def send(self, *args, **kwargs):
        return send(self.port, *args, **kwargs)

    def test_health_and_openapi(self):
        self.assertEqual(self.send("GET", "/")[0], 200)
        self.assertEqual(self.send("GET", "/health")[2], {"status": "ok"})
        self.assertEqual(self.send("GET", "/openapi.json")[2]["openapi"], "3.1.0")

    def test_crud_persists_to_sqlite(self):
        self.assertEqual(self.send("GET", "/users")[2], [])
        status, headers, created = self.send("POST", "/users", self.user)
        self.assertEqual(status, 201)
        path = headers["Location"]
        self.assertEqual(self.send("GET", path)[2], created)
        self.assertEqual(self.send("HEAD", path)[2], None)
        self.assertEqual(self.send("GET", "/users")[2], [created])
        status, _, user = self.send("PUT", path, {**self.user, "age": 120})
        self.assertEqual((status, user["age"]), (200, 120))
        self.assertEqual(UserRepository(self.repo.path).get(created["id"]), user)
        status, _, body = self.send("DELETE", path)
        self.assertEqual((status, body), (204, None))
        self.assertEqual(self.send("GET", path)[0], 404)

    def test_errors_and_boundary(self):
        status, _, body = self.send("POST", "/users", {**self.user, "age": 121})
        self.assertEqual((status, body["error"]["code"]), (422, "validation_error"))
        self.assertIn("age", body["error"]["fields"])
        self.assertEqual(self.send("POST", "/users", {**self.user, "age": 18})[0], 201)
        self.assertEqual(self.send("POST", "/users", {**self.user, "email": "ANNA@example.com"})[0], 409)
        self.assertEqual(self.send("POST", "/users", raw=b"{", headers={"Content-Type": "application/json"})[0], 400)
        self.assertEqual(self.send("POST", "/users", raw=b"{}")[0], 415)
        self.assertEqual(self.send("POST", "/users", raw=b"x" * 16385)[0], 413)
        self.assertEqual(self.send("GET", "/users/0")[0], 400)
        self.assertEqual(self.send("GET", "/wrong")[0], 404)
        status, headers, _ = self.send("PATCH", "/users/1")
        self.assertEqual((status, headers["Allow"]), (405, "GET, HEAD, PUT, DELETE"))

    def test_internal_error_logged(self):
        with self.repo.connect() as db:
            db.execute("DROP TABLE users")
        with self.assertLogs(level="ERROR") as logs:
            status, _, body = self.send("GET", "/users")
        self.assertEqual((status, body["error"]["code"]), (500, "internal_error"))
        self.assertNotIn("OperationalError", body["error"]["message"])
        self.assertIn("OperationalError", logs.output[0])
