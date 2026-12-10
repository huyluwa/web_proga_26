import json
import logging
import os
import re
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


from repository import DuplicateEmail, UserRepository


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

MAX_BODY_SIZE = 16_384
MAX_USER_ID = 2**63 - 1
OPENAPI_PATH = Path(__file__).with_name("openapi.json")


class RequestError(Exception):
    def __init__(self, status, code, message, *, headers=None, fields=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.headers = headers or {}
        self.fields = fields


def reject_nonstandard_number(value):
    raise ValueError(f"Invalid JSON number: {value}")


class UserHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, service):
        self.service = service
        super().__init__(*args)

    def log_message(self, fmt, *args):
        logging.info("%s %s", self.client_address[0], fmt % args)

    def send_json(self, status, body=None, headers=None):
        payload = b""
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8", errors="backslashreplace")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Connection", "close")
        if status != 204:
            self.send_header("Content-Length", str(len(payload)))
        if body is not None:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if payload and self.command != "HEAD":
            self.wfile.write(payload)

    def read_json(self):
        if self.headers.get("Transfer-Encoding") is not None:
            raise RequestError(400, "unsupported_framing", "Используйте заголовок Content-Length.")
        lengths = self.headers.get_all("Content-Length", [])
        if not lengths:
            raise RequestError(411, "length_required", "Укажите Content-Length.")
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]):
            raise RequestError(400, "invalid_length", "Некорректный Content-Length.")
        length_text = lengths[0].lstrip("0") or "0"
        if len(length_text) > len(str(MAX_BODY_SIZE)) or int(length_text) > MAX_BODY_SIZE:
            raise RequestError(413, "body_too_large", "Размер тела превышает 16 384 байта.")
        if self.headers.get_content_type() != "application/json":
            raise RequestError(415, "unsupported_media_type", "Используйте Content-Type: application/json.")
        length = int(length_text)
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("Incomplete body")
            return json.loads(body.decode("utf-8"), parse_constant=reject_nonstandard_number)
        except (ValueError, RecursionError) as exc:
            raise RequestError(400, "invalid_json", "Передайте корректный JSON в UTF-8.") from exc

    def respond_error(self, error):
        logging.warning("%s %s %s", self.command, error.status, error.code)
        details = {"code": error.code, "message": str(error)}
        if error.fields is not None:
            details["fields"] = error.fields
        self.send_json(error.status, {"error": details}, error.headers)

    @staticmethod
    def require_method(method, allowed):
        if method not in allowed:
            raise RequestError(
                405, "method_not_allowed", "Метод недоступен для этого маршрута.",
                headers={"Allow": ", ".join(allowed)},
            )

    def dispatch(self):
        path = self.path.partition("?")[0]
        method = self.command
        if path in {"/", "/health", "/openapi.json"}:
            self.require_method(method, ("GET", "HEAD"))
            if path == "/":
                return 200, {"message": "Users API", "openapi": "/openapi.json"}, None
            if path == "/health":
                return 200, {"status": "ok"}, None
            return 200, json.loads(OPENAPI_PATH.read_text(encoding="utf-8")), None

        if path == "/users":
            self.require_method(method, ("GET", "HEAD", "POST"))
            if method == "POST":
                user = self.service.create(self.read_json())
                return 201, user, {"Location": f"/users/{user['id']}"}
            return 200, self.service.list(), None

        match = re.fullmatch(r"/users/([^/]+)", path)
        if match:
            self.require_method(method, ("GET", "HEAD", "PUT", "DELETE"))
            raw_id = match.group(1)
            if not re.fullmatch(r"[0-9]{1,19}", raw_id) or not 1 <= int(raw_id) <= MAX_USER_ID:
                raise RequestError(400, "invalid_id", "ID должен быть положительным целым числом в диапазоне int64.")
            user_id = int(raw_id)
            if method == "PUT":
                return 200, self.service.update(user_id, self.read_json()), None
            if method == "DELETE":
                self.service.delete(user_id)
                return 204, None, None
            return 200, self.service.get(user_id), None

        raise RequestError(404, "route_not_found", "Маршрут не найден.")

    def handle_api(self):
        try:
            response = self.dispatch()
        except ValidationError as exc:
            self.respond_error(RequestError(422, "validation_error", str(exc), fields=exc.fields))
        except UserNotFound:
            self.respond_error(RequestError(404, "user_not_found", "Пользователь не найден."))
        except EmailInUse:
            self.respond_error(RequestError(409, "email_in_use", "Этот email уже используется."))
        except RequestError as exc:
            self.respond_error(exc)
        except Exception:
            logging.exception("Unexpected error while handling %s", self.command)
            self.send_json(500, {"error": {"code": "internal_error", "message": "Внутренняя ошибка сервера."}})
        else:
            self.send_json(*response)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = handle_api

def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8080"))

    repository = UserRepository()
    service = UserService(repository)
    handler = partial(UserHandler, service=service)
    with ThreadingHTTPServer((host, port), handler) as server:
        logging.info("Listening on %s:%s", *server.server_address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logging.info("Server stopped")


if __name__ == "__main__":
    main()
