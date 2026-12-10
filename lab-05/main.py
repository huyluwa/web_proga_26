import logging
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path


from handler import UserHandler
from repository import UserRepository
from service import UserService


def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8080"))
    db_path = Path(os.getenv("DB_PATH", "data/users.sqlite3"))
    db_path.parent.mkdir(parents=True, exist_ok=True)

    repository = UserRepository(db_path)
    repository.initialize()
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
