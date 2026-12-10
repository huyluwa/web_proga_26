class ValidationError(Exception):
    def __init__(self, fields):
        super().__init__("Некорректная структура JSON.")
        self.fields = fields


class UserNotFound(Exception):
    pass


def read_user(data):
    fields = {"name": str, "email": str, "age": int}
    if not isinstance(data, dict) or set(data) != fields.keys():
        raise ValidationError({"body": "Ожидаются поля name, email и age."})
    errors = {key: "Неверный тип." for key, kind in fields.items() if type(data[key]) is not kind}
    if errors:
        raise ValidationError(errors)
    return data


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
        return self.repository.create(read_user(data))

    def update(self, user_id, data):
        user = self.repository.update(user_id, read_user(data))
        if user is None:
            raise UserNotFound
        return user

    def delete(self, user_id):
        if not self.repository.delete(user_id):
            raise UserNotFound
