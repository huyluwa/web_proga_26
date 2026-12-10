import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from auth import AuthRepository, AuthService
from test_support import api_server, send
from transfers import TransferHandler, TransferRepository, TransferService


PASSWORD = "example-test-password"


class TransferTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"
        original = AuthRepository(self.path)
        original.initialize()
        service = AuthService(original)
        self.sender = service.register({"name": "Anna", "age": 20, "email": "anna@example.com", "password": PASSWORD})["id"]
        self.recipient = service.register({"name": "Boris", "age": 21, "email": "boris@example.com", "password": PASSWORD})["id"]
        self.repo = TransferRepository(self.path)
        self.repo.initialize()
        self.service = TransferService(self.repo)
        self.port = self.enterContext(api_server(TransferHandler, self.service))
        self.headers = self.login("anna@example.com")

    def login(self, email):
        status, headers, _ = send(
            self.port, "POST", "/auth/login", {"email": email, "password": PASSWORD}
        )
        self.assertEqual(status, 204)
        return {"Cookie": headers["Set-Cookie"].split(";", 1)[0]}

    def post(self, amount, recipient=None, headers=None):
        recipient = self.recipient if recipient is None else recipient
        return send(self.port, "POST", "/transfers", {"recipient_id": recipient, "amount": amount},
                    headers=self.headers if headers is None else headers)

    def test_concurrent_spending_is_atomic(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            replies = list(workers.map(self.post, (700, 700)))
        self.assertEqual(sorted(status for status, _, _ in replies), [201, 409])
        self.assertEqual(self.repo.balance(self.sender), 300)
        self.assertEqual(self.repo.balance(self.recipient), 1700)
        status, _, history = send(self.port, "GET", "/transfers", headers=self.headers)
        self.assertEqual((status, len(history), history[0]["sender_name"], history[0]["recipient_name"]),
                         (200, 1, "Anna", "Boris"))
        recipient_history = send(self.port, "GET", "/transfers", headers=self.login("boris@example.com"))[2]
        self.assertEqual(recipient_history, history)

    def test_validation_wallet_and_missing_recipient(self):
        self.assertEqual(send(self.port, "GET", "/wallet", headers=self.headers)[2], {"balance":1000})
        self.assertEqual(self.post(1, headers={})[0], 401)
        self.assertEqual(self.post(0)[0], 422)
        self.assertEqual(self.post(1, self.sender)[0], 422)
        self.assertEqual(self.post(1, 999)[0], 404)
        self.assertEqual(self.post(1, headers={**self.headers, "Origin":"https://other.invalid"})[0], 403)
        self.assertEqual(self.repo.balance(self.sender), 1000)
        self.assertEqual(self.repo.history(self.sender), [])

    def test_rolls_back_both_balances_when_ledger_write_fails(self):
        with self.repo.connect() as db:
            db.execute("""CREATE TRIGGER reject_test_transfer BEFORE INSERT ON transfers
                          BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.post(100)[0], 500)
        self.assertEqual([self.repo.balance(user) for user in (self.sender, self.recipient)], [1000, 1000])
        self.assertEqual(self.repo.history(self.sender), [])

    def test_profile_with_ledger_is_retained(self):
        self.assertEqual(self.post(1)[0], 201)
        status, _, body = send(self.port, "DELETE", f"/users/{self.sender}", headers=self.headers)
        self.assertEqual((status, body["error"]["code"]), (409, "transfer_history_exists"))
        self.assertEqual(len(self.repo.history(self.sender)), 1)
