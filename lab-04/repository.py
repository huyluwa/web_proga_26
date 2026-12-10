import sqlite3
from contextlib import contextmanager


class DuplicateEmail(Exception):
    pass


class UserRepository:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL CHECK (length(name) BETWEEN 2 AND 80),
                    email TEXT NOT NULL UNIQUE,
                    age INTEGER NOT NULL CHECK (age BETWEEN 18 AND 120)
                )
            """)

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM users ORDER BY id")]

    def get(self, user_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row is not None else None

    def create(self, user):
        return self.write(
            "INSERT INTO users (name, email, age) VALUES (?, ?, ?) RETURNING *",
            (user["name"], user["email"], user["age"]),
        )

    def update(self, user_id, user):
        return self.write(
            "UPDATE users SET name = ?, email = ?, age = ? WHERE id = ? RETURNING *",
            (user["name"], user["email"], user["age"], user_id),
        )

    def delete(self, user_id):
        with self.connect() as db:
            return db.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount == 1

    def write(self, query, parameters):
        try:
            with self.connect() as db:
                rows = db.execute(query, parameters).fetchall()
                return dict(rows[0]) if rows else None
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise DuplicateEmail from exc
            raise
