import re

from repository import DuplicateEmail


class ValidationError(Exception):
    def __init__(self, fields):
        super().__init__("Некорректные данные пользователя.")
        self.fields = fields


class UserNotFound(Exception):
    pass


class EmailInUse(Exception):
    pass


EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}"
)


def validate_user(data):
    if not isinstance(data, dict):
        raise ValidationError({"body": "Ожидается JSON-объект."})

    fields = {key: "Неизвестное поле." for key in data.keys() - {"name", "email", "age"}}
    name = data.get("name")
    email = data.get("email")
    age = data.get("age")
    if isinstance(name, str):
        name = name.strip()
    if isinstance(email, str):
        email = email.strip()

    if not isinstance(name, str) or not 2 <= len(name) <= 80:
        fields["name"] = "Укажите строку от 2 до 80 символов после удаления пробелов по краям."
    elif any(not char.isprintable() for char in name):
        fields["name"] = "Используйте только печатные символы."
    if not isinstance(email, str) or len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        fields["email"] = "Укажите адрес вида user@example.com длиной до 254 символов."
    if type(age) is not int or not 18 <= age <= 120:
        fields["age"] = "Укажите целое число от 18 до 120."
    if fields:
        raise ValidationError(fields)
    return {"name": name, "email": email.lower(), "age": age}


class UserService:
    def __init__(self, repository):
        self.repository = repository

    def list(self):
        return self.repository.list()

    def get(self, user_id):
        user = self.repository.get(user_id)
        if user is None:
            raise UserNotFound
        return user

    def create(self, data):
        user = validate_user(data)
        try:
            return self.repository.create(user)
        except DuplicateEmail as exc:
            raise EmailInUse from exc

    def update(self, user_id, data):
        user = validate_user(data)
        try:
            updated = self.repository.update(user_id, user)
        except DuplicateEmail as exc:
            raise EmailInUse from exc
        if updated is None:
            raise UserNotFound
        return updated

    def delete(self, user_id):
        if not self.repository.delete(user_id):
            raise UserNotFound
