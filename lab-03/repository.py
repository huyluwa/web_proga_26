from itertools import count
from threading import Lock


class DuplicateEmail(Exception):
    pass


class UserRepository:
    def __init__(self):
        self.users = {}
        self.ids = count(1)
        self.lock = Lock()

    def list(self):
        with self.lock:
            return [user.copy() for user in self.users.values()]

    def get(self, user_id):
        with self.lock:
            user = self.users.get(user_id)
            return user.copy() if user is not None else None

    def create(self, data):
        with self.lock:
            if any(user["email"] == data["email"] for user in self.users.values()):
                raise DuplicateEmail
            user_id = next(self.ids)
            user = {"id": user_id, **data}
            self.users[user_id] = user
            return user.copy()

    def update(self, user_id, data):
        with self.lock:
            if user_id not in self.users:
                return None
            if any(key != user_id and user["email"] == data["email"] for key, user in self.users.items()):
                raise DuplicateEmail
            user = {"id": user_id, **data}
            self.users[user_id] = user
            return user.copy()

    def delete(self, user_id):
        with self.lock:
            return self.users.pop(user_id, None) is not None
