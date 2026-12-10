import sqlite3

from auth import AuthHandler, AuthRepository, AuthService
from handler import RequestError
from service import UserNotFound, ValidationError


TRANSFER_MIGRATION = (
    """ALTER TABLE accounts ADD COLUMN balance INTEGER NOT NULL DEFAULT 1000
       CHECK (typeof(balance) = 'integer' AND balance >= 0)""",
    """CREATE TABLE transfers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL REFERENCES accounts(user_id) ON DELETE RESTRICT,
        recipient_id INTEGER NOT NULL REFERENCES accounts(user_id) ON DELETE RESTRICT,
        amount INTEGER NOT NULL CHECK (amount BETWEEN 1 AND 1000),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK (sender_id <> recipient_id)
    )""",
    "CREATE INDEX transfers_sender_idx ON transfers(sender_id, id DESC)",
    "CREATE INDEX transfers_recipient_idx ON transfers(recipient_id, id DESC)",
)


class InsufficientFunds(Exception):
    pass


class TransferHistoryExists(Exception):
    pass


class TransferRepository(AuthRepository):
    migrations = AuthRepository.migrations + ((2, TRANSFER_MIGRATION),)

    def delete(self, user_id):
        try:
            return super().delete(user_id)
        except sqlite3.IntegrityError as exc:
            # SQLite reports RESTRICT as a trigger constraint.
            if exc.sqlite_errorcode in {sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY, sqlite3.SQLITE_CONSTRAINT_TRIGGER}:
                raise TransferHistoryExists from exc
            raise

    def balance(self, user_id):
        with self.connect() as db:
            row = db.execute("SELECT balance FROM accounts WHERE user_id = ?", (user_id,)).fetchone()
            return row["balance"] if row is not None else None

    def transfer(self, sender_id, recipient_id, amount):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            recipient = db.execute("SELECT 1 FROM accounts WHERE user_id = ?", (recipient_id,)).fetchone()
            if recipient is None:
                raise UserNotFound
            debit = db.execute(
                """UPDATE accounts SET balance = balance - ?
                   WHERE user_id = ? AND balance >= ?""",
                (amount, sender_id, amount),
            )
            if debit.rowcount == 0:
                sender = db.execute("SELECT 1 FROM accounts WHERE user_id = ?", (sender_id,)).fetchone()
                if sender is None:
                    raise UserNotFound
                raise InsufficientFunds
            db.execute("UPDATE accounts SET balance = balance + ? WHERE user_id = ?", (amount, recipient_id))
            entry = db.execute(
                """INSERT INTO transfers (sender_id, recipient_id, amount)
                   VALUES (?, ?, ?) RETURNING *""",
                (sender_id, recipient_id, amount),
            ).fetchall()
            return dict(entry[0])

    def history(self, user_id):
        with self.connect() as db:
            rows = db.execute(
                """SELECT t.*, sender.name AS sender_name, recipient.name AS recipient_name
                   FROM transfers t
                   JOIN users sender ON sender.id = t.sender_id
                   JOIN users recipient ON recipient.id = t.recipient_id
                   WHERE t.sender_id = ? OR t.recipient_id = ?
                   ORDER BY t.id DESC LIMIT 50""",
                (user_id, user_id),
            )
            return [dict(row) for row in rows]


class TransferService(AuthService):
    def balance(self, user_id):
        value = self.repository.balance(user_id)
        if value is None:
            raise UserNotFound
        return value

    def transfer(self, sender, data):
        if not isinstance(data, dict) or set(data) != {"recipient_id", "amount"}:
            raise ValidationError({"body": "Укажите только recipient_id и amount."})
        recipient, amount = data["recipient_id"], data["amount"]
        if type(recipient) is not int or not 1 <= recipient <= 2**63 - 1 or recipient == sender:
            raise ValidationError({"recipient_id": "Укажите ID другого пользователя."})
        if type(amount) is not int or not 1 <= amount <= 1000:
            raise ValidationError({"amount": "Укажите целое число от 1 до 1000."})
        return self.repository.transfer(sender, recipient, amount)

    def history(self, user_id):
        return self.repository.history(user_id)


class TransferHandler(AuthHandler):
    def dispatch(self):
        path = self.path.partition("?")[0]
        try:
            if path == "/wallet":
                self.require_method(self.command, ("GET", "HEAD"))
                return 200, {"balance": self.service.balance(self.require_session())}, {"Cache-Control": "no-store"}
            if path == "/transfers":
                self.require_method(self.command, ("GET", "HEAD", "POST"))
                self.check_origin()
                user_id = self.require_session()
                if self.command == "POST":
                    return 201, self.service.transfer(user_id, self.read_json()), {"Cache-Control": "no-store"}
                return 200, self.service.history(user_id), {"Cache-Control": "no-store"}
            return super().dispatch()
        except InsufficientFunds as exc:
            raise RequestError(409, "insufficient_funds", "Недостаточно средств.") from exc
        except TransferHistoryExists as exc:
            raise RequestError(409, "transfer_history_exists", "Профиль связан с историей переводов.") from exc
